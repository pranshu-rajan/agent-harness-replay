"""FastAPI HTTP server exposing the deterministic harness, LangGraph repair loop, and replay store."""

from __future__ import annotations

import os
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

import uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from harness_replay.graph import DEFAULT_MODEL, run_harness_loop
from harness_replay.guardrails import (
    rate_limit_fix,
    rate_limit_verify,
    validate_bug_description,
    validate_custom_files,
    validate_github_url,
    validate_test_command,
)
from harness_replay.observability import langfuse_enabled, load_env
from harness_replay.sandbox import list_code_files, verify_workspace
from harness_replay.signature import (
    SignatureStore,
    compute_signature,
    jaccard_similarity,
    winnow_kgrams,
)

load_env()

app = FastAPI(
    title="Harness Replay API",
    version="0.1.0",
    description="Deterministic verification harness, failure-signature clustering, and LangGraph replay API",
)

_origins = [
    o.strip()
    for o in os.getenv("ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
    if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def require_api_key(x_api_key: str | None = Header(default=None)) -> None:
    """Enforce X-API-Key authentication when HARNESS_API_KEY is configured."""
    expected = os.getenv("HARNESS_API_KEY", "").strip()
    if expected and x_api_key != expected:
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key")


class VerifyRequest(BaseModel):
    workspace: str = "sample_workspace"
    test_cmd: str = ""
    files: dict[str, str] | None = None
    github_url: str = ""


class FixRequest(BaseModel):
    workspace: str = "sample_workspace"
    bug_description: str
    test_cmd: str = ""
    max_attempts: int = Field(default=3, ge=1, le=5)
    model: str = DEFAULT_MODEL
    files: dict[str, str] | None = None
    github_url: str = ""


class SimilarityRequest(BaseModel):
    snippet_a: str
    snippet_b: str


def _resolve_workspace(workspace: str) -> Path:
    p = Path(workspace)
    if not p.is_absolute():
        project_root = Path(__file__).resolve().parents[2]
        candidate = (project_root / p).resolve()
        if candidate.exists():
            p = candidate
    if not p.is_dir():
        raise HTTPException(status_code=400, detail=f"Workspace directory not found: {workspace}")
    return p


@contextmanager
def _prepared_workspace(
    workspace: str,
    files: dict[str, str] | None = None,
    github_url: str = "",
) -> Iterator[Path]:
    """Materialize an isolated workspace from pasted files, a GitHub URL, or a local path."""
    if files:
        cleaned = validate_custom_files(files)
        with tempfile.TemporaryDirectory(prefix="hr_files_") as tmp:
            root = Path(tmp)
            for rel_path, content in cleaned.items():
                dest = (root / rel_path).resolve()
                if not dest.is_relative_to(root):
                    raise HTTPException(status_code=400, detail=f"Unsafe path: {rel_path}")
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(content, encoding="utf-8")
            yield root
        return

    gh = validate_github_url(github_url)
    if gh:
        with tempfile.TemporaryDirectory(prefix="hr_gh_") as tmp:
            root = Path(tmp) / "repo"
            try:
                proc = subprocess.run(
                    ["git", "clone", "--depth", "1", "--single-branch", gh, str(root)],
                    capture_output=True,
                    text=True,
                    timeout=20,
                )
            except FileNotFoundError:
                raise HTTPException(status_code=500, detail="git is not installed on server.")
            except subprocess.TimeoutExpired:
                raise HTTPException(status_code=408, detail="GitHub clone timed out after 20s.")
            if proc.returncode != 0:
                raise HTTPException(
                    status_code=400,
                    detail=f"Could not clone repository: {proc.stderr.strip()[:200]}",
                )
            yield root
        return

    yield _resolve_workspace(workspace)


def _snapshot_source_files(ws: Path) -> dict[str, str]:
    """Return small source files from workspace so the UI can display the repaired code."""
    out: dict[str, str] = {}
    for f in list_code_files(ws)[:10]:
        rel = f.relative_to(ws).as_posix()
        text = f.read_text(encoding="utf-8", errors="replace")
        if len(text) <= 25_000:
            out[rel] = text
    return out


@app.get("/health")
def health() -> dict:
    """Healthcheck endpoint for load balancers and container orchestrators."""
    load_env()
    return {
        "status": "ok",
        "default_model": DEFAULT_MODEL,
        "langfuse_enabled": langfuse_enabled(),
        "groq_configured": bool(os.getenv("GROQ_API_KEY")),
        "gemini_configured": bool(os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")),
    }


@app.post("/api/verify", dependencies=[Depends(require_api_key), Depends(rate_limit_verify)])
def api_verify(req: VerifyRequest) -> dict:
    cmd = validate_test_command(req.test_cmd)
    with _prepared_workspace(req.workspace, req.files, req.github_url) as ws:
        res = verify_workspace(ws, cmd or None)
        output = res.combined_output
        return {
            "passed": res.passed,
            "stage": res.stage,
            "returncode": res.returncode,
            "signature_id": compute_signature(output) if not res.passed else "",
            "output": output[:4000],
        }


@app.post("/api/fix", dependencies=[Depends(require_api_key), Depends(rate_limit_fix)])
def api_fix(req: FixRequest) -> dict:
    bug = validate_bug_description(req.bug_description)
    cmd = validate_test_command(req.test_cmd)
    with _prepared_workspace(req.workspace, req.files, req.github_url) as ws:
        result = run_harness_loop(
            workspace=ws,
            bug_description=bug,
            test_cmd=cmd,
            max_attempts=req.max_attempts,
            model=req.model,
        )
        result["updated_files"] = _snapshot_source_files(ws)
        return result


@app.get("/api/metrics", dependencies=[Depends(require_api_key)])
def api_metrics() -> dict:
    """Return aggregate reliability, rollback, and evaluation metrics."""
    runs = SignatureStore().list_runs(limit=500)
    total = len(runs)
    passed = sum(1 for r in runs if r["status"] == "passed")
    scores = [r["eval_score"] for r in runs if r.get("eval_score") is not None]
    avg_trust = round(sum(scores) / len(scores), 4) if scores else 0.0
    return {
        "total_runs": total,
        "passed_runs": passed,
        "rolled_back_runs": total - passed,
        "pass_rate": round(passed / total, 4) if total else 0.0,
        "avg_trust_score": avg_trust,
        "langfuse_enabled": langfuse_enabled(),
    }


@app.get("/api/clusters", dependencies=[Depends(require_api_key)])
def api_clusters() -> list[dict]:
    return SignatureStore().cluster_failures()


@app.get("/api/runs", dependencies=[Depends(require_api_key)])
def api_runs(limit: int = 20) -> list[dict]:
    return SignatureStore().list_runs(limit=limit)


@app.get("/api/runs/{run_id}", dependencies=[Depends(require_api_key)])
def api_get_run(run_id: str) -> dict:
    saved = SignatureStore().get_run(run_id)
    if not saved:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found")
    return saved


@app.post(
    "/api/runs/{run_id}/replay",
    dependencies=[Depends(require_api_key), Depends(rate_limit_verify)],
)
def api_replay_run(run_id: str) -> dict:
    saved = SignatureStore().get_run(run_id)
    if not saved:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found")
    ws_path = Path(saved["workspace"])
    if not ws_path.is_dir():
        return {
            "saved_run": saved,
            "current_verification": {
                "passed": saved["status"] == "passed",
                "stage": "ephemeral",
                "returncode": 0 if saved["status"] == "passed" else 1,
                "output": "Original temporary workspace was cleaned up after the run.",
            },
        }
    current = verify_workspace(ws_path)
    return {
        "saved_run": saved,
        "current_verification": {
            "passed": current.passed,
            "stage": current.stage,
            "returncode": current.returncode,
            "output": current.combined_output[:3000],
        },
    }


@app.post("/api/similarity", dependencies=[Depends(require_api_key)])
def api_similarity(req: SimilarityRequest) -> dict:
    fp_a = winnow_kgrams(req.snippet_a)
    fp_b = winnow_kgrams(req.snippet_b)
    return {
        "similarity": round(jaccard_similarity(fp_a, fp_b), 4),
        "kgrams_a": len(fp_a),
        "kgrams_b": len(fp_b),
    }


def main() -> None:
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("harness_replay.api:app", host="0.0.0.0", port=port, reload=False)


if __name__ == "__main__":
    main()
