import gzip
import hashlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from email.message import Message
from email.utils import format_datetime
from http.client import IncompleteRead
from pathlib import Path
from unittest.mock import call, patch
from urllib.error import HTTPError, URLError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import download_projects as downloader
from snapshot_reader import read_snapshot


def response(records):
    return io.BytesIO(json.dumps(records).encode("utf-8"))


def http_error(status, retry_after=None):
    headers = Message()
    if retry_after is not None:
        headers["Retry-After"] = retry_after
    return HTTPError(downloader.BASE_URL, status, "Failure", headers, None)


class AcquisitionStartupTests(unittest.TestCase):
    def test_commands_start_without_generated_catalog(self):
        scripts = Path(__file__).resolve().parents[1] / "scripts"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shutil.copytree(scripts, root / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
            for command in ("download_projects.py", "check_project_count.py"):
                with self.subTest(command=command):
                    result = subprocess.run(
                        [sys.executable, str(root / "scripts" / command), "--help"],
                        cwd=root, capture_output=True, text=True, timeout=10,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)


class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name) / "export"
        self.public_count = patch.object(downloader, "observe_public_count", return_value={
            "count": 2, "observed_at": "2026-11-30T07:00:00+00:00",
            "url": "https://www.bestpractices.dev/en/projects",
        }).start()
        self.sleep = patch.object(downloader.time, "sleep").start()
        self.addCleanup(patch.stopall)

    def assert_unpublished(self):
        self.assertFalse((self.directory / "projects.json").exists())
        self.assertTrue((self.directory / "projects.json.partial").exists())
        metadata = json.loads((self.directory / "acquisition.json").read_text())
        self.assertIsNone(metadata["completed_at"])

    def test_pagination_preserves_fields_and_produces_builder_layout(self):
        records = [{"name": "Café", "id": 7, "rights": "CC-BY-3.0+"},
                   {"id": 12, "nested": {"z": 1, "a": 2}}]
        with patch.object(downloader, "urlopen", side_effect=[
                response(records[:1]), response(records[1:]), response([])]) as fetch:
            result = downloader.download(self.directory)
        snapshot = self.directory / "projects.json"
        self.assertEqual(list(read_snapshot(snapshot)), records)
        self.assertEqual(result["public_count_before"], self.public_count.return_value)
        self.assertEqual(result["projects"], 2)
        self.assertEqual(result["pages"], 2)
        self.assertEqual(result["source"], downloader.BASE_URL)
        self.assertIsNotNone(result["completed_at"])
        self.assertEqual(result["bytes"], snapshot.stat().st_size)
        self.assertEqual(result["sha256"], hashlib.sha256(snapshot.read_bytes()).hexdigest())
        self.assertEqual(json.loads((self.directory / "acquisition.json").read_text()), result)
        self.assertFalse((self.directory / "projects.json.partial").exists())
        self.assertEqual([item.args[0].full_url for item in fetch.call_args_list],
                         [f"{downloader.BASE_URL}?page={page}" for page in (1, 2, 3)])
        self.sleep.assert_has_calls([call(1), call(1)])

    def test_raw_pages_retain_exact_response_bytes_and_hashes(self):
        body = b'[ { "id": 1, "name": "Caf\\u00e9" } ]\n'
        terminal = b' [] \n'
        with patch.object(downloader, "urlopen", side_effect=[io.BytesIO(body), io.BytesIO(terminal)]) as fetch:
            result = downloader.download(self.directory)
        self.assertEqual(len(result["raw_pages"]), 2)
        for entry, expected in zip(result["raw_pages"], [body, terminal], strict=True):
            content = (self.directory / entry["file"]).read_bytes()
            self.assertEqual(gzip.decompress(content), expected)
            self.assertEqual(hashlib.sha256(content).hexdigest(), entry["sha256"])
        self.assertFalse(fetch.call_args_list[0].args[0].has_header("Accept"))
        self.assertEqual(self.sleep.call_args_list, [call(1), call(1)])

    def test_unavailable_initial_public_count_stops_before_export(self):
        self.public_count.side_effect = ValueError("Public count unavailable")
        with patch.object(downloader, "write_export") as export:
            with self.assertRaisesRegex(ValueError, "Public count unavailable"):
                downloader.download(self.directory)
        export.assert_not_called()
        self.assertFalse((self.directory / "projects.json").exists())
        metadata = json.loads((self.directory / "acquisition.json").read_text())
        self.assertIsNone(metadata["completed_at"])

    def test_object_key_order_does_not_change_digest(self):
        with patch.object(downloader, "urlopen", side_effect=[
                response([{"id": 1, "x": {"b": 2, "a": 1}}]), response([]),
                response([{"x": {"a": 1, "b": 2}, "id": 1}]), response([])]):
            first = downloader.download(self.directory)
            second = downloader.download(self.directory.with_name("second"))
        self.assertEqual(first["sha256"], second["sha256"])

    def test_existing_directory_is_not_touched(self):
        self.directory.mkdir()
        sentinel = self.directory / "projects.json"
        sentinel.write_text("original")
        with patch.object(downloader, "urlopen") as fetch:
            with self.assertRaises(FileExistsError):
                downloader.download(self.directory)
        fetch.assert_not_called()
        self.assertEqual(sentinel.read_text(), "original")

    def test_empty_export_is_not_published(self):
        with patch.object(downloader, "urlopen", return_value=response([])):
            with self.assertRaisesRegex(ValueError, "empty export"):
                downloader.download(self.directory)
        self.assert_unpublished()

    def test_duplicate_ids_across_pages_are_not_published(self):
        with patch.object(downloader, "urlopen", side_effect=[
                response([{"id": 1}]), response([{"id": 1}])]):
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                downloader.download(self.directory)
        self.assert_unpublished()

    def test_invalid_ids_are_rejected(self):
        for identifier in (None, True, "1", 0, -1, 1.5, 2 ** 63):
            with self.subTest(identifier=identifier):
                with self.assertRaisesRegex(ValueError, "Project ID"):
                    downloader.validate_ids([{"id": identifier}], set())

    def test_invalid_page_shapes_and_truncated_json_are_not_published(self):
        for payload in (b"{}", b"[1]", b"[{\"id\":1}"):
            with self.subTest(payload=payload):
                self.directory = self.directory.with_name(f"export-{payload.hex()}")
                with patch.object(downloader, "urlopen", return_value=io.BytesIO(payload)):
                    with self.assertRaises(ValueError):
                        downloader.download(self.directory)
                self.assert_unpublished()

    def test_unterminated_pagination_is_not_published(self):
        with patch.object(downloader, "MAX_PAGES", 2), patch.object(
                downloader, "urlopen", side_effect=[response([{"id": 1}]), response([{"id": 2}])]):
            with self.assertRaisesRegex(ValueError, "terminal empty page"):
                downloader.download(self.directory)
        self.assert_unpublished()

    def test_nan_record_is_not_published(self):
        with patch.object(downloader, "urlopen", return_value=response([{"id": 1, "x": float("nan")}])):
            with self.assertRaises(ValueError):
                downloader.download(self.directory)
        self.assert_unpublished()

    def test_retry_transient_http_then_preserve_pagination(self):
        with patch.object(downloader, "urlopen", side_effect=[
                http_error(503), response([{"id": 1}]), http_error(429, "7"), response([])]) as fetch:
            result = downloader.download(self.directory)
        self.assertEqual(result["projects"], 1)
        self.assertEqual(fetch.call_count, 4)
        self.assertEqual(self.sleep.call_args_list, [call(1), call(1), call(1), call(7)])

    def test_network_retries_are_bounded(self):
        with patch.object(downloader, "urlopen", side_effect=URLError("offline")) as fetch:
            with self.assertRaises(URLError):
                downloader.download(self.directory)
        self.assertEqual(fetch.call_count, downloader.MAX_ATTEMPTS)
        self.assertEqual(self.sleep.call_args_list, [call(1), call(1), call(2), call(4)])
        self.assert_unpublished()

    def test_timeout_and_incomplete_http_read_are_retried(self):
        with patch.object(downloader, "urlopen", side_effect=[
                TimeoutError(), IncompleteRead(b"partial"), response([{"id": 1}]), response([])]):
            self.assertEqual(downloader.download(self.directory)["projects"], 1)
        self.assertEqual(self.sleep.call_args_list, [call(1), call(1), call(2), call(1)])

    def test_permanent_http_error_is_not_retried(self):
        with patch.object(downloader, "urlopen", side_effect=http_error(404)) as fetch:
            with self.assertRaises(HTTPError):
                downloader.download(self.directory)
        self.assertEqual(fetch.call_count, 1)
        self.sleep.assert_called_once_with(1)
        self.assert_unpublished()

    def test_excessive_retry_after_aborts_without_sleep(self):
        with patch.object(downloader, "urlopen", side_effect=http_error(429, "121")) as fetch:
            with self.assertRaisesRegex(ValueError, "Retry-After exceeds"):
                downloader.download(self.directory)
        self.assertEqual(fetch.call_count, 1)
        self.sleep.assert_called_once_with(1)
        self.assert_unpublished()

    def test_retry_after_http_date_is_honored(self):
        date = datetime.now(timezone.utc) + timedelta(seconds=30)
        delay = downloader.retry_delay(http_error(503, format_datetime(date, usegmt=True)), 0)
        self.assertGreater(delay, 28)
        self.assertLessEqual(delay, 30)


if __name__ == "__main__":
    unittest.main()
