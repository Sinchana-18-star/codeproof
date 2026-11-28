"""Import a public GitHub repository as a ZIP.

Only github.com is ever contacted, and only at addresses built from a validated owner,
repository and branch, so a pasted link can't make the server fetch anything else.
"""
from __future__ import annotations

import io
import json
import re
import urllib.error
import urllib.parse
import urllib.request

from .project import MAX_TOTAL_BYTES, UploadError

REPO_URL = re.compile(
    r"^https?://(?:www\.)?github\.com/"
    r"(?P<owner>[A-Za-z0-9](?:[A-Za-z0-9-]{0,38}))/"
    r"(?P<repo>[A-Za-z0-9._-]{1,100}?)(?:\.git)?"
    r"(?:/tree/(?P<branch>[A-Za-z0-9._/-]{1,200}))?/?$"
)
TIMEOUT_SECONDS = 30
HEADERS = {"User-Agent": "CodeProof", "Accept": "application/vnd.github+json"}


def parse_repo_url(url: str) -> tuple[str, str, str | None]:
    match = REPO_URL.match(url.strip())
    if not match or match["repo"] in {".", ".."}:
        raise UploadError("Paste a GitHub repository link like https://github.com/owner/project")
    return match["owner"], match["repo"], match["branch"]


def _fetch(url: str, limit: int) -> bytes:
    """Downloads at most `limit` bytes; one more means the file is too big."""
    request = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        return response.read(limit + 1)


def download_repo(url: str) -> tuple[str, io.BytesIO]:
    """Returns the repository's name and its source as a ZIP."""
    owner, repo, branch = parse_repo_url(url)
    try:
        if branch is None:
            info = json.loads(_fetch(f"https://api.github.com/repos/{owner}/{repo}", 1024 * 1024))
            branch = info["default_branch"]
        archive = _fetch(
            f"https://codeload.github.com/{owner}/{repo}/zip/refs/heads/{urllib.parse.quote(branch)}",
            MAX_TOTAL_BYTES,
        )
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise UploadError("That repository or branch wasn't found. Only public repositories work.") from error
        if error.code in (403, 429):
            raise UploadError("GitHub is limiting requests right now. Try again in a few minutes.") from error
        raise UploadError(f"GitHub answered with an error ({error.code}).") from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise UploadError("Couldn't reach GitHub. Check the internet connection.") from error
    except (ValueError, KeyError) as error:
        raise UploadError("GitHub sent a reply CodeProof couldn't read.") from error

    if len(archive) > MAX_TOTAL_BYTES:
        raise UploadError("That repository is larger than the 50 MB limit.")
    return repo, io.BytesIO(archive)
