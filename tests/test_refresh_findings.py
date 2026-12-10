import fcntl
import gzip
import hashlib
import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from findings_store import (
    CACHED_STORES,
    LEGACY_STUDY_FILES,
    PRE_BASELINE_STUDY_FILES,
    STUDY_FILES,
    FindingsReplaced,
    FindingsStore,
    FindingsUnavailable,
    decode_artifact,
    encoded,
    generation_identity,
    read_manifest,
)
from refresh_findings import acquisition_identity, main, refresh, run_study


def validate_fixture(artifact):
    if set(artifact) - {"auxiliary_files"} != {"snapshot", "study", "observation"}:
        raise ValueError("Invalid fixture artifact")


class FindingsRefreshTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.snapshot = self.root / "projects.json"
        self.published = self.root / "published"
        self.catalog = self.root / "catalog"
        self.calls = []
        clock = patch("refresh_findings.timestamp", return_value="2026-12-03T12:00:00+00:00")
        clock.start()
        self.addCleanup(clock.stop)
        self.validators = dict.fromkeys(STUDY_FILES, validate_fixture)
        self.write_snapshot("first")

    def write_snapshot(self, name):
        self.snapshot.write_text(json.dumps([{"id": 1, "name": name}]))
        acquisition = {"sha256": hashlib.sha256(self.snapshot.read_bytes()).hexdigest(),
                       "started_at": "2026-12-01T04:02:11+00:00",
                       "completed_at": "2026-12-01T04:18:33+00:00", "projects": 1}
        self.snapshot.with_name("acquisition.json").write_bytes(encoded(acquisition))
        self.identity = acquisition_identity(self.snapshot)

    def runner(self, study, snapshot, catalog, output):
        self.calls.append((study, snapshot, catalog, output))
        artifact = {"snapshot": self.identity, "study": study, "observation": self.identity["sha256"]}
        self.write_artifact(output / STUDY_FILES[study], artifact)
        (output / "report.md").write_text(f"Report for {study}\n")

    def write_artifact(self, path, artifact):
        content = encoded(artifact)
        path.write_bytes(gzip.compress(content, mtime=0) if path.suffix == ".gz" else content)

    def publish(self, runner=None):
        return refresh(self.snapshot, self.catalog, self.published, runner or self.runner, self.validators)

    def reader(self, study="languages", validator=validate_fixture):
        return FindingsStore(self.published / STUDY_FILES[study], validator, "Findings unavailable")

    def test_refresh_runs_each_entry_point_and_reuses_byte_identical_publication(self):
        result = self.publish()
        self.assertEqual([call[0] for call in self.calls], list(STUDY_FILES))
        self.assertTrue(all(call[1] == self.snapshot and call[2] == self.catalog for call in self.calls))
        pointer = self.published / "current.json"
        before = pointer.read_bytes()
        manifest = read_manifest(pointer)
        self.assertEqual(manifest["snapshot"], self.identity)
        self.assertEqual(manifest["format_version"], 3)
        self.assertEqual(manifest["analysis"], {"started_at": "2026-12-03T12:00:00+00:00", "completed_at": "2026-12-03T12:00:00+00:00"})
        self.assertEqual(result["generation"], manifest["generation"])
        for study, name in STUDY_FILES.items():
            self.assertTrue((Path(result["directory"]) / study / name).is_file())
            self.assertEqual(self.reader(study).load()["study"], study)
        self.assertEqual(self.publish(), result)
        self.assertEqual(pointer.read_bytes(), before)
        self.assertEqual(len(list((self.published / "generations").iterdir())), 1)

    def test_failed_study_or_invalid_snapshot_never_selects_a_partial_publication(self):
        self.publish()
        before = (self.published / "current.json").read_bytes()
        self.write_snapshot("second")

        def fail_last(study, snapshot, catalog, output):
            self.runner(study, snapshot, catalog, output)
            if study == next(reversed(STUDY_FILES)):
                raise subprocess.CalledProcessError(1, ["last-study"])

        with self.assertRaises(subprocess.CalledProcessError):
            self.publish(fail_last)
        self.assertEqual((self.published / "current.json").read_bytes(), before)

        self.assertFalse(list(self.published.glob(".findings-*")))
        self.snapshot.write_text("changed after acquisition")
        with self.assertRaisesRegex(ValueError, "checksum"):
            self.publish()
        self.assertEqual((self.published / "current.json").read_bytes(), before)

    def test_six_study_publication_remains_readable_until_baseline_refresh(self):
        self.publish()
        manifest = json.loads((self.published / "current.json").read_bytes())
        studies = {study: manifest["studies"][study] for study in PRE_BASELINE_STUDY_FILES}
        hashes = {study: entry["sha256"] for study, entry in studies.items()}
        generation = generation_identity(manifest["snapshot"], hashes, manifest["analysis"])
        old_directory = self.published / "generations" / manifest["generation"]
        old_directory.rename(self.published / "generations" / generation)
        for study, entry in studies.items():
            entry["path"] = f"generations/{generation}/{study}/{PRE_BASELINE_STUDY_FILES[study]}"
        manifest.update(generation=generation, studies=studies)
        (self.published / "current.json").write_bytes(encoded(manifest))
        self.assertEqual(self.reader().load()["study"], "languages")
        with self.assertRaises(FindingsUnavailable):
            self.reader("baseline-requirements").load()

    def test_each_real_run_has_its_own_bound_analysis_interval(self):
        with patch("refresh_findings.timestamp", side_effect=["2026-12-03T12:00:00Z", "2026-12-03T12:02:00Z"]):
            first = self.publish()
        original = self.reader().load()
        self.assertEqual(original["snapshot"]["analysis_started_at"], "2026-12-03T12:00:00Z")
        self.assertEqual(original["snapshot"]["analysis_completed_at"], "2026-12-03T12:02:00Z")
        self.assertEqual(original["snapshot"]["acquisition_started_at"], "2026-12-01T04:02:11+00:00")
        with patch("refresh_findings.timestamp", side_effect=["2026-12-04T12:00:00Z", "2026-12-04T12:03:00Z"]):
            content = {study: (Path(first["directory"]) / study / name).read_bytes() for study, name in STUDY_FILES.items()}
            second = self.publish()
        self.assertNotEqual(first["generation"], second["generation"])
        self.assertFalse(Path(first["directory"]).exists())
        with self.assertRaises(FindingsUnavailable):
            self.reader().load(first["generation"])
        for study, name in STUDY_FILES.items():
            self.assertEqual(content[study], (Path(second["directory"]) / study / name).read_bytes())
        pointer = self.published / "current.json"
        manifest = json.loads(pointer.read_bytes())
        manifest["analysis"]["completed_at"] = "2026-12-04T12:04:00Z"
        pointer.write_bytes(encoded(manifest))
        with self.assertRaisesRegex(ValueError, "identity mismatch"):
            read_manifest(pointer)

    def test_invalid_run_intervals_cannot_replace_selected_publication(self):
        self.publish()
        pointer = self.published / "current.json"
        before = pointer.read_bytes()
        for times in (("2026-12-03T12:00:00Z", "2026-12-03T11:00:00Z"),
                      ("2026-11-01T12:00:00Z", "2026-12-03T12:00:00Z"),
                      ("2026-12-03T12:00:00", "2026-12-03T12:01:00Z")):
            with self.subTest(times=times), patch("refresh_findings.timestamp", side_effect=times):
                with self.assertRaises(ValueError):
                    self.publish()
                self.assertEqual(pointer.read_bytes(), before)

    def test_invalid_artifact_or_mixed_snapshot_is_rejected_before_publication(self):
        self.publish()
        before = (self.published / "current.json").read_bytes()
        self.write_snapshot("second")
        for broken in ({}, {"snapshot": {**self.identity, "sha256": "a" * 64}, "study": "languages", "observation": "bad"}):
            def inconsistent(study, snapshot, catalog, output, broken=broken):
                self.runner(study, snapshot, catalog, output)
                if study == "languages":
                    self.write_artifact(output / STUDY_FILES[study], broken)
            with self.assertRaises(ValueError):
                self.publish(inconsistent)
            self.assertEqual((self.published / "current.json").read_bytes(), before)

    def test_running_reader_sees_new_generation_and_rejects_removed_original_evidence(self):
        first = self.publish()
        validator = Mock(side_effect=validate_fixture)
        reader = self.reader(validator=validator)
        original = reader.load()
        self.assertEqual(reader.load(), original)
        self.assertEqual(validator.call_count, 1)
        self.write_snapshot("second")
        second = self.publish()
        updated = reader.load()
        self.assertNotEqual(first["generation"], second["generation"])
        self.assertNotEqual(updated["observation"], original["observation"])
        self.assertEqual(updated["snapshot"]["generation"], second["generation"])
        with self.assertRaisesRegex(FindingsReplaced, "Reload the page to view the current analysis"):
            reader.load(first["generation"])
        self.assertEqual(validator.call_count, 2)
        self.assertEqual(len(reader._cache), 1)
        self.assertEqual(list((self.published / "generations").iterdir()), [Path(second["directory"])])
        raw = json.loads((Path(second["directory"]) / "languages/languages.json").read_bytes())
        self.assertNotIn("generation", raw["snapshot"])

    def test_legacy_three_study_generation_is_replaced_after_new_studies_publish(self):
        hashes, content = {}, {}
        for study in LEGACY_STUDY_FILES:
            content[study] = encoded({"snapshot": self.identity, "study": study, "observation": "legacy"})
            if LEGACY_STUDY_FILES[study].endswith(".gz"):
                content[study] = gzip.compress(content[study], mtime=0)
            hashes[study] = hashlib.sha256(content[study]).hexdigest()
        generation = generation_identity(self.identity, hashes)
        manifest = {"format_version": 1, "generation": generation, "snapshot": self.identity, "studies": {}}
        for study, name in LEGACY_STUDY_FILES.items():
            relative = f"generations/{generation}/{study}/{name}"
            target = self.published / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content[study])
            manifest["studies"][study] = {"path": relative, "sha256": hashes[study]}
        (self.published / "generations" / generation / "manifest.json").write_bytes(encoded(manifest))
        (self.published / "current.json").write_bytes(encoded(manifest))
        reader = self.reader()
        self.assertEqual(reader.load()["observation"], "legacy")
        self.assertNotIn("analysis_completed_at", reader.load()["snapshot"])
        self.publish()
        self.assertNotEqual(reader.load()["observation"], "legacy")
        with self.assertRaises(FindingsUnavailable):
            reader.load(generation)
        for study in ("coupling", "mentions"):
            with self.assertRaises(FindingsUnavailable):
                self.reader(study).load(generation)

    def test_auxiliary_evidence_is_verified_before_selection_and_when_reusing_a_generation(self):
        self.publish()
        before = (self.published / "current.json").read_bytes()

        def runner(study, snapshot, catalog, output):
            self.runner(study, snapshot, catalog, output)
            if study == "coupling":
                evidence = b"original evidence"
                (output / "evidence.jsonl.gz").write_bytes(evidence)
                artifact = {"snapshot": self.identity, "study": study, "observation": "auxiliary",
                            "auxiliary_files": {"evidence.jsonl.gz": hashlib.sha256(evidence).hexdigest()}}
                self.write_artifact(output / STUDY_FILES[study], artifact)

        def invalid(study, snapshot, catalog, output):
            runner(study, snapshot, catalog, output)
            if study == "coupling":
                (output / "evidence.jsonl.gz").write_bytes(b"changed evidence")

        with self.assertRaisesRegex(ValueError, "Auxiliary.*checksum"):
            self.publish(invalid)
        self.assertEqual((self.published / "current.json").read_bytes(), before)
        result = self.publish(runner)
        selected = (self.published / "current.json").read_bytes()
        (Path(result["directory"]) / "coupling/evidence.jsonl.gz").write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError, "Auxiliary.*checksum"):
            self.publish(runner)
        self.assertEqual((self.published / "current.json").read_bytes(), selected)

    def test_parallel_cold_studies_do_not_parse_simultaneously(self):
        self.publish()
        active, maximum = 0, 0
        lock = threading.Lock()
        ready = threading.Barrier(2)

        def validate(artifact):
            nonlocal active, maximum
            with lock:
                active += 1
                maximum = max(maximum, active)
            time.sleep(0.02)
            validate_fixture(artifact)
            with lock:
                active -= 1

        def load(study):
            ready.wait(timeout=2)
            return self.reader(study, validate).load()["study"]

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(load, ("coupling", "mentions")))
        self.assertEqual(results, ["coupling", "mentions"])
        self.assertEqual(maximum, 1)

    def test_global_cache_evicts_old_studies_but_pinned_evidence_can_reload(self):
        publication = self.publish()
        validators = [Mock(side_effect=validate_fixture) for _ in range(3)]
        readers = [self.reader(study, validator) for study, validator in
                   zip(("requirements", "coupling", "mentions"), validators, strict=True)]
        first = readers[0].load()
        readers[1].load()
        readers[0].load()  # Touch the first study so the second becomes least recently used.
        readers[2].load()
        self.assertEqual(len(CACHED_STORES), 2)
        self.assertEqual(readers[1]._cache, {})
        self.assertEqual(validators[0].call_count, 1)
        readers[1].load(publication["generation"])
        self.assertEqual(validators[1].call_count, 2)
        self.assertEqual(readers[0].load(publication["generation"]), first)

    def test_streamed_json_preserves_unicode_escapes_and_rejects_invalid_escape_sequences(self):
        expected = {"非ASCII": ["café", "😀", "\\é", "\\\\😀", "literal \\u0041", "\r\n", "a" * 65535 + "😀"]}
        for ascii_only in (True, False):
            content = b"\xef\xbb\xbf" + json.dumps(expected, ensure_ascii=ascii_only).encode("utf-8")
            for compressed in (False, True):
                with self.subTest(ascii_only=ascii_only, compressed=compressed):
                    data = gzip.compress(content) if compressed else content
                    self.assertEqual(decode_artifact(data, "test.json.gz" if compressed else "test.json"), expected)
        for prefix in ("", "a" * 65534):
            for slashes in (1, 2, 3, 4):
                content = ('"' + prefix + "\\" * slashes + 'é"').encode("utf-8")
                for compressed in (False, True):
                    data = gzip.compress(content) if compressed else content
                    path = "test.json.gz" if compressed else "test.json"
                    with self.subTest(prefix_length=len(prefix), slashes=slashes, compressed=compressed):
                        if slashes % 2:
                            with self.assertRaises(ValueError):
                                decode_artifact(data, path)
                        else:
                            self.assertEqual(decode_artifact(data, path), json.loads(content))

    def test_corrupt_pointer_and_modified_artifacts_fail_and_recover(self):
        result = self.publish()
        reader = self.reader("mappings")
        expected = reader.load()
        pointer = self.published / "current.json"
        valid_pointer = pointer.read_bytes()
        for content in (b"{", b"{}", encoded({**json.loads(valid_pointer), "generation": "a" * 64})):
            pointer.write_bytes(content)
            with self.assertRaises(FindingsUnavailable):
                reader.load()
        pointer.write_bytes(valid_pointer)
        self.assertEqual(reader.load(), expected)
        artifact = Path(result["directory"]) / "mappings/mappings.json.gz"
        valid_artifact = artifact.read_bytes()
        artifact.write_bytes(b"bad compressed artifact")
        with self.assertRaises(FindingsUnavailable):
            reader.load()
        with self.assertRaisesRegex(ValueError, "modified"):
            self.publish()
        artifact.write_bytes(valid_artifact)
        self.assertEqual(reader.load(), expected)
        with self.assertRaises(ValueError):
            reader.load("../../outside")
        with self.assertRaises(FindingsUnavailable):
            reader.load("f" * 64)

    def test_standalone_artifacts_reload_without_a_manifest_and_validate_pins(self):
        path = self.root / "standalone.json"
        reader = FindingsStore(path, validate_fixture, "Unavailable")
        with self.assertRaises(FindingsUnavailable):
            reader.load()
        first = {"snapshot": self.identity, "study": "languages", "observation": "first"}
        self.write_artifact(path, first)
        original = reader.load()
        self.assertEqual(reader.load(original["snapshot"]["generation"]), original)
        self.write_artifact(path, {**first, "observation": "second"})
        self.assertEqual(reader.load()["observation"], "second")
        with self.assertRaises(FindingsUnavailable):
            reader.load(original["snapshot"]["generation"])
        compressed = self.root / "incomplete.json.gz"
        compressed.write_bytes(gzip.compress(encoded(first))[:12])
        with self.assertRaises(FindingsUnavailable):
            FindingsStore(compressed, validate_fixture, "Unavailable").load()
        malformed = bytearray(gzip.compress(encoded(first)))
        malformed[10] = 7  # Reserved DEFLATE block type after the valid gzip header.
        with self.assertRaises(zlib.error):
            gzip.decompress(malformed)
        compressed.write_bytes(malformed)
        with self.assertRaises(FindingsUnavailable):
            FindingsStore(compressed, validate_fixture, "Unavailable").load()

    def test_concurrent_refresh_is_rejected_and_cli_reports_success_and_failure(self):
        self.publish()
        with (self.published / ".refresh.lock").open("a+b") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaisesRegex(RuntimeError, "already running"):
                self.publish()
        with patch("refresh_findings.refresh", side_effect=ValueError("Test invalid input")):
            self.assertEqual(main(["--snapshot", str(self.snapshot)]), 1)
        with patch("refresh_findings.refresh", return_value={"snapshot": self.identity, "generation": "test"}):
            self.assertEqual(main(["--snapshot", str(self.snapshot)]), 0)
        with patch("refresh_findings.subprocess.run") as run:
            run_study("languages", self.snapshot, self.catalog, self.root / "out")
        arguments = run.call_args.args[0]
        self.assertEqual(arguments[0], sys.executable)
        self.assertTrue(arguments[1].endswith("findings/languages/run.py"))
        self.assertEqual(arguments[2:], ["--snapshot", str(self.snapshot), "--catalog-dir", str(self.catalog), "--output-dir", str(self.root / "out")])
        with patch("refresh_findings.subprocess.run") as run:
            run_study("missing-urls", self.snapshot, self.catalog, self.root / "out")
        self.assertEqual(run.call_args.args[0][-2:], ["--aggregate-only", "--runtime"])


if __name__ == "__main__":
    unittest.main()
