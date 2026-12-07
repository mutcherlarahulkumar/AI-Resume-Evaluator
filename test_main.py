"""Endpoint checks with fake services. Run: python test_main.py (or pytest)."""
import io

from azure.core.exceptions import AzureError
from fastapi.testclient import TestClient
from pypdf import PdfWriter

from main import ServiceUnavailable, app, get_evaluator, get_pipeline, get_storage
from rag_pipeline.models import AskResponse, Evaluation, IngestResponse, JobMatch


def make_pdf(text: str) -> bytes:
    """Smallest valid one-page PDF containing `text`."""
    stream = f"BT /F1 12 Tf 10 50 Td ({text}) Tj ET".encode()
    objects = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 300 100]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
        b"<</Length %d>>stream\n%s\nendstream" % (len(stream), stream),
        b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
    ]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for i, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (i, body)
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return bytes(out)


def blank_pdf() -> bytes:
    writer, buf = PdfWriter(), io.BytesIO()
    writer.add_blank_page(300, 100)
    writer.write(buf)
    return buf.getvalue()


class FakeStorage:
    def upload(self, data, extension):
        return f"https://blob/fake{extension}"


class FakePipeline:
    def ingest(self, request):
        return IngestResponse(chunk_ids=["c1"])

    def ask(self, request):
        return AskResponse(answer=f"echo: {request.question}")


class FakeEvaluator:
    def evaluate(self, resume_text, job_description=None):
        assert "hello resume" in resume_text
        match = JobMatch(match_score=60, matching_skills=["python"], missing_skills=["go"], recommendation="ok")
        return Evaluation(
            overall_score=72, summary=resume_text, strengths=[], weaknesses=[], suggestions=[],
            job_match=match if job_description else None,
        )


class BrokenStorage:
    def upload(self, data, extension):
        raise AzureError("boom")


def unavailable():
    raise ServiceUnavailable("Resume storage")


def test_endpoints():
    client = TestClient(app, raise_server_exceptions=False)
    fakes = {get_storage: FakeStorage, get_pipeline: FakePipeline, get_evaluator: FakeEvaluator}
    app.dependency_overrides = dict(fakes)
    txt = ("cv.txt", b"hello resume")
    pdf = ("cv.pdf", make_pdf("hello resume"))

    # upload + index
    r = client.post("/resumes", files={"file": txt})
    assert r.status_code == 201 and r.json() == {"blob_url": "https://blob/fake.txt", "chunk_ids": ["c1"]}, r.text
    assert client.post("/resumes", files={"file": pdf}).status_code == 201

    # evaluate: txt, pdf, with and without job description
    r = client.post("/evaluate", files={"file": pdf})
    assert r.status_code == 200 and r.json()["evaluation"]["job_match"] is None, r.text
    assert r.json()["blob_url"] == "https://blob/fake.pdf"
    r = client.post("/evaluate", files={"file": txt}, data={"job_description": "Python dev"})
    assert r.json()["evaluation"]["job_match"]["match_score"] == 60, r.text
    r = client.post("/evaluate", files={"file": txt}, data={"job_description": "   "})
    assert r.json()["evaluation"]["job_match"] is None, r.text

    # bad input
    assert client.post("/evaluate").status_code == 422  # no resume
    assert client.post("/evaluate", files={"file": ("cv.docx", b"x")}).status_code == 415
    assert client.post("/evaluate", files={"file": ("cv.txt", b"  ")}).status_code == 400
    assert client.post("/evaluate", files={"file": ("cv.txt", b"\xff\xfe")}).status_code == 400
    assert client.post("/evaluate", files={"file": ("cv.pdf", b"not a pdf")}).status_code == 400
    assert client.post("/evaluate", files={"file": ("cv.pdf", b"%PDF-1.4 garbage")}).status_code == 400
    r = client.post("/evaluate", files={"file": ("cv.pdf", blank_pdf())})
    assert r.status_code == 400 and "No text" in r.json()["detail"], r.text
    r = client.post("/evaluate", files={"file": txt}, data={"job_description": "x" * 10_001})
    assert r.status_code == 422

    # ask
    assert client.post("/ask", json={"question": "hi"}).json() == {"answer": "echo: hi"}
    assert client.post("/ask", json={"question": ""}).status_code == 422

    # storage not configured: blocked before anything runs, and /status reports it
    app.dependency_overrides[get_storage] = unavailable
    r = client.post("/evaluate", files={"file": txt})
    assert r.status_code == 503 and r.json()["detail"] == "Resume storage is unavailable", r.text

    # Azure fails mid-request: 502, no internals leaked
    app.dependency_overrides = {**fakes, get_storage: BrokenStorage}
    r = client.post("/evaluate", files={"file": txt})
    assert r.status_code == 502 and "boom" not in r.text
    app.dependency_overrides = {}


def test_status_with_bad_connection_string():
    import os
    from unittest.mock import patch

    import main

    get_storage.cache_clear()
    try:
        # bypass .env so this never touches the real account
        for value in ("", "just-an-account-key"):
            with patch.object(main, "load_dotenv"), patch.dict(os.environ, {"AZURE_STORAGE_CONNECTION_STRING": value}):
                assert TestClient(app).get("/status").json()["storage"] is False
    finally:
        get_storage.cache_clear()


if __name__ == "__main__":
    test_endpoints()
    test_status_with_bad_connection_string()
    print("ok")
