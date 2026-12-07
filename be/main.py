import logging
import os
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Annotated

from azure.core.exceptions import AzureError
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse
from groq import GroqError
from pinecone.exceptions import PineconeException
from pydantic import BaseModel
from pypdf.errors import PyPdfError

from blob_storage import BlobStorage
from rag_pipeline.evaluator import InvalidModelOutput, ResumeEvaluator
from rag_pipeline.loader import Loader
from rag_pipeline.models import (
    AskRequest,
    AskResponse,
    EvaluateResponse,
    IngestRequest,
    UploadResponse,
)
from rag_pipeline.pipeline import RAGPipeline

load_dotenv()
logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {".pdf", ".txt"}
MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_RESUME_CHARS = 30_000
MAX_JOB_DESCRIPTION_CHARS = 10_000

app = FastAPI()


class ServiceUnavailable(Exception):
    pass


class StatusResponse(BaseModel):
    storage: bool
    evaluator: bool


# Built on first use, not at import, so missing keys can't stop the app from starting.
# lru_cache doesn't cache exceptions, and each attempt re-reads .env, so a fixed .env
# is picked up on the next request without a restart.
@lru_cache
def get_pipeline() -> RAGPipeline:
    load_dotenv(override=True)
    try:
        return RAGPipeline(os.getenv("PINECONE_INDEX", "resume"))
    except Exception as e:
        raise ServiceUnavailable("Question answering") from e


@lru_cache
def get_storage() -> BlobStorage:
    load_dotenv(override=True)
    connection_string = os.getenv("AZURE_STORAGE_CONNECTION_STRING", "").strip()
    try:
        if not connection_string:
            raise ValueError("AZURE_STORAGE_CONNECTION_STRING is not set")
        # creates the container, so a wrong account name or key fails here, before any upload
        return BlobStorage(connection_string, os.getenv("AZURE_STORAGE_CONTAINER", "resumes"))
    except Exception as e:
        raise ServiceUnavailable("Resume storage") from e


@lru_cache
def get_evaluator() -> ResumeEvaluator:
    load_dotenv(override=True)
    try:
        return ResumeEvaluator()
    except Exception as e:
        raise ServiceUnavailable("Resume evaluation") from e


@app.exception_handler(ServiceUnavailable)
async def service_unavailable_handler(request: Request, exc: ServiceUnavailable) -> JSONResponse:
    logger.error("%s unavailable", exc, exc_info=exc.__cause__)
    return JSONResponse(status_code=503, content={"detail": f"{exc} is unavailable"})


async def upstream_error_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.error("Upstream service error", exc_info=exc)
    return JSONResponse(status_code=502, content={"detail": "Upstream service error, try again later"})


for upstream_error in (AzureError, GroqError, PineconeException, InvalidModelOutput):
    app.add_exception_handler(upstream_error, upstream_error_handler)


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.error("Unhandled error", exc_info=exc)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


def read_upload(file: UploadFile) -> tuple[bytes, str]:
    extension = Path(file.filename or "").suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(415, "Upload a .pdf or .txt file")
    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, f"File is larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB")
    if not data.strip():
        raise HTTPException(400, "File is empty")
    if extension == ".pdf" and not data.startswith(b"%PDF-"):
        raise HTTPException(400, "File is not a valid PDF")
    if extension == ".txt":
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            raise HTTPException(400, "Text file must be UTF-8")
    return data, extension


@contextmanager
def saved_upload(data: bytes, extension: str) -> Iterator[str]:
    with NamedTemporaryFile(suffix=extension, delete_on_close=False) as tmp:
        tmp.write(data)
        tmp.close()
        yield tmp.name


def extract_text(file_path: str) -> str:
    try:
        documents = Loader(file_path).get_loader().load()
    except PyPdfError:
        raise HTTPException(400, "Could not read this PDF")
    text = "\n\n".join(doc.page_content for doc in documents).strip()
    if not text:
        raise HTTPException(400, "No text found in the file. Scanned or image-only PDFs aren't supported")
    if len(text) > MAX_RESUME_CHARS:
        raise HTTPException(400, f"Resume is too long (over {MAX_RESUME_CHARS:,} characters)")
    return text


@app.get("/")
async def root():
    return {"message": "Hello World"}


@app.get("/status")
def status() -> StatusResponse:
    ready = {}
    for name, get_service in (("storage", get_storage), ("evaluator", get_evaluator)):
        try:
            get_service()
            ready[name] = True
        except ServiceUnavailable as e:
            logger.warning("%s unavailable", e, exc_info=e.__cause__)
            ready[name] = False
    return StatusResponse(**ready)


@app.post("/resumes", status_code=201)
def upload_resume(
    file: UploadFile,
    storage: Annotated[BlobStorage, Depends(get_storage)],
    pipeline: Annotated[RAGPipeline, Depends(get_pipeline)],
) -> UploadResponse:
    data, extension = read_upload(file)
    with saved_upload(data, extension) as path:
        extract_text(path)  # reject unreadable files before storing anything
        # ponytail: if ingest fails after upload the blob stays without vectors; re-upload to retry
        blob_url = storage.upload(data, extension)
        result = pipeline.ingest(IngestRequest(file_path=path, source=blob_url))
    return UploadResponse(blob_url=blob_url, chunk_ids=result.chunk_ids)


@app.post("/evaluate")
def evaluate_resume(
    file: UploadFile,
    storage: Annotated[BlobStorage, Depends(get_storage)],
    evaluator: Annotated[ResumeEvaluator, Depends(get_evaluator)],
    job_description: Annotated[str | None, Form(max_length=MAX_JOB_DESCRIPTION_CHARS)] = None,
) -> EvaluateResponse:
    data, extension = read_upload(file)
    with saved_upload(data, extension) as path:
        resume_text = extract_text(path)
    blob_url = storage.upload(data, extension)
    evaluation = evaluator.evaluate(resume_text, (job_description or "").strip() or None)
    return EvaluateResponse(blob_url=blob_url, evaluation=evaluation)


@app.post("/ask")
def ask(request: AskRequest, pipeline: Annotated[RAGPipeline, Depends(get_pipeline)]) -> AskResponse:
    return pipeline.ask(request)
