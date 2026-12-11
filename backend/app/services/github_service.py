import re
import tempfile
import zipfile
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from io import BytesIO
from typing import Iterator

import httpx

from app.config import settings


GITHUB_API = "https://api.github.com"
MAX_ARCHIVE_SIZE = 50 * 1024 * 1024
MAX_EXTRACTED_SIZE = 150 * 1024 * 1024
MAX_FILES = 5000


@contextmanager
def fetch_pr_source(
    repository: str,
    pr_number: int,
) -> Iterator[Path]:
    """
    Retrieve a PR's exact head revision into a temporary directory.

    Supports public repositories without authentication and private
    repositories when GITHUB_TOKEN is configured.
    """

    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("Repository must be in owner/repository format")

    if pr_number <= 0:
        raise ValueError("PR number must be positive")

    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    if settings.GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {settings.GITHUB_TOKEN}"

    with httpx.Client(
        headers=headers,
        follow_redirects=True,
        timeout=30.0,
    ) as client:

        pr_url = f"{GITHUB_API}/repos/{repository}/pulls/{pr_number}"

        response = client.get(pr_url)
        response.raise_for_status()

        pr_data = response.json()
        head_sha = pr_data["head"]["sha"]

        if not re.fullmatch(r"[a-fA-F0-9]{40}", head_sha):
            raise RuntimeError("GitHub returned an invalid PR head SHA")

        archive_url = (
            f"{GITHUB_API}/repos/{repository}/zipball/{head_sha}"
        )

        archive_response = client.get(archive_url)
        archive_response.raise_for_status()

        if len(archive_response.content) > MAX_ARCHIVE_SIZE:
            raise RuntimeError("Repository archive exceeds the size limit")

    with tempfile.TemporaryDirectory(prefix="pr_sentinel_") as temp_dir:
        extraction_root = Path(temp_dir).resolve()
        total_size = 0
        file_count = 0

        try:
            with zipfile.ZipFile(
                BytesIO(archive_response.content)
            ) as archive:

                for member in archive.infolist():
                    if member.is_dir():
                        continue

                    file_count += 1
                    total_size += member.file_size

                    if file_count > MAX_FILES:
                        raise RuntimeError("Repository contains too many files")

                    if total_size > MAX_EXTRACTED_SIZE:
                        raise RuntimeError(
                            "Extracted repository exceeds the size limit"
                        )

                    member_path = PurePosixPath(member.filename)

                    if (
                        member_path.is_absolute()
                        or ".." in member_path.parts
                    ):
                        raise RuntimeError(
                            "Unsafe path found in repository archive"
                        )

                    # Reject symbolic links.
                    if (member.external_attr >> 16) & 0o170000 == 0o120000:
                        raise RuntimeError(
                            "Symbolic links are not allowed in the archive"
                        )

                    destination = (
                        extraction_root.joinpath(*member_path.parts)
                    ).resolve()

                    if not destination.is_relative_to(extraction_root):
                        raise RuntimeError(
                            "Archive attempted to escape extraction directory"
                        )

                    destination.parent.mkdir(
                        parents=True,
                        exist_ok=True,
                    )

                    with archive.open(member) as source:
                        with destination.open("wb") as target:
                            while True:
                                chunk = source.read(1024 * 1024)
                                if not chunk:
                                    break
                                target.write(chunk)

        except zipfile.BadZipFile as exc:
            raise RuntimeError("GitHub returned an invalid ZIP archive") from exc

        repository_roots = [
            path for path in extraction_root.iterdir()
            if path.is_dir()
        ]

        if len(repository_roots) != 1:
            raise RuntimeError("Unexpected GitHub archive structure")

        yield repository_roots[0]
