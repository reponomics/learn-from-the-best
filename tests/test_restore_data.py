import io
import json
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import test_restore_findings
from capture_archive import capture_identity, package_capture
from restore_data import copy_file, main, restore
from test_capture_archive import make_capture

ROOT = Path(__file__).resolve().parents[1]


class ArchiveProcess:
    def __init__(self, stream, status=0):
        self.stdout = stream
        self.status = status
        self.killed = False

    def wait(self):
        return self.status

    def poll(self):
        return self.status

    def kill(self):
        self.killed = True
        self.status = -9


class RestoreDataTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.snapshot, self.database = make_capture(self.root / "source")
        self.image = self.root / "image"
        self.capture = self.image / "data/capture"
        package_capture(self.snapshot, self.database, self.capture)
        for source in (self.database, self.database.with_suffix(".refresh.json")):
            shutil.copyfile(source, self.image / "data" / source.name)
        shutil.copytree(ROOT / "findings/catalog", self.image / "catalog")
        self.destination = self.root / "restored"
        self.app = "private-app"
        self.digest = "sha256:" + "a" * 64
        self.image_ref = f"registry.fly.io/{self.app}@{self.digest}"
        self.machine = {"state": "started", "config": {"services": [{}]},
                        "image_ref": {"registry": "registry.fly.io", "repository": self.app, "digest": self.digest}}
        self.commands = []
        self.archive_modifier = lambda member: member

    def command(self, arguments):
        self.commands.append(arguments)
        if arguments[1:3] == ["machine", "list"]:
            return json.dumps([self.machine])
        if arguments[1] == "create":
            return "temporary-container"
        return ""

    def archive_command(self, arguments, **kwargs):
        self.commands.append(arguments)
        self.assertEqual(arguments[:2], ["custom-docker", "cp"])
        source = self.image / arguments[2].split(":/app/", 1)[1]
        if not source.exists():
            raise subprocess.CalledProcessError(1, arguments, stderr=b"missing file")
        self.assertEqual(kwargs["stdout"], subprocess.PIPE)
        self.assertNotEqual(kwargs["stderr"], subprocess.PIPE)
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream, mode="w") as archive:
            archive.add(source, arcname=source.name, filter=self.archive_modifier)
        stream.seek(0)
        return ArchiveProcess(stream)

    def run_restore(self, **kwargs):
        with patch("restore_data.run_command", side_effect=self.command), \
                patch("restore_data.subprocess.Popen", side_effect=self.archive_command):
            return restore(self.app, self.destination, fly="custom-fly", docker="custom-docker", **kwargs)

    def test_capture_only_restores_exact_bytes_and_dates_without_running_image(self):
        report = self.root / "report.json"
        result = self.run_restore(report=report)
        self.assertEqual(result, {"image_digest": self.digest, "dataset": capture_identity(self.snapshot)})
        self.assertEqual(json.loads(report.read_bytes()), result)
        self.assertNotIn(self.app, report.read_text())
        self.assertNotIn("Original response", report.read_text())
        self.assertEqual({p.name for p in self.destination.iterdir()}, {"projects.json", "acquisition.json"})
        for name in ("projects.json", "acquisition.json"):
            self.assertEqual((self.destination / name).read_bytes(), self.snapshot.with_name(name).read_bytes())
        self.assertEqual(self.commands[:3], [
            ["custom-fly", "machine", "list", "--app", self.app, "--json"],
            ["custom-docker", "pull", self.image_ref],
            ["custom-docker", "create", "--entrypoint", "/bin/true", self.image_ref],
        ])
        self.assertEqual(self.commands[-1], ["custom-docker", "rm", "temporary-container"])
        self.assertFalse(any("run" in command for command in self.commands))

    def test_database_manifest_and_catalog_come_from_same_container(self):
        database = self.root / "workspace/search.sqlite"
        catalog = self.root / "workspace/catalog"
        self.run_restore(database=database, catalog_dir=catalog)
        self.assertEqual(database.read_bytes(), self.database.read_bytes())
        self.assertEqual(database.with_suffix(".refresh.json").read_bytes(), self.database.with_suffix(".refresh.json").read_bytes())
        self.assertEqual({p.name for p in catalog.iterdir()}, {"criteria.json", "source.json", "LICENSE.txt"})
        self.assertEqual(sum(command[1] == "pull" for command in self.commands), 1)
        self.assertTrue(all(command[2].startswith("temporary-container:") for command in self.commands if command[1] == "cp"))

    def test_optional_findings_are_validated_and_selected_from_same_container(self):
        fixture = test_restore_findings.RestoreFindingsTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        published = self.root / "publication"

        def copy_publication(container, destination, docker):
            self.assertEqual(container, "temporary-container")
            self.assertEqual(docker, "custom-docker")
            shutil.copytree(fixture.source, destination, dirs_exist_ok=True)

        with patch("restore_data.copy_publication", side_effect=copy_publication):
            self.run_restore(published_dir=published)
        self.assertEqual(json.loads((published / "current.json").read_bytes()), fixture.manifest)
        self.assertFalse((published / "generations/old").exists())

    def test_corrupt_capture_never_publishes_and_cleans_up_container(self):
        metadata = self.capture / "acquisition.json"
        original = metadata.read_bytes()
        data = json.loads(original)
        for overrides in ({"sha256": "0" * 64}, {"projects": 2}, {"bytes": 1}, {"bytes": -1}, {"completed_at": "invalid"}):
            with self.subTest(overrides=overrides):
                metadata.write_text(json.dumps(data | overrides))
                with self.assertRaises(ValueError):
                    self.run_restore()
                self.assertFalse(self.destination.exists())
                self.assertEqual(self.commands[-1], ["custom-docker", "rm", "temporary-container"])
        metadata.write_bytes(original)
        (self.capture / "projects.json.gz").write_bytes(b"not gzip")
        with self.assertRaises(OSError):
            self.run_restore()
        self.assertFalse(self.destination.exists())

    def test_missing_capture_explains_bootstrap(self):
        (self.capture / "projects.json.gz").unlink()
        with self.assertRaisesRegex(ValueError, "normal refresh workflow"):
            self.run_restore()
        self.assertFalse(self.destination.exists())
        self.assertEqual(self.commands[-1], ["custom-docker", "rm", "temporary-container"])

    def test_wrong_database_or_bad_catalog_does_not_publish_anything(self):
        manifest = self.image / "data/search.refresh.json"
        original = manifest.read_bytes()
        data = json.loads(original)
        manifest.write_text(json.dumps(data | {"database_sha256": "0" * 64}))
        database, catalog = self.root / "search.sqlite", self.root / "catalog"
        with self.assertRaisesRegex(ValueError, "manifest"):
            self.run_restore(database=database, catalog_dir=catalog)
        manifest.write_bytes(original)
        (self.image / "catalog/LICENSE.txt").write_text("tampered")
        with self.assertRaisesRegex(ValueError, "checksum"):
            self.run_restore(database=database, catalog_dir=catalog)
        for path in (database, database.with_suffix(".refresh.json"), catalog, self.destination):
            self.assertFalse(path.exists())

    def test_existing_symlink_and_overlapping_destinations_fail_before_external_commands(self):
        self.destination.mkdir()
        (self.destination / "keep").write_text("important")
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.run_restore()
        self.assertEqual((self.destination / "keep").read_text(), "important")
        shutil.rmtree(self.destination)
        self.destination.symlink_to(self.root / "missing")
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.run_restore()
        self.destination.unlink()
        with self.assertRaisesRegex(ValueError, "overlap"):
            self.run_restore(database=self.destination / "search.sqlite")
        self.assertEqual(self.commands, [])

    def test_file_tar_rejects_links_and_traversal(self):
        def malicious(name, kind):
            def modify(member):
                member.name = name
                member.type = kind
                member.linkname = "../../outside"
                return member
            return modify

        for name, kind in (("../../outside", tarfile.REGTYPE), ("projects.json.gz", tarfile.SYMTYPE),
                           ("projects.json.gz", tarfile.LNKTYPE)):
            with self.subTest(name=name, kind=kind):
                self.archive_modifier = malicious(name, kind)
                with self.assertRaisesRegex(ValueError, "Unexpected file"):
                    self.run_restore()
                self.assertFalse(self.destination.exists())
                self.assertFalse((self.root / "outside").exists())

    def test_partial_publication_is_rolled_back(self):
        real_move = shutil.move
        report = self.root / "report.json"

        def fail_report(source, destination):
            if Path(destination) == report:
                raise OSError("publication failed")
            return real_move(source, destination)

        with patch("restore_data.shutil.move", side_effect=fail_report), self.assertRaises(OSError):
            self.run_restore(report=report)
        self.assertFalse(self.destination.exists())
        self.assertFalse(report.exists())

    def test_restore_imports_without_any_generated_catalog_or_database(self):
        scripts = self.root / "fresh/scripts"
        scripts.mkdir(parents=True)
        for name in ("restore_data.py", "capture_archive.py", "restore_findings.py", "refresh_findings.py",
                     "findings_store.py", "refresh_catalog.py", "provenance.py", "snapshot_reader.py"):
            shutil.copyfile(ROOT / "scripts" / name, scripts / name)
        result = subprocess.run([sys.executable, str(scripts / "restore_data.py"), "--help"],
                                check=True, capture_output=True, text=True, cwd=scripts.parent)
        self.assertIn("--snapshot-dir", result.stdout)
        self.assertFalse((scripts.parent / "catalog").exists())

    def test_streaming_copy_handles_real_pipe_backpressure_and_large_stderr(self):
        source = self.root / "large.sqlite"
        payload = b"database content" * (1024 * 512)
        source.write_bytes(payload)
        docker = self.root / "docker-stream"
        docker.write_text(f"#!{sys.executable}\n"
                          "import sys, tarfile\n"
                          "sys.stderr.write('diagnostic' * 20000)\n"
                          "with tarfile.open(fileobj=sys.stdout.buffer, mode='w|') as archive:\n"
                          f"    archive.add({str(source)!r}, arcname='large.sqlite')\n")
        docker.chmod(0o700)
        target = self.root / "copied.sqlite"
        copy_file("container", "/app/data/large.sqlite", target, str(docker))
        self.assertEqual(target.read_bytes(), payload)

    def test_stream_rejects_second_member_and_cleans_partial_destination(self):
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream, mode="w") as archive:
            for name in ("file", "another"):
                member = tarfile.TarInfo(name)
                member.size = 7
                archive.addfile(member, io.BytesIO(b"content"))
        stream.seek(0)
        process = ArchiveProcess(stream)
        target = self.root / "copied"
        with patch("restore_data.subprocess.Popen", return_value=process), self.assertRaisesRegex(ValueError, "extra file"):
            copy_file("container", "/app/file", target, "docker")
        self.assertFalse(target.exists())
        self.assertTrue(stream.closed)

    def test_nonzero_docker_exit_removes_completed_file(self):
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream, mode="w") as archive:
            archive.add(self.snapshot, arcname="projects.json")
        stream.seek(0)
        target = self.root / "copied"
        with patch("restore_data.subprocess.Popen", return_value=ArchiveProcess(stream, 3)), self.assertRaises(subprocess.CalledProcessError):
            copy_file("container", "/app/projects.json", target, "docker")
        self.assertFalse(target.exists())

    def test_malformed_live_stream_kills_and_reaps_child(self):
        process = ArchiveProcess(io.BytesIO(b"broken archive"), None)
        target = self.root / "copied"
        with patch("restore_data.subprocess.Popen", return_value=process), self.assertRaises(tarfile.ReadError):
            copy_file("container", "/app/file", target, "docker")
        self.assertTrue(process.killed)
        self.assertFalse(target.exists())

    def test_cli_success_and_errors_do_not_print_credentials_or_app_identifier(self):
        arguments = ["--app", self.app, "--snapshot-dir", str(self.destination)]
        with patch("restore_data.restore", return_value={"image_digest": self.digest, "dataset": {"projects": 1}}), redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(arguments), 0)
        self.assertIn(self.digest, output.getvalue())
        self.assertNotIn(self.app, output.getvalue())
        for error in (ValueError("mismatch"), subprocess.CalledProcessError(1, ["fly", "--app", self.app], stderr="secret")):
            with patch("restore_data.restore", side_effect=error), redirect_stderr(io.StringIO()) as output:
                self.assertEqual(main(arguments), 1)
            self.assertIn("Data restore failed", output.getvalue())
            self.assertNotIn(self.app, output.getvalue())
            self.assertNotIn("secret", output.getvalue())


if __name__ == "__main__":
    unittest.main()
