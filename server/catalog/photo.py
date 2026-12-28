"""Bound product uploads before parsing. Do not retain client metadata."""

import asyncio
import sys
from pathlib import Path

MAX_UPLOAD = 2 * 1024 * 1024
MAX_PHOTO = 512 * 1024
_WORKER = Path(__file__).with_name("photo_worker.py").resolve()


class InvalidPhoto(ValueError):
    pass


def _check(data: bytes, limit: int) -> None:
    if not (
        4 < len(data) <= limit
        and data.startswith(b"\xff\xd8")
        and data.endswith(b"\xff\xd9")
    ):
        raise InvalidPhoto


async def _convert(data: bytes) -> bytes:
    worker = await asyncio.create_subprocess_exec(
        sys.executable,
        "-I",
        "-B",
        str(_WORKER),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        env={"OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"},
        cwd="/",
    )
    try:
        output, _ = await asyncio.wait_for(worker.communicate(data), timeout=5)
    except TimeoutError:
        if worker.returncode is None:
            try:
                worker.kill()
            except ProcessLookupError:
                pass
        await worker.communicate()
        raise InvalidPhoto from None
    if worker.returncode != 0:
        raise InvalidPhoto
    return output


def prepare_photo(data: bytes) -> bytes:
    _check(data, MAX_UPLOAD)
    try:
        result = asyncio.run(_convert(data))
    except OSError:
        raise InvalidPhoto from None
    _check(result, MAX_PHOTO)
    return result
