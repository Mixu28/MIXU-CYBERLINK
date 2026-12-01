"""MIXU CYBERLINK - GitHub Release Engine V1.0."""

import json
import re
import urllib.request
import urllib.error

from core.update_manager import compare_versions


class ReleaseError(RuntimeError):

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def release_endpoint(repository):

    if not repository:
        raise ReleaseError("no_repository")

    if not re.fullmatch(
        r"[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+",
        repository
    ):
        raise ReleaseError("invalid_repository")

    return (
        "https://api.github.com/repos/"
        + repository
        + "/releases/latest"
    )


def parse_release(payload, current):

    if not isinstance(payload, dict):
        raise ReleaseError("invalid_response")

    if (
        payload.get("draft") is not False
        or payload.get("prerelease") is not False
    ):
        raise ReleaseError("unstable_release")

    tag = payload.get("tag_name")

    if not isinstance(tag, str):
        raise ReleaseError("invalid_response")

    try:
        comparison = compare_versions(current, tag)
    except ValueError:
        raise ReleaseError("invalid_version")

    states = {
        1: "update_available",
        0: "up_to_date",
        -1: "local_newer"
    }

    return {
        "tag": tag,
        "version": tag.removeprefix("v"),
        "status": states[comparison],
        "name": str(payload.get("name") or tag),
        "changelog": str(payload.get("body") or ""),
        "published_at": payload.get("published_at"),
        "signature_verified": False,
        "installation_available": False
    }


def fetch_latest_release(repository, current):

    endpoint = release_endpoint(repository)

    request = urllib.request.Request(
        endpoint,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "MIXU-CYBERLINK-3.0"
        }
    )

    try:

        with urllib.request.urlopen(
            request, timeout=10
        ) as response:

            if response.geturl() != endpoint:
                raise ReleaseError("unexpected_redirect")

            raw = response.read(2_000_001)

            if len(raw) > 2_000_000:
                raise ReleaseError("response_too_large")

    except urllib.error.HTTPError as error:

        if error.code == 404:
            raise ReleaseError("release_not_found")

        if error.code in (403, 429):
            raise ReleaseError("access_limited")

        raise ReleaseError("server_error")

    except (
        urllib.error.URLError,
        TimeoutError,
        OSError
    ):
        raise ReleaseError("connection_failed")

    try:
        payload = json.loads(raw)
    except (ValueError, UnicodeError):
        raise ReleaseError("invalid_response")

    return parse_release(payload, current)
