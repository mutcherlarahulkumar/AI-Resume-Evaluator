from pydantic import BaseModel, Field


class IngestRequest(BaseModel):
    file_path: str = Field(min_length=1)
    source: str | None = None  # stored as chunk metadata, e.g. the blob URL


class IngestResponse(BaseModel):
    chunk_ids: list[str]


class UploadResponse(BaseModel):
    blob_url: str
    chunk_ids: list[str]


class AskRequest(BaseModel):
    question: str = Field(min_length=1)
    k: int = Field(default=4, ge=1, le=20)


class AskResponse(BaseModel):
    answer: str


class JobMatch(BaseModel):
    match_score: int = Field(ge=0, le=100)
    matching_skills: list[str]
    missing_skills: list[str]
    recommendation: str


class Evaluation(BaseModel):
    overall_score: int = Field(ge=0, le=100)
    summary: str
    strengths: list[str]
    weaknesses: list[str]
    suggestions: list[str]
    job_match: JobMatch | None = None


class EvaluateResponse(BaseModel):
    blob_url: str
    evaluation: Evaluation
