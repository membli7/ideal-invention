import unittest
from unittest.mock import patch

from catalog.photo import InvalidPhoto, prepare_photo


def sample(height: int = 48, width: int = 64) -> bytes:
    import numpy as np

    import simplejpeg

    pixels = np.zeros((height, width, 3), dtype=np.uint8)
    pixels[:, :, 0] = 230
    return simplejpeg.encode_jpeg(pixels)


class PhotoTests(unittest.TestCase):
    def test_fresh_jpeg_preserves_color_and_discards_comments_and_exif(self) -> None:
        import simplejpeg

        jpeg = sample()
        data = b"Exif\x00\x00private"
        size = (len(data) + 2).to_bytes(2)
        marked = (
            jpeg[:2] + b"\xff\xe1" + size + data + b"\xff\xfe" + size + data + jpeg[2:]
        )
        result = prepare_photo(marked)
        self.assertNotIn(b"private", result)
        pixels = simplejpeg.decode_jpeg(result)
        self.assertEqual(pixels.shape, (48, 64, 3))
        self.assertGreater(int(pixels[0, 0, 0]), 210)
        self.assertLess(int(pixels[0, 0, 1]), 20)

    def test_bound_dimensions_and_output_size(self) -> None:
        import simplejpeg

        result = prepare_photo(sample(1536, 2048))
        self.assertEqual(simplejpeg.decode_jpeg_header(result)[:2], (768, 1024))
        self.assertLessEqual(len(result), 512 * 1024)

    def test_reject_invalid_frames_and_excess_dimensions(self) -> None:
        photo = sample()
        for value in (
            b"\xff\xd8not an image\xff\xd9",
            photo[:-12] + photo[-2:],
            sample(2, 4097),
            sample(3200, 4000),
        ):
            with self.subTest(size=len(value)), self.assertRaises(InvalidPhoto):
                prepare_photo(value)

    def test_invalid_envelope_never_starts_decoder(self) -> None:
        with patch("catalog.photo._convert") as convert:
            for value in (
                b"",
                b"<svg/>",
                b"\xff\xd8truncated",
                b"\xff\xd8" + bytes(2 * 1024 * 1024 - 3) + b"\xff\xd9",
            ):
                with self.assertRaises(InvalidPhoto):
                    prepare_photo(value)
            convert.assert_not_called()

    def test_invalid_or_oversized_worker_response_is_discarded(self) -> None:
        for response in (b"", b"<svg/>", b"\xff\xd8" + bytes(512 * 1024) + b"\xff\xd9"):
            with (
                patch("catalog.photo._convert", return_value=response),
                self.assertRaises(InvalidPhoto),
            ):
                prepare_photo(sample())

    def test_timeout_kills_and_reaps_worker_and_never_passes_environment(self) -> None:
        from unittest.mock import AsyncMock, Mock

        child = Mock(returncode=None)
        child.communicate = AsyncMock(side_effect=[TimeoutError, (b"", None)])
        with (
            patch(
                "catalog.photo.asyncio.create_subprocess_exec", return_value=child
            ) as start,
            self.assertRaises(InvalidPhoto),
        ):
            prepare_photo(sample())
        child.kill.assert_called_once_with()
        self.assertEqual(child.communicate.await_count, 2)
        self.assertEqual(
            set(start.call_args.kwargs["env"]),
            {"OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS"},
        )
        self.assertNotIn("shell", start.call_args.kwargs)

    def test_unavailable_decoder_fails_closed_without_internal_details(self) -> None:
        with (
            patch(
                "catalog.photo.asyncio.create_subprocess_exec",
                side_effect=OSError("internal"),
            ),
            self.assertRaises(InvalidPhoto) as exc,
        ):
            prepare_photo(sample())
        self.assertNotIn("internal", str(exc.exception))
