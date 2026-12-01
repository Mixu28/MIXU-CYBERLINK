"""MIXU CYBERLINK - Secure update download."""

import re
import os
import stat
import shutil
import time
import tempfile
import urllib.request

from pathlib import Path
from core.paths import DATA_DIR
from urllib.parse import urlsplit, quote

from core.update_security import (
    verify_update,
    TRUSTED_KEY,
    SecurityError
)

FILES = (
    ("manifest.json", 16384),
    ("manifest.sig", 64),
    ("update.tar.gz", 128 * 1024 * 1024)
)

HOSTS = {
    "github.com",
    "release-assets.githubusercontent.com",
    "objects.githubusercontent.com"
}


class DownloadError(RuntimeError):
    pass


def validate_url(url):

    parsed = urlsplit(url)

    if (
        parsed.scheme != "https"
        or parsed.hostname not in HOSTS
        or parsed.username is not None
        or parsed.password is not None
        or parsed.port not in (None, 443)
    ):
        raise DownloadError("unsafe_download_url")

    return url


class SafeRedirect(urllib.request.HTTPRedirectHandler):

    def redirect_request(
        self, req, fp, code, msg,
        headers, newurl
    ):

        validate_url(newurl)

        return super().redirect_request(
            req, fp, code, msg,
            headers, newurl
        )


def release_url(repository, tag, filename):

    if not isinstance(repository, str):
        raise DownloadError("invalid_repository")

    if not re.fullmatch(
        r"[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+",
        repository
    ):
        raise DownloadError("invalid_repository")

    if repository.split("/")[1] in (".", ".."):
        raise DownloadError("invalid_repository")

    if not isinstance(tag, str) or not re.fullmatch(
        r"v?[0-9]{1,6}[.][0-9]{1,6}[.][0-9]{1,6}",
        tag
    ):
        raise DownloadError("invalid_version")

    if filename not in dict(FILES):
        raise DownloadError("invalid_download_file")

    return (
        "https://github.com/"
        + repository
        + "/releases/download/"
        + quote(tag, safe="")
        + "/"
        + filename
    )


def download_file(
    url, target, limit, cancel, progress
):

    validate_url(url)

    if cancel.is_set():
        raise DownloadError("cancelled")

    opener = urllib.request.build_opener(
        SafeRedirect()
    )

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "MIXU-CYBERLINK-3.0"
        }
    )

    received = 0
    deadline = time.monotonic() + 300

    with opener.open(
        request, timeout=15
    ) as response:

        validate_url(response.geturl())

        length = response.headers.get(
            "Content-Length"
        )

        expected = int(length) if length else None

        if expected is not None:

            if not 0 < expected <= limit:
                raise DownloadError(
                    "download_size_invalid"
                )

        with Path(target).open("xb") as output:

            while True:

                if cancel.is_set():
                    raise DownloadError("cancelled")

                if time.monotonic() > deadline:
                    raise DownloadError("download_timeout")

                chunk = response.read(65536)

                if not chunk:
                    break

                received += len(chunk)

                if received > limit:
                    raise DownloadError(
                        "download_size_invalid"
                    )

                output.write(chunk)

                if expected:
                    progress(
                        min(100, received * 100 // expected)
                    )
                else:
                    progress(None)

    if received == 0:
        raise DownloadError("download_incomplete")

    if expected is not None and received != expected:
        raise DownloadError("download_incomplete")

    progress(100)


def pending_download_directory():

    directory = DATA_DIR / "pending-updates"

    directory.mkdir(
        parents=True,
        exist_ok=True,
        mode=0o700
    )

    info = directory.lstat()

    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or stat.S_IMODE(info.st_mode) != 0o700
    ):
        raise DownloadError("unsafe_download_directory")

    return directory


def retain_verified_download(stage, result):

    directory = pending_download_directory()

    destination = Path(tempfile.mkdtemp(
        prefix="verified-",
        dir=directory
    ))

    try:

        for filename, limit in FILES:

            source = stage / filename
            target = destination / filename

            shutil.copyfile(source, target)
            target.chmod(0o600)

        result = dict(result)

        result["staged_directory"] = str(destination)
        result["installation_available"] = False

        return result

    except Exception:

        shutil.rmtree(destination)
        raise


def download_and_verify(
    repository,
    tag,
    current,
    cancel,
    progress,
    public_key=TRUSTED_KEY
):

    if not Path(public_key).is_file():
        raise SecurityError("trusted_key_missing")

    with tempfile.TemporaryDirectory(
        prefix="mixu-update-download-"
    ) as directory:

        stage = Path(directory)

        for index, (filename, limit) in enumerate(FILES):

            def report(percent):

                if percent is None:
                    progress(None)
                else:
                    progress(
                        (index * 100 + percent) // len(FILES)
                    )

            download_file(
                release_url(repository, tag, filename),
                stage / filename,
                limit,
                cancel,
                report
            )

        if cancel.is_set():
            raise DownloadError("cancelled")

        result = verify_update(
            stage / "update.tar.gz",
            stage / "manifest.json",
            stage / "manifest.sig",
            current,
            public_key=public_key
        )

        if result["version"] != tag.removeprefix("v"):
            raise SecurityError("release_version_mismatch")

        if cancel.is_set():
            raise DownloadError("cancelled")

        result = retain_verified_download(
            stage,
            result
        )

        progress(100)

        return result
