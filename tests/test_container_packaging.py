import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from web_assets import WebAssets


def runtime_copies():
    """Read explicit local COPY inputs in the final image stage."""
    copies = []
    for line in (ROOT / "Dockerfile").read_text().replace("\\\n", " ").splitlines():
        parts = shlex.split(line, comments=True)
        if not parts:
            continue
        if parts[0] == "FROM":
            copies.clear()
        elif parts[0] == "COPY" and not any(part.startswith("--from=") for part in parts):
            options = [part for part in parts[1:] if part.startswith("--")]
            paths = [part for part in parts[1:] if not part.startswith("--")]
            copies.append((options, paths[:-1], paths[-1]))
    return copies


class ContainerPackagingTests(unittest.TestCase):
    def test_packaged_service_imports_without_access_to_unshipped_repository_modules(self):
        context_rules = (ROOT / ".dockerignore").read_text().splitlines()
        copies = runtime_copies()
        sources = [source for _options, paths, _target in copies
                   for source in paths if source.startswith("scripts/")]
        self.assertTrue(sources, "The runtime image must contain service modules")
        self.assertIn("!scripts/", context_rules)
        with tempfile.TemporaryDirectory() as directory:
            packaged = Path(directory)
            (packaged / "scripts").mkdir()
            for source in sources:
                # Keep the explicit build-context allowlist in sync with COPY.
                self.assertIn("!" + source, context_rules, f"Build context excludes {source}")
                self.assertTrue((ROOT / source).is_file(), source)
                shutil.copyfile(ROOT / source, packaged / source)
            for _options, paths, _target in copies:
                for source in paths:
                    if source.startswith("catalog/"):
                        (packaged / source).parent.mkdir(exist_ok=True)
                        shutil.copyfile(ROOT / source, packaged / source)
            result = subprocess.run(
                [sys.executable, "-I", "-c", "import sys; sys.path.insert(0, sys.argv[1]); import service",
                 str(packaged / "scripts")],
                cwd=packaged, capture_output=True, text=True, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_data_inputs_are_explicit_read_only_files(self):
        expected = {"data/search.sqlite", "data/search.refresh.json", "data/capture/projects.json.gz",
                    "data/capture/acquisition.json"}
        context_rules = (ROOT / ".dockerignore").read_text().splitlines()
        actual = set()
        for options, sources, _target in runtime_copies():
            for source in sources:
                if source.startswith("data/"):
                    actual.add(source)
                    self.assertIn("--chmod=444", options)
                    self.assertIn("!" + source, context_rules)
        self.assertEqual(actual, expected)
        self.assertNotIn("!data/**", context_rules)
        self.assertNotIn("!data/raw/", context_rules)

    def test_capture_files_are_not_served_even_when_present_on_disk(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            web = root / "web/dist"
            web.mkdir(parents=True)
            (web / "index.html").write_text("<html></html>")
            capture = root / "data/capture"
            capture.mkdir(parents=True)
            for name in ("projects.json.gz", "acquisition.json"):
                (capture / name).write_bytes(b"captured content")
            assets = WebAssets(web)
            for path in ("/data/capture/projects.json.gz", "/data/capture/acquisition.json",
                         "/capture/projects.json.gz", "/assets/../../data/capture/projects.json.gz",
                         "/assets/%2e%2e/%2e%2e/data/capture/acquisition.json"):
                with self.subTest(path=path):
                    self.assertIsNone(assets.get(path))


if __name__ == "__main__":
    unittest.main()
