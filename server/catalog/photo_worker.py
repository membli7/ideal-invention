"""Standalone Linux worker. Accept only JPEG bytes via stdin."""

import resource
import sys


def convert(raw: bytes) -> bytes:
    import numpy as np

    import simplejpeg

    height, width, color, _ = simplejpeg.decode_jpeg_header(raw, strict=True)
    if (
        min(height, width) < 1
        or max(height, width) > 4096
        or height * width > 4096 * 3072
        or color not in {"YCbCr", "RGB", "Gray"}
    ):
        raise ValueError
    pixels = simplejpeg.decode_jpeg(raw, colorspace="RGB", strict=True)
    if pixels.shape != (height, width, 3):
        raise ValueError
    step = (max(height, width) + 1023) // 1024
    small = np.ascontiguousarray(pixels[::step, ::step])
    return simplejpeg.encode_jpeg(small, quality=80, colorsubsampling="420")


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_AS, (384 << 20, 384 << 20))
    resource.setrlimit(resource.RLIMIT_CPU, (3, 3))
    encoded = convert(sys.stdin.buffer.read((2 << 20) + 1))
    if len(encoded) > 512 * 1024:
        raise SystemExit(1)
    sys.stdout.buffer.write(encoded)
