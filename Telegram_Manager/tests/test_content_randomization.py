import asyncio
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("API_ID", "1001")
os.environ.setdefault("API_HASH", "hash")
os.environ.setdefault("BOT_TOKEN", "123:token")
os.environ.setdefault("ADMIN_IDS", "1")
os.environ.setdefault("OWNER_IDS", "1")
os.environ.setdefault("DB_NAME", ":memory:")

from Telegram_Manager.modules.admin_bot import (  # noqa: E402
    parse_spintax,
    prepare_unique_photo_payload,
    randomize_photo_hash,
)

try:
    from PIL import Image
except Exception:  # pragma: no cover
    Image = None


class _DummyWorker:
    async def download_media(self, photo_source, in_memory=True):
        raise RuntimeError("download failed")


class ContentRandomizationTests(unittest.TestCase):
    def test_parse_spintax_flat(self):
        src = "Hello {friend|bro|mate}"
        results = {parse_spintax(src) for _ in range(50)}
        self.assertTrue(results.issubset({"Hello friend", "Hello bro", "Hello mate"}))
        self.assertGreaterEqual(len(results), 2)

    def test_parse_spintax_nested_and_invalid(self):
        src = "{A|{B|C}}"
        results = {parse_spintax(src) for _ in range(50)}
        self.assertTrue(results.issubset({"A", "B", "C"}))
        self.assertGreaterEqual(len(results), 2)
        self.assertEqual(parse_spintax("Hello {friend"), "Hello {friend")
        self.assertIsNone(parse_spintax(None))
        self.assertEqual(parse_spintax(""), "")

    @unittest.skipIf(Image is None, "Pillow is not installed")
    def test_randomize_photo_hash_returns_bytesio_or_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "img.jpg"
            img = Image.new("RGB", (64, 64), color=(120, 90, 30))
            img.save(str(p), format="JPEG")
            original = p.read_bytes()

            randomized = randomize_photo_hash(str(p))
            self.assertTrue(hasattr(randomized, "getvalue"))
            self.assertEqual(getattr(randomized, "name", ""), "image.jpg")
            self.assertNotEqual(original, randomized.getvalue())

            fallback = randomize_photo_hash(str(p) + ".missing")
            self.assertEqual(fallback, str(p) + ".missing")

    @unittest.skipIf(Image is None, "Pillow is not installed")
    def test_prepare_unique_photo_payload_path_and_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "img.jpg"
            img = Image.new("RGB", (32, 32), color=(10, 20, 30))
            img.save(str(p), format="JPEG")

            out = asyncio.run(prepare_unique_photo_payload(_DummyWorker(), str(p)))
            self.assertTrue(hasattr(out, "getvalue"))
            self.assertEqual(getattr(out, "name", ""), "image.jpg")

            out_bad = asyncio.run(prepare_unique_photo_payload(_DummyWorker(), "file_id_123"))
            self.assertEqual(out_bad, "file_id_123")


if __name__ == "__main__":
    unittest.main()

