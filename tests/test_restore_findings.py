import gzip
import io
import json
import subprocess
import sys
import tarfile
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from findings_store import STUDY_FILES, digest_bytes, encoded, make_manifest, read_manifest
from restore_findings import copy_publication, deployed_image, main, restore, run_command


class RestoreFindingsTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / "source"
        self.published = self.root / "restored"
        self.app = "example-app"
        self.image = f"registry.fly.io/{self.app}@sha256:{'a' * 64}"
        self.machine = {"state": "started", "config": {"services": [{"ports": [443]}]},
                        "image_ref": {"registry": "registry.fly.io", "repository": self.app, "digest": "sha256:" + "a" * 64}}
        snapshot = {"sha256": "b" * 64, "projects": 12, "acquired_at": "2026-12-01T07:30:00Z"}
        artifacts = {}
        for study, name in STUDY_FILES.items():
            artifact = {"snapshot": snapshot, "study": study,
                        "auxiliary_files": {"evidence.json": digest_bytes(b"[]\n")}}
            data = encoded(artifact)
            artifacts[study] = gzip.compress(data, mtime=0) if name.endswith(".gz") else data
        self.manifest = make_manifest(snapshot, {study: digest_bytes(data) for study, data in artifacts.items()},
                                      {"started_at": "2026-12-01T07:31:00Z", "completed_at": "2026-12-01T07:32:00Z"})
        self.generation = Path("generations") / self.manifest["generation"]
        for study, name in STUDY_FILES.items():
            directory = self.source / self.generation / study
            directory.mkdir(parents=True)
            (directory / name).write_bytes(artifacts[study])
            (directory / "evidence.json").write_bytes(b"[]\n")
        (self.source / "current.json").write_bytes(encoded(self.manifest))
        (self.source / self.generation / "manifest.json").write_bytes(encoded(self.manifest))
        (self.source / "generations" / "old").mkdir()
        (self.source / "generations" / "old" / "historical.json").write_text("not selected")
        self.commands = []
        self.mutate = lambda directory: None

    def command(self, arguments):
        self.commands.append(arguments)
        if arguments[1:3] == ["machine", "list"]:
            return json.dumps([self.machine])
        if arguments[1] == "create":
            return "temporary-container"
        return ""

    def archive_command(self, arguments, **kwargs):
        self.commands.append(arguments)
        self.assertEqual(arguments[1:], ["cp", "temporary-container:/app/analysis/published/.", "-"])
        self.assertTrue(kwargs["check"])
        self.assertEqual(kwargs["stderr"], subprocess.PIPE)
        self.assertNotIsInstance(kwargs["stdout"], io.BytesIO)

        def read_only(member):
            member.mode = 0o555 if member.isdir() else 0o444
            return member

        with tarfile.open(fileobj=kwargs["stdout"], mode="w") as archive:
            archive.add(self.source, arcname=".", filter=read_only)
        return subprocess.CompletedProcess(arguments, 0)

    def copy(self, container, destination, docker):
        copy_publication(container, destination, docker)
        self.mutate(destination)

    def run_restore(self):
        with patch("restore_findings.run_command", side_effect=self.command), \
                patch("restore_findings.subprocess.run", side_effect=self.archive_command), \
                patch("restore_findings.copy_publication", side_effect=self.copy):
            return restore(self.app, self.published, "custom-fly", "custom-docker")

    def test_restores_exact_current_generation_and_auxiliary_files_without_running_image(self):
        result = self.run_restore()
        self.assertEqual(result, {"generation": self.manifest["generation"], "image": self.image})
        self.assertEqual(read_manifest(self.published / "current.json"), self.manifest)
        self.assertEqual(list((self.published / "generations").iterdir()), [self.published / self.generation])
        for study, name in STUDY_FILES.items():
            source = self.source / self.generation / study
            target = self.published / self.generation / study
            self.assertEqual((source / name).read_bytes(), (target / name).read_bytes())
            self.assertEqual((target / "evidence.json").read_bytes(), b"[]\n")
        self.assertEqual(self.commands[:3], [
            ["custom-fly", "machine", "list", "--app", self.app, "--json"],
            ["custom-docker", "pull", self.image],
            ["custom-docker", "create", "--entrypoint", "/bin/true", self.image],
        ])
        self.assertEqual(self.commands[3][:3], ["custom-docker", "cp", "temporary-container:/app/analysis/published/."])
        self.assertEqual(self.commands[-1], ["custom-docker", "rm", "temporary-container"])
        self.assertFalse(list(self.root.glob(".restore-findings-*")))

    def test_refuses_existing_destination_before_any_external_command(self):
        self.published.mkdir()
        (self.published / "keep.txt").write_text("keep")
        with patch("restore_findings.run_command") as command:
            with self.assertRaisesRegex(ValueError, "already exists"):
                restore(self.app, self.published)
        command.assert_not_called()
        self.assertEqual((self.published / "keep.txt").read_text(), "keep")

    def test_read_only_image_tar_extracts_writable_files_and_nested_directories(self):
        self.run_restore()
        for path in (self.published, *self.published.rglob("*")):
            self.assertTrue(path.stat().st_mode & 0o200, str(path))
        self.assertFalse(list(self.root.glob(".restore-findings-*")))

    def test_corrupt_artifact_auxiliary_or_manifest_never_publishes(self):
        paths = [self.generation / "languages" / "languages.json",
                 self.generation / "languages" / "evidence.json",
                 self.generation / "manifest.json", Path("current.json")]
        for relative in paths:
            with self.subTest(path=relative):
                self.commands.clear()
                self.mutate = lambda directory, relative=relative: (directory / relative).write_bytes(b"{}")
                with self.assertRaises((ValueError, KeyError)):
                    self.run_restore()
                self.assertFalse(self.published.exists())
                self.assertFalse(list(self.root.glob(".restore-findings-*")))
                self.assertEqual(self.commands[-1], ["custom-docker", "rm", "temporary-container"])

    def test_missing_publication_explains_manual_bootstrap(self):
        self.mutate = lambda directory: (directory / "current.json").unlink()
        with self.assertRaisesRegex(ValueError, "refresh_findings=true"):
            self.run_restore()
        self.assertFalse(self.published.exists())

    def test_copy_failure_removes_container_and_does_not_publish(self):
        failure = subprocess.CalledProcessError(1, ["docker", "cp"], stderr=b"copy failed")
        with patch("restore_findings.run_command", side_effect=self.command), \
                patch("restore_findings.subprocess.run", side_effect=failure):
            with self.assertRaises(subprocess.CalledProcessError):
                restore(self.app, self.published)
        self.assertEqual(self.commands[-1], ["docker", "rm", "temporary-container"])
        self.assertFalse(self.published.exists())
        self.assertFalse(list(self.root.glob(".restore-findings-*")))

    def test_pull_failure_does_not_create_a_container(self):
        def fail_pull(arguments):
            if arguments[1] == "pull":
                raise subprocess.CalledProcessError(1, arguments)
            return self.command(arguments)
        with patch("restore_findings.run_command", side_effect=fail_pull):
            with self.assertRaises(subprocess.CalledProcessError):
                restore(self.app, self.published)
        self.assertEqual(len(self.commands), 1)
        self.assertFalse(self.published.exists())

    def test_image_selection_uses_only_service_machines_and_accepts_identical_replicas(self):
        ignored = [{"state": "destroyed", "config": {"services": [{}]}},
                   {"state": "started", "config": {"services": []}}]
        self.assertEqual(deployed_image([*ignored, self.machine, self.machine], self.app), self.image)
        stopped = {**self.machine, "state": "stopped"}
        self.assertEqual(deployed_image([stopped], self.app), self.image)

    def test_missing_mixed_and_untrusted_image_references_fail(self):
        with self.assertRaisesRegex(ValueError, "refresh_findings=true"):
            deployed_image([], self.app)
        second = {**self.machine, "image_ref": {**self.machine["image_ref"], "digest": "sha256:" + "c" * 64}}
        with self.assertRaisesRegex(ValueError, "different images"):
            deployed_image([self.machine, second], self.app)
        for key, value in (("registry", "example.com"), ("repository", "other-app"), ("digest", "latest")):
            with self.subTest(key=key):
                machine = {**self.machine, "image_ref": {**self.machine["image_ref"], key: value}}
                with self.assertRaisesRegex(ValueError, "immutable image"):
                    deployed_image([machine], self.app)

    def test_command_execution_uses_argument_list_and_checks_exit_status(self):
        with patch("restore_findings.subprocess.run", return_value=subprocess.CompletedProcess([], 0, " output\n")) as run:
            self.assertEqual(run_command(["tool", "argument with spaces"]), "output")
        run.assert_called_once_with(["tool", "argument with spaces"], check=True, capture_output=True, text=True)

    def test_cli_reports_success_and_failure_without_traceback(self):
        arguments = ["--app", self.app, "--published-dir", str(self.published), "--fly", "custom-fly", "--docker", "custom-docker"]
        output = io.StringIO()
        with patch("restore_findings.run_command", side_effect=self.command), \
                patch("restore_findings.subprocess.run", side_effect=self.archive_command), redirect_stdout(output):
            self.assertEqual(main(arguments), 0)
        self.assertIn(self.manifest["generation"], output.getvalue())
        error = io.StringIO()
        with redirect_stderr(error):
            self.assertEqual(main(arguments), 1)
        self.assertIn("already exists", error.getvalue())

    def test_cli_includes_subprocess_diagnostics(self):
        for detail in ("registry unavailable", b"container copy failed"):
            error = io.StringIO()
            failure = subprocess.CalledProcessError(1, ["docker", "pull"], stderr=detail)
            with self.subTest(detail=detail), patch("restore_findings.restore", side_effect=failure), redirect_stderr(error):
                self.assertEqual(main(["--app", self.app]), 1)
            self.assertIn(detail.decode() if isinstance(detail, bytes) else detail, error.getvalue())
            self.assertIn("Findings restore failed", error.getvalue())


if __name__ == "__main__":
    unittest.main()
