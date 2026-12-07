import { useEffect, useState } from "react";

const API_URL = import.meta.env.VITE_API_URL ?? "/api";
const ALLOWED_EXTENSIONS = [".pdf", ".txt"];
const MAX_FILE_BYTES = 5 * 1024 * 1024;
const MAX_JOB_DESCRIPTION_CHARS = 10_000;

const BANDS = [
  { from: 0, to: 50, label: "Needs a rewrite" },
  { from: 50, to: 70, label: "Needs work" },
  { from: 70, to: 90, label: "Solid" },
  { from: 90, to: 101, label: "Ready to send" },
];

function validateFile(file) {
  const name = file.name.toLowerCase();
  if (!ALLOWED_EXTENSIONS.some((ext) => name.endsWith(ext))) return "Choose a PDF or TXT file.";
  if (file.size === 0) return "This file is empty. Choose another one.";
  if (file.size > MAX_FILE_BYTES) return "This file is larger than 5 MB. Choose a smaller one.";
  return null;
}

async function errorMessage(response) {
  try {
    const body = await response.json();
    if (typeof body.detail === "string") return body.detail;
    if (Array.isArray(body.detail)) return body.detail.map((d) => d.msg).join(". ");
  } catch {
    // body wasn't JSON
  }
  return `Request failed with status ${response.status}.`;
}

function formatSize(bytes) {
  return bytes < 1024 * 1024 ? `${Math.ceil(bytes / 1024)} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export default function App() {
  const [status, setStatus] = useState({ state: "checking" });
  const [file, setFile] = useState(null);
  const [fileError, setFileError] = useState(null);
  const [dragging, setDragging] = useState(false);
  const [jobDescription, setJobDescription] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);
  const [result, setResult] = useState(null);

  async function checkStatus() {
    setStatus({ state: "checking" });
    try {
      const response = await fetch(`${API_URL}/status`);
      if (!response.ok) throw new Error();
      const body = await response.json();
      setStatus({ state: body.storage && body.evaluator ? "ready" : "unavailable", ...body });
    } catch {
      setStatus({ state: "offline" });
    }
  }

  useEffect(() => {
    checkStatus();
  }, []);

  function pickFile(picked) {
    if (!picked) return;
    const problem = validateFile(picked);
    setFileError(problem);
    setFile(problem ? null : picked);
  }

  async function handleSubmit(event) {
    event.preventDefault();
    if (!file || status.state !== "ready") return;
    setSubmitting(true);
    setError(null);
    setResult(null);
    const form = new FormData();
    form.append("file", file);
    if (jobDescription.trim()) form.append("job_description", jobDescription.trim());
    try {
      const response = await fetch(`${API_URL}/evaluate`, { method: "POST", body: form });
      if (!response.ok) {
        setError(await errorMessage(response));
        if (response.status === 503) checkStatus();
        return;
      }
      setResult((await response.json()).evaluation);
    } catch {
      setError("Can't reach the server. Check that the backend is running, then try again.");
    } finally {
      setSubmitting(false);
    }
  }

  const ready = status.state === "ready";
  const canSubmit = ready && file && !submitting;

  return (
    <div className="page">
      <header className="intro">
        <h1>Resume review</h1>
        <p>
          Upload your resume to get a score, what&rsquo;s working, and what to fix. Add a job description to
          see how well you match the role.
        </p>
      </header>

      <main className="layout">
        <form className="sheet form" onSubmit={handleSubmit} noValidate>
          <StatusNotice status={status} onRetry={checkStatus} />

          <div className="field">
            <span className="field-label" id="resume-label">
              Resume
            </span>
            <label
              className={`dropzone${dragging ? " is-dragging" : ""}${file ? " has-file" : ""}${
                fileError ? " has-error" : ""
              }`}
              onDragOver={(e) => {
                e.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragging(false);
                pickFile(e.dataTransfer.files[0]);
              }}
            >
              <input
                type="file"
                accept=".pdf,.txt,application/pdf,text/plain"
                aria-labelledby="resume-label"
                aria-describedby="resume-hint"
                aria-invalid={Boolean(fileError)}
                onChange={(e) => pickFile(e.target.files[0])}
              />
              {file ? (
                <>
                  <span className="dropzone-title">{file.name}</span>
                  <span className="dropzone-hint" id="resume-hint">
                    {formatSize(file.size)}. Choose or drop another file to replace it.
                  </span>
                </>
              ) : (
                <>
                  <span className="dropzone-title">Choose your resume</span>
                  <span className="dropzone-hint" id="resume-hint">
                    or drag it here. PDF or TXT, up to 5 MB.
                  </span>
                </>
              )}
            </label>
            {fileError && (
              <p className="field-error" role="alert">
                {fileError}
              </p>
            )}
          </div>

          <div className="field">
            <label className="field-label" htmlFor="job-description">
              Job description <span className="optional">optional</span>
            </label>
            <textarea
              id="job-description"
              rows={9}
              maxLength={MAX_JOB_DESCRIPTION_CHARS}
              placeholder="Paste the job posting to check how well you fit it."
              value={jobDescription}
              onChange={(e) => setJobDescription(e.target.value)}
            />
            <span className="counter">
              {jobDescription.length.toLocaleString()} / {MAX_JOB_DESCRIPTION_CHARS.toLocaleString()}
            </span>
          </div>

          <button type="submit" disabled={!canSubmit}>
            {submitting ? "Evaluating your resume…" : "Evaluate resume"}
          </button>
          {!file && ready && <p className="button-hint">Add your resume to continue.</p>}
          {error && (
            <p className="form-error" role="alert">
              {error}
            </p>
          )}
        </form>

        <section className="sheet report" aria-live="polite" aria-busy={submitting}>
          {result ? (
            <Report evaluation={result} />
          ) : (
            <p className="empty">
              {submitting ? "Reading your resume. This usually takes a few seconds." : "Your review will show up here."}
            </p>
          )}
        </section>
      </main>
    </div>
  );
}

function StatusNotice({ status, onRetry }) {
  if (status.state === "ready") return null;
  if (status.state === "checking") return <p className="notice">Connecting to the server…</p>;
  const message =
    status.state === "offline"
      ? "Can't reach the server. Start the backend, then check again."
      : !status.storage
        ? "Uploads are off because resume storage isn't connected. Set a valid AZURE_STORAGE_CONNECTION_STRING in be/.env, then check again."
        : "Evaluation isn't available. Set GROQ_API_KEY in be/.env, then check again.";
  return (
    <div className="notice is-warning" role="alert">
      <p>{message}</p>
      <button type="button" className="link-button" onClick={onRetry}>
        Check again
      </button>
    </div>
  );
}

function ScoreScale({ score }) {
  const band = BANDS.find((b) => score >= b.from && score < b.to);
  return (
    <div className="score">
      <p className="score-value">
        <span className="score-number">{score}</span>
        <span className="score-band">{band.label}</span>
      </p>
      <div
        className="scale"
        role="meter"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={score}
        aria-valuetext={`${score} out of 100, ${band.label.toLowerCase()}`}
      >
        <div className="scale-ruler" />
        <div className="scale-marker" style={{ "--score": score }} />
        <ol className="scale-bands" aria-hidden="true">
          {BANDS.map((b) => (
            <li key={b.label} style={{ flexGrow: Math.min(b.to, 100) - b.from }} className={b === band ? "is-current" : ""}>
              {b.label}
            </li>
          ))}
        </ol>
      </div>
    </div>
  );
}

function Report({ evaluation }) {
  const { overall_score, summary, strengths, weaknesses, suggestions, job_match } = evaluation;
  return (
    <article>
      <h2 className="visually-hidden">Your resume review</h2>
      <ScoreScale score={overall_score} />
      <p className="summary">{summary}</p>

      {job_match && (
        <section className="block match">
          <h3>
            Fit with this job: <span className="match-score">{job_match.match_score}%</span>
          </h3>
          <p>{job_match.recommendation}</p>
          <div className="skills">
            <div>
              <h4>In your resume</h4>
              <SkillList items={job_match.matching_skills} empty="None of the listed requirements yet." />
            </div>
            <div>
              <h4>Missing from your resume</h4>
              <SkillList items={job_match.missing_skills} empty="Nothing important is missing." missing />
            </div>
          </div>
        </section>
      )}

      <section className="block">
        <h3>What&rsquo;s working</h3>
        <ul className="points is-good">
          {strengths.map((s) => (
            <li key={s}>{s}</li>
          ))}
        </ul>
      </section>

      <section className="block">
        <h3>What&rsquo;s holding it back</h3>
        <ul className="points is-bad">
          {weaknesses.map((w) => (
            <li key={w}>{w}</li>
          ))}
        </ul>
      </section>

      <section className="block">
        <h3>What to fix first</h3>
        <ol className="fixes">
          {suggestions.map((s) => (
            <li key={s}>{s}</li>
          ))}
        </ol>
      </section>
    </article>
  );
}

function SkillList({ items, empty, missing = false }) {
  if (!items.length) return <p className="muted">{empty}</p>;
  return (
    <ul className={`skill-list${missing ? " is-missing" : ""}`}>
      {items.map((item) => (
        <li key={item}>{item}</li>
      ))}
    </ul>
  );
}
