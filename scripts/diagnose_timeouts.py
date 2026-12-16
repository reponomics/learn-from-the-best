"""Run badge-checkbox HTTP diagnostics in resource-limited deployment runtimes."""

import argparse
import hashlib
import json
import math
import sqlite3
import subprocess
import tarfile
import tempfile
import time
import uuid
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, urlencode, urlsplit
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
ERROR_MARKER = "DIAGNOSTIC_SQLITE "
# Observe exceptions before the production handler converts them to HTTP 503.
# Query deadlines, SQL, caches, and the Waitress configuration remain unchanged.
ENTRYPOINT = '''import json, sqlite3, sys
sys.path.insert(0, '/app/scripts')
import service
original = service.SearchApplication.dispatch
def observed(self, environ):
    try:
        return original(self, environ)
    except sqlite3.Error as error:
        print('DIAGNOSTIC_SQLITE ' + json.dumps({'code': getattr(error, 'sqlite_errorcode', None), 'name': getattr(error, 'sqlite_errorname', None)}), flush=True)
        raise
service.SearchApplication.dispatch = observed
service.main()
'''
METRICS = '''import json, pathlib, platform, sqlite3
root = pathlib.Path('/sys/fs/cgroup')
result = {'python': platform.python_version(), 'sqlite': sqlite3.sqlite_version, 'machine': platform.machine()}
for name in ('cpu.stat', 'memory.current', 'memory.peak', 'memory.events'):
    path = root / name
    result[name] = path.read_text() if path.exists() else None
print(json.dumps(result))
'''


def scenarios():
    result = {}
    for series, levels in (("baseline", ("baseline-1", "baseline-2", "baseline-3")),
                           ("metal", ("passing", "silver", "gold"))):
        for unchecked in reversed(levels):
            params = {"q": "", "metal_level": "all", "baseline_level": "all", "include_empty": "1"}
            params[series + "_level"] = ",".join(level for level in levels if level != unchecked)
            result["unchecked_" + unchecked.replace("-", "_")] = urlencode(params)
    return result


def query_string(value):
    """Accept pasted browser URLs without making requests to their host."""
    parsed = urlsplit(value)
    if parsed.fragment:
        value = parsed.fragment.partition("?")[2]
    elif parsed.scheme or value.startswith("?"):
        value = parsed.query
    if not value:
        raise argparse.ArgumentTypeError("Provide a query string or a response URL containing one.")
    return urlencode([(key, val) for key, val in parse_qsl(value, keep_blank_values=True) if key != "search"])


def cpu_values(value):
    try:
        values = [float(part) for part in value.split(",")]
    except ValueError as error:
        raise argparse.ArgumentTypeError("Use comma-separated positive CPU quotas.") from error
    if not values or any(not math.isfinite(cpu) or cpu < .01 for cpu in values):
        raise argparse.ArgumentTypeError("CPU quotas must be finite and at least 0.01.")
    return values


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", default="best-practices-data:diagnostics")
    parser.add_argument("--workspace", type=Path, default=ROOT)
    parser.add_argument("--database", type=Path, help="SQLite artifact; default: workspace/data/search.sqlite")
    parser.add_argument("--ref", help="Git revision supplying scripts; default: working tree")
    parser.add_argument("--cpus", type=cpu_values, default=cpu_values("1"))
    parser.add_argument("--memory", default="512m")
    parser.add_argument("--platform", default="linux/amd64")
    parser.add_argument("--rounds", type=int, default=2)
    parser.add_argument("--output", type=Path, default=Path("output/diagnostics/timeouts.json"))
    parser.add_argument("--scenario", action="append", choices=list(scenarios()))
    parser.add_argument("--query", type=query_string)
    parser.add_argument("--docker", default="docker")
    parser.add_argument("--storage", choices=("volume", "bind"), default="volume")
    parser.add_argument("--expect-timeout", action="store_true")
    args = parser.parse_args(argv)
    if args.rounds < 1 or args.rounds > 20:
        parser.error("Use 1–20 rounds.")
    if args.query and args.scenario:
        parser.error("Choose --query or --scenario, not both.")
    args.workspace = args.workspace.resolve()
    args.database = (args.database or args.workspace / "data/search.sqlite").resolve()
    return args


def command(argv, **kwargs):
    return subprocess.run(argv, text=True, capture_output=True, check=True, **kwargs).stdout.strip()


def docker(args, *arguments):
    return command([args.docker, *arguments])


@contextmanager
def source_scripts(args):
    if not args.ref:
        yield args.workspace / "scripts"
        return
    with tempfile.TemporaryDirectory(prefix="query-diagnostic-") as directory:
        root = Path(directory)
        archive = root / "scripts.tar"
        command(["git", "-C", str(args.workspace), "archive", "--format=tar", "-o", str(archive), args.ref, "scripts"])
        with tarfile.open(archive) as bundle:
            bundle.extractall(root, filter="data")
        yield root / "scripts"


@contextmanager
def database_mount(args):
    if args.storage == "bind":
        yield f"type=bind,src={args.database},dst=/app/data/search.sqlite,readonly"
        return
    volume = "query-diagnostic-" + uuid.uuid4().hex[:12]
    docker(args, "volume", "create", volume)
    try:
        copy = "import pathlib,shutil,sys; p=pathlib.Path('/source')/sys.argv[1]; shutil.copyfile(p,'/target/search.sqlite'); m=p.with_suffix('.refresh.json'); shutil.copyfile(m,'/target/search.refresh.json') if m.exists() else None"
        docker(args, "run", "--rm", "--platform", args.platform, "--user", "0", "--entrypoint", "python",
               "--mount", f"type=bind,src={args.database.parent},dst=/source,readonly",
               "--mount", f"type=volume,src={volume},dst=/target", args.image, "-c", copy, args.database.name)
        yield f"type=volume,src={volume},dst=/app/data,readonly"
    finally:
        docker(args, "volume", "rm", volume)


def get_json(url, timeout=30):
    try:
        response = urlopen(url, timeout=timeout)
    except HTTPError as error:
        response = error
    with response:
        return response.status, json.loads(response.read(2_000_001))


def wait_ready(args, name, base_url):
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        try:
            if get_json(base_url + "/healthz", timeout=2)[0] == 200:
                return
        except (URLError, OSError, ValueError):
            pass
        if docker(args, "inspect", "--format", "{{.State.Running}}", name) != "true":
            raise RuntimeError("Container exited before health check passed")
        time.sleep(.25)
    raise RuntimeError("Container did not become healthy within 60 seconds")


def sqlite_events(logs):
    result = []
    for line in logs.splitlines():
        if line.startswith(ERROR_MARKER):
            result.append(json.loads(line[len(ERROR_MARKER):]))
    return result


def classify(status, body, events):
    if status == 200:
        return "success"
    if body.get("code") == "count_busy":
        return "count_busy"
    if any(event.get("code") == sqlite3.SQLITE_INTERRUPT for event in events):
        return "sql_timeout"
    if status is None:
        return "transport_error"
    return "http_error"


def request_record(args, name, base_url, endpoint, query, iteration):
    before = len(sqlite_events(docker(args, "logs", name)))
    record = {"endpoint": endpoint, "round": iteration, "phase": "first_request" if iteration == 1 else "repeat"}
    start = time.perf_counter()
    try:
        status, body = get_json(f"{base_url}/api/{endpoint}?{query}")
        record.update(status=status)
        for key in ("total", "projects_total", "query_ms", "count_ms", "error", "code", "has_more"):
            if key in body:
                record[key] = body[key]
        if "rows" in body:
            record["rows"] = len(body["rows"])
    except (URLError, OSError, ValueError) as error:
        body = {}
        record.update(status=None, transport_error=type(error).__name__)
    record["elapsed_ms"] = round((time.perf_counter() - start) * 1000, 3)
    events = sqlite_events(docker(args, "logs", name))[before:]
    record["sqlite_errors"] = events
    record["outcome"] = classify(record["status"], body, events)
    return record


def runtime_metrics(args, name):
    return json.loads(docker(args, "exec", name, "python", "-c", METRICS))


def container_command(args, name, scripts, mount, cpu):
    return ("run", "-d", "--name", name, "--platform", args.platform, "--read-only", "--tmpfs", "/tmp:size=16m",
            "--memory", args.memory, "--memory-swap", args.memory, "--cpus", str(cpu),
            "-p", "127.0.0.1::8080", "--mount", f"type=bind,src={args.workspace},dst=/app,readonly",
            "--mount", f"type=bind,src={scripts},dst=/app/scripts,readonly", "--mount", mount,
            "-e", "DATABASE=/app/data/search.sqlite", "-e", "PORT=8080", "-e", "REQUIRE_ORIGIN_AUTH=0",
            "--entrypoint", "python", args.image, "-u", "-c", ENTRYPOINT)


def run_case(args, scripts, mount, cpu, scenario, query):
    name = "query-diagnostic-" + uuid.uuid4().hex[:12]
    result = {"scenario": scenario, "query": query, "cpus": cpu, "records": []}
    try:
        docker(args, *container_command(args, name, scripts, mount, cpu))
        port = docker(args, "port", name, "8080/tcp").splitlines()[0]
        base_url = "http://" + port
        wait_ready(args, name, base_url)
        result["metrics_before"] = runtime_metrics(args, name)
        for iteration in range(1, args.rounds + 1):
            for endpoint in ("search", "count"):
                record = request_record(args, name, base_url, endpoint, query, iteration)
                result["records"].append(record)
                print(f"{cpu:g} CPU {scenario} {endpoint} round {iteration}: {record['outcome']} {record['elapsed_ms']} ms", flush=True)
        result["metrics_after"] = runtime_metrics(args, name)
    except (subprocess.CalledProcessError, RuntimeError, ValueError) as error:
        result["harness_error"] = str(error)
    finally:
        inspection = subprocess.run([args.docker, "inspect", name], text=True, capture_output=True, check=False)
        if inspection.returncode == 0:
            result["container_state"] = json.loads(inspection.stdout)[0]["State"]
            if "harness_error" in result:
                logs = subprocess.run([args.docker, "logs", "--tail", "100", name], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
                result["container_logs"] = logs.stdout[-16000:]
            docker(args, "rm", "-f", name)
    return result


def dataset_metadata(database):
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as connection:
        exists = connection.execute("SELECT 1 FROM sqlite_master WHERE name='dataset_metadata'").fetchone()
        if not exists:
            return {}
        row = connection.execute("SELECT value FROM dataset_metadata WHERE key='dataset'").fetchone()
        return json.loads(row[0]) if row else {}


def metadata(args):
    database = args.database
    with database.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    revision = command(["git", "-C", str(args.workspace), "rev-parse", args.ref or "HEAD"])
    image = json.loads(docker(args, "image", "inspect", args.image))[0]
    return {"started_at": datetime.now(timezone.utc).isoformat(),
            "revision": revision, "source": args.ref or "working_tree",
            "working_tree_status": command(["git", "-C", str(args.workspace), "status", "--short"]),
            "database_sha256": digest, "database_bytes": database.stat().st_size, "dataset": dataset_metadata(database),
            "image": args.image, "image_id": image["Id"], "image_architecture": image["Architecture"],
            "platform": args.platform, "memory": args.memory, "cpus": args.cpus, "storage": args.storage,
            "docker_server": json.loads(docker(args, "version", "--format", "{{json .Server}}")),
            "method": "Fresh service per CPU/scenario; sequential search/count requests. Repeats may use service count cache; failed counts are not cached. Filesystem cache is not reset. SQLITE_INTERRUPT is observed by a diagnostic exception logger; production deadline remains unchanged."}


def selected_scenarios(args):
    if args.query:
        return {"custom": args.query}
    return {name: query for name, query in scenarios().items() if not args.scenario or name in args.scenario}


def report_status(report, expect_timeout):
    outcomes: list[str] = []
    failed = False
    for case in report["cases"]:
        failed = failed or "harness_error" in case
        outcomes.extend(row["outcome"] for row in case["records"])
    timed_out = "sql_timeout" in outcomes
    failed = failed or any(outcome not in {"success", "sql_timeout"} for outcome in outcomes)
    return timed_out, int(failed or (expect_timeout and not timed_out))


def main(argv=None):
    args = parse_args(argv)
    cases = selected_scenarios(args)
    report = {"configuration": metadata(args), "cases": []}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    try:
        with source_scripts(args) as scripts, database_mount(args) as mount:
            for cpu in args.cpus:
                for name, query in cases.items():
                    report["cases"].append(run_case(args, scripts, mount, cpu, name, query))
                    args.output.write_text(json.dumps(report, indent=2) + "\n")
    finally:
        args.output.write_text(json.dumps(report, indent=2) + "\n")
    timed_out, exit_code = report_status(report, args.expect_timeout)
    print(f"Report: {args.output}; SQL timeout reproduced: {timed_out}")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
