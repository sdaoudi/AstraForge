"""Repository URL normalization helpers."""

from __future__ import annotations

from urllib.parse import urlparse


def normalize_repository_reference(repository: str, base_url: str | None = None) -> str:
    """Normalize repository input to avoid double base URLs or missing schemes."""
    repo = (repository or "").strip()
    if not repo:
        return repo

    lower = repo.lower()
    last_https = lower.rfind("https://")
    last_http = lower.rfind("http://")
    scheme_index = max(last_https, last_http)
    if scheme_index > 0:
        repo = repo[scheme_index:]
        lower = repo.lower()

    if lower.startswith(("http://", "https://", "ssh://")) or repo.startswith("git@"):
        return repo

    if "/" in repo:
        host = repo.split("/")[0]
        if "." in host or ":" in host:
            scheme = "https"
            if base_url:
                parsed = urlparse(base_url)
                if parsed.scheme:
                    scheme = parsed.scheme
            repo = repo.lstrip("/")
            return f"{scheme}://{repo}"

    return repo
