"""MIXU CYBERLINK - Bounded update transfer protocol."""

import struct
import stat
import os

from pathlib import Path

MAGIC = b"MIXUUPDATE01"

FILES = (
    ("manifest.json", 16384),
    ("manifest.sig", 64),
    ("update.tar.gz", 128 * 1024 * 1024)
)

CHUNK = 65536


class TransferError(RuntimeError):
    pass


def read_exact(stream, size):

    result = bytearray()

    while len(result) < size:

        chunk = stream.read(size - len(result))

        if not chunk:
            raise TransferError("incomplete_transfer")

        result.extend(chunk)

    return bytes(result)


def send_update(directory, stream):

    directory = Path(directory)

    stream.write(MAGIC)

    for name, limit in FILES:

        path = directory / name

        fd = os.open(
            path,
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        )

        with os.fdopen(fd, "rb") as source:

            info = os.fstat(source.fileno())

            if not stat.S_ISREG(info.st_mode):
                raise TransferError("invalid_source_file")

            size = info.st_size

            if not 0 < size <= limit:
                raise TransferError("invalid_transfer_size")

            if name == "manifest.sig" and size != 64:
                raise TransferError("invalid_signature_size")

            stream.write(struct.pack(">Q", size))

            remaining = size

            while remaining:

                chunk = source.read(
                    min(CHUNK, remaining)
                )

                if not chunk:
                    raise TransferError("source_file_changed")

                stream.write(chunk)

                remaining -= len(chunk)

            if source.read(1):
                raise TransferError("source_file_changed")

    stream.flush()


def receive_update(stream, destination):

    destination = Path(destination)

    if not destination.is_dir():
        raise TransferError("invalid_destination")

    if any(destination.iterdir()):
        raise TransferError("destination_not_empty")

    created = []

    try:

        if read_exact(stream, len(MAGIC)) != MAGIC:
            raise TransferError("invalid_transfer_header")

        for name, limit in FILES:

            size = struct.unpack(
                ">Q",
                read_exact(stream, 8)
            )[0]

            if not 0 < size <= limit:
                raise TransferError("invalid_transfer_size")

            if name == "manifest.sig" and size != 64:
                raise TransferError("invalid_signature_size")

            path = destination / name

            fd = os.open(
                path,
                os.O_WRONLY
                | os.O_CREAT
                | os.O_EXCL
                | os.O_NOFOLLOW,
                0o600
            )

            created.append(path)

            with os.fdopen(fd, "wb") as output:

                os.fchmod(output.fileno(), 0o600)

                remaining = size

                while remaining:

                    chunk = read_exact(
                        stream,
                        min(CHUNK, remaining)
                    )

                    output.write(chunk)

                    remaining -= len(chunk)

                output.flush()
                os.fsync(output.fileno())

        if stream.read(1):
            raise TransferError("unexpected_transfer_data")

        return tuple(created)

    except Exception:

        for path in created:
            path.unlink(missing_ok=True)

        raise
