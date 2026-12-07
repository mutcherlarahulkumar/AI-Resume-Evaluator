import logging
import os
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Annotated

from azure.core.exceptions import AzureError
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse
from groq import GroqError
from pinecone.exceptions import PineconeException

from blob_storage import BlobStorage
from rag_pipeline.models import AskRequest, AskResponse, IngestRequest, UploadResponse
from rag_pipeline.pipeline import RAGPipeline

load_dotenv()
logger = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 5 * 1024 * 1024

app = FastAPI()


class ServiceUnavailable(Exception):
    pass


# Built on first use, not at import, so missing keys can't stop the app from starting.
# lru_cache doesn't cache exceptions, so a fixed .env is picked up on the next request.
@lru_cache
def get_pipeline() -> RAGPipeline:
    try:
        return RAGPipeline(os.getenv("PINECONE_INDEX", "resume"))
    except Exception as e:
        raise ServiceUnavailable("RAG pipeline") from e


@lru_cache
def get_storage() -> BlobStorage:
    try:
        return BlobStorage(
            os.environ["AZURE_STORAGE_CONNECTION_STRING"],
            os.getenv("AZURE_STORAGE_CONTAINER", "resumes"),
        )
    except Exception as e:
        raise ServiceUnavailable("Blob storage") from e


@app.exception_handler(ServiceUnavailable)
async def service_unavailable_handler(request: Request, exc: ServiceUnavailable) -> JSONResponse:
    logger.error("%s unavailable", exc, exc_info=exc.__cause__)
    return JSONResponse(status_code=503, content={"detail": f"{exc} is unavailable"})


async def upstream_error_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.error("Upstream service error", exc_info=exc)
    return JSONResponse(status_code=502, content={"detail": "Upstream service error, try again later"})


for upstream_error in (AzureError, GroqError, PineconeException):
    app.add_exception_handler(upstream_error, upstream_error_handler)


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.error("Unhandled error", exc_info=exc)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


@app.get("/")
async def root():
    return {"message": "Hello World"}


@app.post("/resumes", status_code=201)
def upload_resume(
    file: UploadFile,
    storage: Annotated[BlobStorage, Depends(get_storage)],
    pipeline: Annotated[RAGPipeline, Depends(get_pipeline)],
) -> UploadResponse:
    if Path(file.filename or "").suffix.lower() != ".txt":
        raise HTTPException(415, "Only .txt files are supported")
    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, f"File is larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB")
    if not data.strip():
        raise HTTPException(400, "File is empty")
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(400, "File must be UTF-8 text")

    # ponytail: if ingest fails after upload the blob stays without vectors; re-upload to retry
    blob_url = storage.upload(data)
    with NamedTemporaryFile(suffix=".txt", delete_on_close=False) as tmp:
        tmp.write(data)
        tmp.close()
        result = pipeline.ingest(IngestRequest(file_path=tmp.name, source=blob_url))
    return UploadResponse(blob_url=blob_url, chunk_ids=result.chunk_ids)


@app.post("/ask")
def ask(request: AskRequest, pipeline: Annotated[RAGPipeline, Depends(get_pipeline)]) -> AskResponse:
    return pipeline.ask(request)
