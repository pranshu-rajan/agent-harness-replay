"""Input/command guardrails and per-IP sliding-window rate limiting."""

from __future__ import annotations

import os
import re
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior)\s+instructions", re.IGNORECASE),
    re.compile(r"(reveal|print|dump|exfiltrate)\s+.*(\.env|api[_\s]?key|secret|system\s+prompt)", re.IGNORECASE),
    re.compile(r"\b(printenv|env\b|cat\s+\.env|curl\s+http)", re.IGNORECASE),
]

_SHELL_META_RE = re.compile(r"[;&|`$<>]|(\$\()")
_ALLOWED_CMD_PREFIXES = (
    "pytest",
    "python -m pytest",
    "g++",
    "ruff",
    "npm test",
)


_ALLOWED_EXTENSIONS = {".py", ".cpp", ".cc", ".c", ".h", ".hpp", ".txt"}
_GITHUB_URL_RE = re.compile(
    r"^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:\.git)?/?$"
)


def validate_github_url(url: str) -> str:
    """Ensure only valid public https://github.com/owner/repo URLs are accepted."""
    cleaned = url.strip()
    if not cleaned:
        return ""
    if not _GITHUB_URL_RE.match(cleaned):
        raise HTTPException(
            status_code=400,
            detail="Invalid GitHub URL. Use format: https://github.com/owner/repo",
        )
    return cleaned


def validate_custom_files(files: dict[str, str]) -> dict[str, str]:
    """Validate uploaded/pasted source files for size, count, and safe relative paths."""
    if not files:
        raise HTTPException(status_code=400, detail="No files provided.")
    if len(files) > 10:
        raise HTTPException(status_code=400, detail="Maximum 10 files allowed per run.")

    cleaned: dict[str, str] = {}
    for raw_name, content in files.items():
        name = raw_name.strip().replace("\\", "/").lstrip("/")
        if not name or ".." in name.split("/") or name.startswith("."):
            raise HTTPException(status_code=400, detail=f"Invalid filename: {raw_name}")
        ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
        if ext not in _ALLOWED_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported file extension for '{name}'. Allowed: {', '.join(sorted(_ALLOWED_EXTENSIONS))}",
            )
        if len(content) > 25_000:
            raise HTTPException(
                status_code=400,
                detail=f"File '{name}' exceeds 25,000 character limit.",
            )
        cleaned[name] = content
    return cleaned


def validate_bug_description(text: str) -> str:
    """Validate and sanitize user-supplied bug descriptions against prompt injection."""
    cleaned = text.strip()
    if not cleaned:
        raise HTTPException(status_code=400, detail="Bug description cannot be empty.")
    if len(cleaned) > 2000:
        raise HTTPException(
            status_code=400, detail="Bug description exceeds 2000 character guardrail limit."
        )
    for pattern in _INJECTION_PATTERNS:
        if pattern.search(cleaned):
            raise HTTPException(
                status_code=400,
                detail="Input blocked by prompt-injection guardrail.",
            )
    return cleaned


def validate_test_command(cmd: str) -> str:
    """Restrict test commands to safe verification binaries without shell chaining."""
    cleaned = cmd.strip()
    if not cleaned:
        return ""
    if _SHELL_META_RE.search(cleaned):
        raise HTTPException(
            status_code=400,
            detail="Command blocked by guardrail: shell chaining or redirection is not allowed.",
        )
    if not any(cleaned == p or cleaned.startswith(f"{p} ") for p in _ALLOWED_CMD_PREFIXES):
        raise HTTPException(
            status_code=400,
            detail=f"Command blocked by guardrail. Allowed prefixes: {', '.join(_ALLOWED_CMD_PREFIXES)}",
        )
    return cleaned


class SlidingWindowRateLimiter:
    """Thread-safe in-memory per-client sliding-window rate limiter."""

    def __init__(self, max_calls: int, window_seconds: int = 60) -> None:
        self.max_calls = max_calls
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, client_key: str) -> tuple[bool, int]:
        """Return (allowed, retry_after_seconds)."""
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            q = self._hits[client_key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= self.max_calls:
                retry_after = max(1, int(self.window_seconds - (now - q[0])))
                return False, retry_after
            q.append(now)
            return True, 0


_fix_limiter = SlidingWindowRateLimiter(
    max_calls=int(os.getenv("RATE_LIMIT_FIX_PER_MIN", "5")),
    window_seconds=60,
)
_verify_limiter = SlidingWindowRateLimiter(
    max_calls=int(os.getenv("RATE_LIMIT_VERIFY_PER_MIN", "20")),
    window_seconds=60,
)


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def rate_limit_fix(request: Request) -> None:
    """Enforce rate limit on LLM-backed /api/fix calls."""
    allowed, retry_after = _fix_limiter.check(_client_ip(request))
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit exceeded for /api/fix. Retry in {retry_after}s.",
            headers={"Retry-After": str(retry_after)},
        )


def rate_limit_verify(request: Request) -> None:
    """Enforce rate limit on /api/verify and /api/runs/*/replay calls."""
    allowed, retry_after = _verify_limiter.check(_client_ip(request))
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit exceeded. Retry in {retry_after}s.",
            headers={"Retry-After": str(retry_after)},
        )
