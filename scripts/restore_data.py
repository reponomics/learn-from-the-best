"""Retrieve captured data from one authenticated Fly image without downloading upstream data."""

import argparse
import gzip
import json
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

from capture_archive import capture_identity, validate_database_capture
from refresh_catalog import OUTPUT_FILES, check_catalog
from restore_findings import copy_publication, deployed_image, run_command, stage_current_publication

BOOTSTRAP = "Run the normal refresh workflow once to deploy an image containing its raw capture."


def copy_tar_stream(stream, source, destination):
    """Stream one regular named member, rejecting links and extra archive members."""
    with tarfile.open(fileobj=stream, mode="r|", ignore_zeros=True) as contents:
        member = contents.next()
        if member is None or not member.isfile() or member.name != Path(source).name:
            raise ValueError("Unexpected file in image extraction")
        extracted = contents.extractfile(member)
        if extracted is None:
            raise ValueError("Image file could not be extracted")
        with extracted, destination.open("xb") as output:
            shutil.copyfileobj(extracted, output, length=1024 * 1024)
        if contents.next() is not None:
            raise ValueError("Unexpected extra file in image extraction")


def copy_file(container, source, destination, docker):
    """Pipe docker cp into its destination without spooling a second database copy."""
    if destination.exists() or destination.is_symlink():
        raise ValueError("Image extraction destination already exists")
    command = [docker, "cp", f"{container}:{source}", "-"]
    # stderr must drain independently of the tar stream, including on failures.
    with tempfile.TemporaryFile() as errors:
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=errors)
        try:
            if process.stdout is None:
                raise ValueError("Image extraction has no output stream")
            copy_tar_stream(process.stdout, source, destination)
            status = process.wait()
            if status:
                raise subprocess.CalledProcessError(status, command)
        except BaseException:
            destination.unlink(missing_ok=True)
            raise
        finally:
            if process.stdout is not None:
                process.stdout.close()
            if process.poll() is None:
                process.kill()
            process.wait()


def decompress_capture(compressed, snapshot):
    metadata = json.loads(snapshot.with_name("acquisition.json").read_bytes())
    size_limit = metadata.get("bytes")
    if size_limit is not None and (type(size_limit) is not int or size_limit < 1):
        raise ValueError("Recorded capture size must be a positive integer")
    total = 0
    with gzip.open(compressed, "rb") as source, snapshot.open("xb") as destination:
        while chunk := source.read(1024 * 1024):
            total += len(chunk)
            if size_limit is not None and total > size_limit:
                raise ValueError("Decompressed capture exceeds its recorded size")
            destination.write(chunk)
    return capture_identity(snapshot)


def extract_capture(container, staged, docker):
    staged.mkdir()
    try:
        for name in ("projects.json.gz", "acquisition.json"):
            copy_file(container, f"/app/data/capture/{name}", staged / name, docker)
    except (subprocess.CalledProcessError, tarfile.ReadError) as error:
        raise ValueError(f"Cannot retrieve the image's raw capture. {BOOTSTRAP}") from error
    identity = decompress_capture(staged / "projects.json.gz", staged / "projects.json")
    (staged / "projects.json.gz").unlink()
    return identity


def extract_database(container, staged, identity, docker):
    staged.mkdir()
    database = staged / "search.sqlite"
    for name in ("search.sqlite", "search.refresh.json"):
        copy_file(container, f"/app/data/{name}", staged / name, docker)
    validate_database_capture(database, identity)
    return database


def extract_catalog(container, staged, docker):
    staged.mkdir()
    for name in OUTPUT_FILES:
        copy_file(container, f"/app/catalog/{name}", staged / name, docker)
    check_catalog(staged)


def require_fresh_destinations(destinations):
    values = list(destinations.values())
    for path in values:
        if path.exists() or path.is_symlink():
            raise ValueError(f"Destination already exists: {path}; choose a fresh destination")
    resolved = [path.resolve() for path in values]
    for index, path in enumerate(resolved):
        if any(path == other or path in other.parents or other in path.parents for other in resolved[index + 1:]):
            raise ValueError("Restore destinations must not overlap")


def publish_files(pairs):
    published = []
    try:
        for source, destination in pairs:
            if destination.exists() or destination.is_symlink():
                raise ValueError(f"Restore destination was created during extraction: {destination}")
            destination.parent.mkdir(parents=True, exist_ok=True)
            published.append(destination)
            shutil.move(str(source), str(destination))
    except (OSError, ValueError):
        for destination in reversed(published):
            if destination.is_dir():
                shutil.rmtree(destination)
            else:
                destination.unlink(missing_ok=True)
        raise


def optional_artifacts(container, staged, destinations, identity, docker):
    pairs = []
    if "database" in destinations:
        database = extract_database(container, staged / "database", identity, docker)
        pairs.extend([(database, destinations["database"]),
                      (database.with_suffix(".refresh.json"), destinations["manifest"])])
    if "catalog" in destinations:
        extract_catalog(container, staged / "catalog", docker)
        pairs.append((staged / "catalog", destinations["catalog"]))
    if "published" in destinations:
        extracted = staged / "findings-extracted"
        extracted.mkdir()
        copy_publication(container, extracted, docker)
        stage_current_publication(extracted, staged / "published")
        pairs.append((staged / "published", destinations["published"]))
    return pairs


def restore(app, snapshot_dir, database=None, catalog_dir=None, published_dir=None, report=None,
            fly="flyctl", docker="docker"):
    destinations = {"snapshot": Path(snapshot_dir).absolute()}
    for name, value in (("database", database), ("catalog", catalog_dir), ("published", published_dir), ("report", report)):
        if value is not None:
            destinations[name] = Path(value).absolute()
    if database is not None:
        destinations["manifest"] = destinations["database"].with_suffix(".refresh.json")
    require_fresh_destinations(destinations)
    machines = json.loads(run_command([fly, "machine", "list", "--app", app, "--json"]))
    image = deployed_image(machines, app)
    run_command([docker, "pull", image])
    container = run_command([docker, "create", "--entrypoint", "/bin/true", image])
    try:
        with tempfile.TemporaryDirectory(prefix=".restore-data-") as temporary:
            staged = Path(temporary)
            identity = extract_capture(container, staged / "snapshot", docker)
            pairs = [(staged / "snapshot", destinations["snapshot"])]
            pairs.extend(optional_artifacts(container, staged, destinations, identity, docker))
            result = {"image_digest": image.rsplit("@", 1)[1], "dataset": identity}
            if report is not None:
                (staged / "report.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
                pairs.append((staged / "report.json", destinations["report"]))
            publish_files(pairs)
    finally:
        run_command([docker, "rm", container])
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", required=True)
    parser.add_argument("--snapshot-dir", type=Path, required=True)
    parser.add_argument("--database", type=Path)
    parser.add_argument("--catalog-dir", type=Path)
    parser.add_argument("--published-dir", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--fly", default="flyctl")
    parser.add_argument("--docker", default="docker")
    args = parser.parse_args(argv)
    try:
        result = restore(args.app, args.snapshot_dir, args.database, args.catalog_dir,
                         args.published_dir, args.report, args.fly, args.docker)
    except subprocess.CalledProcessError:
        print("Data restore failed: authenticated image operation failed; check Fly/Docker access.", file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError, TypeError, EOFError, sqlite3.Error, tarfile.TarError) as error:
        print(f"Data restore failed: {error}", file=sys.stderr)
        return 1
    print(f"Restored {result['dataset']['projects']:,} projects from {result['image_digest']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
