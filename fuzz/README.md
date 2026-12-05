# Fuzz testing

The [Atheris](https://github.com/google/atheris) harnesses instrument production Python code and use libFuzzer to mutate synthetic inputs according to observed branch coverage. They do not load captured assessments, the generated criterion catalog, or deployment credentials, and make no network requests.

| Target | Invariants |
| --- | --- |
| `project_conditions` | HTTP/JSON conditions either fail validation with `ValueError`, or round-trip without changes and execute as bound SQLite parameters. SQL results must equal an independent literal, case-folded comparison over synthetic records. |
| `origin_auth` | Only the exact health-check exceptions or the synthetic shared secret permit application dispatch. Denied requests return 403, and denied HEAD requests have no body. |

## Run locally

The pinned Atheris release supplies wheels for Linux x86-64 and CPython 3.12–3.14. Use a supported Linux environment or container; fuzz dependencies are separate from the service and ordinary tests.

```sh
make setup-fuzz
make fuzz FUZZ_TARGET=project_conditions FUZZ_SECONDS=60
make fuzz FUZZ_TARGET=origin_auth FUZZ_SECONDS=60
```

Each run copies its tracked seed inputs into `output/fuzz/<target>/corpus`, which libFuzzer extends. Reusing that directory preserves locally discovered coverage between runs. Logs and crash reproductions are written beneath the same output directory. Input length, per-input execution time, campaign duration, and memory are bounded.

## Reproduce and retain a failure

Replay an individual crash without starting a new campaign:

```sh
venv/bin/python fuzz/fuzz_project_conditions.py output/fuzz/project_conditions/crashes/crash-HASH
```

Use the corresponding harness for the other target. Reduce the failing input, fix the underlying behavior, and add a focused regression test. Keep a useful synthetic reproducer in that target's `corpus` directory. Accepted-input exceptions and invariant failures must not be hidden by broad exception handling.

## CI

The workflow runs each target for 60 seconds on pull requests and pushes to `main`, and for 300 seconds on the weekly schedule and manual runs. Crashes fail the job. Each job retains its synthetic corpus, log, and crash files as an artifact for seven days; CI starts from the reviewed seed corpus each time. The time bound makes these campaigns a recurring check, not an exhaustive proof of correctness.
