from pydantic import BaseModel, Field


class IngestRequest(BaseModel):
    file_path: str = Field(min_length=1)


class IngestResponse(BaseModel):
    chunk_ids: list[str]


class AskRequest(BaseModel):
    question: str = Field(min_length=1)
    k: int = Field(default=4, ge=1, le=20)


class AskResponse(BaseModel):
    answer: str
