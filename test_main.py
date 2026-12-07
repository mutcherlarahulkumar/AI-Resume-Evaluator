"""Endpoint checks with fake storage/pipeline. Run: python test_main.py (or pytest)."""
from azure.core.exceptions import AzureError
from fastapi.testclient import TestClient

from main import ServiceUnavailable, app, get_pipeline, get_storage
from rag_pipeline.models import AskResponse, IngestResponse


class FakeStorage:
    def upload(self, data, extension=".txt"):
        return "https://blob/fake.txt"


class FakePipeline:
    def ingest(self, request):
        assert open(request.file_path, encoding="utf-8").read() == "hello resume"
        assert request.source == "https://blob/fake.txt"
        return IngestResponse(chunk_ids=["c1"])

    def ask(self, request):
        return AskResponse(answer=f"echo: {request.question}")


def unavailable():
    raise ServiceUnavailable("RAG pipeline")


class BrokenStorage:
    def upload(self, data, extension=".txt"):
        raise AzureError("boom")


def test_endpoints():
    client = TestClient(app, raise_server_exceptions=False)
    app.dependency_overrides = {get_storage: FakeStorage, get_pipeline: FakePipeline}

    r = client.post("/resumes", files={"file": ("cv.txt", b"hello resume")})
    assert r.status_code == 201 and r.json() == {"blob_url": "https://blob/fake.txt", "chunk_ids": ["c1"]}, r.text
    assert client.post("/resumes", files={"file": ("cv.pdf", b"x")}).status_code == 415
    assert client.post("/resumes", files={"file": ("cv.txt", b"  ")}).status_code == 400
    assert client.post("/resumes", files={"file": ("cv.txt", b"\xff\xfe")}).status_code == 400
    assert client.post("/ask", json={"question": "hi"}).json() == {"answer": "echo: hi"}
    assert client.post("/ask", json={"question": ""}).status_code == 422

    app.dependency_overrides[get_pipeline] = unavailable
    assert client.post("/ask", json={"question": "hi"}).status_code == 503

    app.dependency_overrides = {get_storage: BrokenStorage, get_pipeline: FakePipeline}
    r = client.post("/resumes", files={"file": ("cv.txt", b"hello resume")})
    assert r.status_code == 502 and "boom" not in r.text
    app.dependency_overrides = {}


if __name__ == "__main__":
    test_endpoints()
    print("ok")
