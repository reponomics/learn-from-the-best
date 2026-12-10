"""Resolve atomically published findings generations and cache validated artifacts."""

import gzip
import hashlib
import io
import json
import re
import threading
import zlib
from collections import OrderedDict
from pathlib import Path

from provenance import analysis_fields, parse_timestamp, validate_interval

LEGACY_STUDY_FILES = {"requirements": "hurdles.json", "languages": "languages.json", "mappings": "mappings.json.gz"}
PRE_BASELINE_STUDY_FILES = {**LEGACY_STUDY_FILES, "coupling": "coupling.json.gz", "mentions": "mentions.json.gz", "missing-urls": "missing-urls.json"}
STUDY_FILES = {**PRE_BASELINE_STUDY_FILES, "baseline-requirements": "baseline-hurdles.json"}
HEX_DIGEST = re.compile(r"[0-9a-f]{64}")
PARSE_LOCK = threading.Lock()
CACHED_STORES: OrderedDict["FindingsStore", None] = OrderedDict()
NON_ASCII = re.compile(r"[^\x00-\x7f]")


class FindingsUnavailable(Exception):
    """An analysis artifact cannot currently be read or verified."""


class FindingsReplaced(FindingsUnavailable):
    """The browser requested results superseded by a later publication."""


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()


def digest_bytes(value):
    return hashlib.sha256(value).hexdigest()


def ascii_json_chunk(chunk, previous_slashes):
    def replace(match):
        position, slashes = match.start() - 1, 0
        while position >= 0 and chunk[position] == "\\":
            slashes += 1
            position -= 1
        if position < 0:
            slashes += previous_slashes
        if slashes % 2:
            raise ValueError("Invalid JSON escape before a non-ASCII character")
        return json.dumps(match.group(), ensure_ascii=True)[1:-1]
    return NON_ASCII.sub(replace, chunk)


def ascii_json_chunks(stream):
    previous_slashes = 0
    while chunk := stream.read(65536):
        yield ascii_json_chunk(chunk, previous_slashes)
        trailing = len(chunk) - len(chunk.rstrip("\\"))
        previous_slashes = (trailing + (previous_slashes if trailing == len(chunk) else 0)) % 2


def decode_artifact(content, path):
    try:
        source = gzip.GzipFile(fileobj=io.BytesIO(content)) if Path(path).suffix == ".gz" else io.BytesIO(content)
        # A single astral character otherwise makes Python's entire JSON input four bytes per
        # character. Escape Unicode in bounded chunks before allocating the parsed object graph.
        with io.TextIOWrapper(source, encoding="utf-8-sig", newline="") as stream:
            value = "".join(ascii_json_chunks(stream))
        return json.loads(value)
    except (OSError, EOFError, zlib.error) as error:
        raise ValueError("Invalid compressed findings artifact") from error


def validate_generation(value):
    if not isinstance(value, str) or HEX_DIGEST.fullmatch(value) is None:
        raise ValueError("Choose a valid findings generation, or refresh the study.")
    return value


def snapshot_identity(value):
    identity = {key: value[key] for key in ("sha256", "acquired_at", "projects")}
    validate_generation(identity["sha256"])
    if not isinstance(identity["acquired_at"], str) or type(identity["projects"]) is not int or identity["projects"] < 1:
        raise ValueError("Invalid findings snapshot identity")
    parse_timestamp(identity["acquired_at"], "Acquisition completion")
    if "acquisition_completed_at" in value:
        if value["acquisition_completed_at"] != identity["acquired_at"]:
            raise ValueError("Acquisition completion differs from acquired_at")
        identity["acquisition_completed_at"] = value["acquisition_completed_at"]
    if "acquisition_started_at" in value:
        validate_interval(value["acquisition_started_at"], identity["acquired_at"], "Acquisition")
        identity["acquisition_started_at"] = value["acquisition_started_at"]
    return identity


def generation_identity(snapshot, hashes, analysis=None):
    identity = {"snapshot": snapshot, "studies": hashes}
    if analysis is not None:
        analysis_fields(analysis)
        identity["analysis"] = analysis
    return digest_bytes(encoded(identity))


def make_manifest(snapshot, hashes, analysis=None):
    generation = generation_identity(snapshot, hashes, analysis)
    studies = {study: {"path": f"generations/{generation}/{study}/{name}", "sha256": hashes[study]}
               for study, name in STUDY_FILES.items()}
    manifest = {"format_version": 3 if analysis else 2, "generation": generation, "snapshot": snapshot, "studies": studies}
    if analysis is not None:
        manifest["analysis"] = analysis
    return manifest


def manifest_analysis(manifest):
    if manifest["format_version"] == 3:
        analysis = manifest["analysis"]
        analysis_fields(analysis)
        if parse_timestamp(analysis["started_at"], "Analysis start") < parse_timestamp(manifest["snapshot"]["acquired_at"], "Acquisition completion"):
            raise ValueError("Analysis starts before acquisition completion")
        return analysis
    if "analysis" in manifest:
        raise ValueError("Legacy findings publication cannot claim an analysis time")
    return None


def validate_manifest(manifest):
    registries = {1: LEGACY_STUDY_FILES, 2: STUDY_FILES, 3: STUDY_FILES}
    registry = registries.get(manifest["format_version"])
    if manifest["format_version"] in (2, 3) and set(manifest["studies"]) == set(PRE_BASELINE_STUDY_FILES):
        registry = PRE_BASELINE_STUDY_FILES
    if registry is None or set(manifest["studies"]) != set(registry):
        raise ValueError("Unsupported findings publication")
    generation = validate_generation(manifest["generation"])
    snapshot = snapshot_identity(manifest["snapshot"])
    hashes = {}
    for study, name in registry.items():
        entry = manifest["studies"][study]
        if entry["path"] != f"generations/{generation}/{study}/{name}":
            raise ValueError("Invalid findings artifact path")
        hashes[study] = validate_generation(entry["sha256"])
    if generation_identity(snapshot, hashes, manifest_analysis(manifest)) != generation:
        raise ValueError("Findings generation identity mismatch")


def read_manifest(path):
    manifest = json.loads(path.read_bytes())
    validate_manifest(manifest)
    return manifest


def verify_auxiliary(directory, artifact):
    files = artifact.get("auxiliary_files", {})
    if not isinstance(files, dict):
        raise ValueError("Invalid auxiliary findings files")
    for name, expected in files.items():
        if not isinstance(name, str) or name in {"", ".", ".."} or Path(name).name != name:
            raise ValueError("Invalid auxiliary findings filename")
        validate_generation(expected)
        path = directory / name
        if path.resolve().parent != directory.resolve():
            raise ValueError("Auxiliary findings file escapes the study directory")
        with path.open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        if actual != expected:
            raise ValueError("Auxiliary findings artifact checksum mismatch")


def source_location(path, generation=None):
    study = next((study for study, name in STUDY_FILES.items() if path.name == name), None)
    manifest_path = path.parent / "current.json"
    if generation is not None:
        manifest_path = path.parent / "generations" / generation / "manifest.json"
    if study is None or not manifest_path.exists():
        if generation is not None and (path.parent / "current.json").exists():
            raise FindingsReplaced("These results have been replaced. Reload the page to view the current analysis.")
        return path, generation, None, None
    manifest = read_manifest(manifest_path)
    if generation is not None and manifest["generation"] != generation:
        raise ValueError("Requested generation does not match publication")
    entry = manifest["studies"][study]
    snapshot = {**manifest["snapshot"], **analysis_fields(manifest.get("analysis"))}
    return path.parent / entry["path"], entry["sha256"], manifest["generation"], snapshot


class FindingsStore:
    """Reload on atomic replacement; stale evidence pins cannot mix generations."""

    def __init__(self, path, validator, unavailable_message):
        self.path = Path(path)
        self.validator = validator
        self.unavailable_message = unavailable_message
        self._cache = {}
        self._lock = threading.Lock()

    def load(self, generation=None):
        if generation is not None:
            validate_generation(generation)
        with self._lock:
            try:
                return self._load(generation)
            except (OSError, EOFError, ValueError, KeyError, TypeError) as error:
                raise FindingsUnavailable(self.unavailable_message) from error

    def _load(self, requested):
        path, expected, generation, snapshot = source_location(self.path, requested)
        stat = path.stat()
        key = (str(path), stat.st_ino, stat.st_mtime_ns, stat.st_size, expected, generation)
        # All cache access, including eviction of another store, uses this shared lock.
        # Do not acquire another store's lock here: it may already be waiting for PARSE_LOCK.
        with PARSE_LOCK:
            if key not in self._cache:
                self._cache.clear()
                CACHED_STORES.pop(self, None)
                while len(CACHED_STORES) >= 2:
                    previous, _ = CACHED_STORES.popitem(last=False)
                    previous._cache.clear()
                self._cache[key] = self._read(path, expected, generation, snapshot)
            CACHED_STORES[self] = None
            CACHED_STORES.move_to_end(self)
            return self._cache[key]

    def _read(self, path, expected, generation, snapshot):
        content = path.read_bytes()
        actual = digest_bytes(content)
        if expected is not None and actual != expected:
            raise ValueError("Findings artifact checksum mismatch")
        data = decode_artifact(content, path)
        self.validator(data)
        if snapshot is not None and snapshot_identity(data["snapshot"]) != snapshot_identity(snapshot):
            raise ValueError("Findings artifact belongs to a different snapshot")
        return {**data, "snapshot": {**data["snapshot"], **(snapshot or {}), "generation": generation or actual}}
