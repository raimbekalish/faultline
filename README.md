# Faultline

[![CI](https://github.com/raimbekalish/faultline/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/raimbekalish/faultline/actions/workflows/ci.yml)
[![Latest release](https://img.shields.io/github/v/release/raimbekalish/faultline)](https://github.com/raimbekalish/faultline/releases/latest)
[![MIT license](https://img.shields.io/github/license/raimbekalish/faultline)](LICENSE)
[![Go version](https://img.shields.io/github/go-mod/go-version/raimbekalish/faultline)](go.mod)

**Local-first reliability testing with fault injection, distributed tracing, and offline reliability gates.**

Measure how a service handles a slow dependency and whether it recovers. Faultline
records a baseline, injects latency into an isolated Docker Compose sample, removes
the fault, and measures recovery. Inspect the requests and optional traces, share
the run as a `.flb` bundle, or evaluate the recorded evidence against a policy in CI.

**[Download v0.2.0](https://github.com/raimbekalish/faultline/releases/latest)** ·
**[Offline quickstart](#offline-quickstart)** ·
**[Watch the 80-second demo](#watch-the-demo)** ·
**[Documentation](#documentation)**

## Offline quickstart

Download the matching macOS or Linux `faultline-bundle` archive and `SHA256SUMS`.
[Verify the archive checksum, extract to a new directory, then verify the member checksums](docs/install.md#verify-and-extract-a-package).
SHA-256 checksums verify file integrity and consistency. They do not authenticate the publisher.

From the extracted directory, run these commands individually. The last two
evaluations intentionally exit nonzero.

```sh
./faultline-bundle verify examples/offline-gate/synthetic-sample.flb
./faultline-bundle evaluate examples/offline-gate/synthetic-sample.flb --policy examples/offline-gate/pass.json
./faultline-bundle evaluate examples/offline-gate/synthetic-sample.flb --policy examples/offline-gate/fail.json
./faultline-bundle evaluate examples/offline-gate/synthetic-sample.flb --policy examples/offline-gate/indeterminate.json
```

| Command or policy | Expected result | Exit |
| --- | --- | ---: |
| `verify` | Bundle checksums and evidence validated | 0 |
| `pass.json` | **PASS** — recorded fault p95 meets the 5 ms limit | 0 |
| `fail.json` | **FAIL** — the same p95 exceeds the stricter 4 ms limit | 3 |
| `indeterminate.json` | **INDETERMINATE** — the policy needs three fault samples and the bundle has two | 4 |

The bundle contains synthetic observations. The packaged walkthrough in `USAGE.md`
needs no Docker, Go, SQLite, Jaeger, network access, or account after download.
For a real run, verify its `.flb`, then evaluate it with your own versioned
policy. The [CI guide](docs/ci.md#use-an-offline-gate-in-your-pipeline) shows how
to preserve JSON verdicts and fail the job when evidence is insufficient.

**macOS:** The binaries lack Developer ID signing and notarization. Downloaded
or quarantined execution under Gatekeeper remains unqualified. If blocked,
follow local security policy and [build reviewed source](docs/install.md#reviewed-source-fallback).

## Run a sample experiment from source

Full experiments require the source checkout, Git, a POSIX shell, and local
Docker Engine or Docker Desktop with Compose v2 or later. The wrapper uses a
local Unix socket and owns the sample stack and its teardown. The first build
may need network access.

```sh
git clone --branch v0.2.0 https://github.com/raimbekalish/faultline.git
cd faultline
./scripts/experiment.sh run -spec examples/latency.json
./scripts/experiment.sh --tracing run -spec examples/timeouts.json
./scripts/experiment.sh history list
```

Both spec runs persist to `artifacts/faultline.sqlite` by default and write JSON
reports to stdout. The tracing-enabled run emits OpenTelemetry spans. Use the
[full experiment walkthrough](docs/install.md#full-experiment-demonstration)
to export both runs, compare bundles, and open the React dashboard. It reads
local SQLite history through a read-only loopback API and shows phase charts,
raw observations, and trace references. Temporary Jaeger traces expire at
teardown. Bundles carry references, observations, configuration, and provenance.

Fault injection is limited to the checked-in sample topology. The downloaded
offline tool verifies, inspects, compares, and evaluates recorded evidence.
Check experiment execution and cleanup separately from the reliability verdict.
See the [safety model](docs/architecture.md#safety-model) and
[interrupted-run cleanup instructions](docs/install.md#interrupted-run-cleanup).

## What the release qualification observed

| Injected latency | Baseline | Fault | Recovery | Fault p95 | Recovery p95 |
| --- | --- | --- | --- | ---: | ---: |
| 80 ms | 10 × HTTP 200 | 10 × HTTP 200 | 10 × HTTP 200 | 86.306 ms | 1.127 ms |
| 400 ms | 5 × HTTP 200 | 5 × HTTP 504 | 5 × HTTP 200 | 255.787 ms | 2.802 ms |

The two sample runs recorded **45 HTTP observations**. The traced timeout run
yielded **15 correlated traces**. Both wrappers exited 0 with cleanup verified,
both exported bundles verified, and all four real policy evaluations matched
their expected verdicts. The real-data Playwright dashboard journey passed.
All four final offline archives ran in the documented native or emulated
environments.

These are descriptive results from two small, sequential experiments with
different configurations and tracing settings. They establish no throughput,
statistical significance, production performance, or controlled comparison.
[Detailed validation](docs/validation.md#v020-end-to-end-qualification--2026-12-07) ·
[Release runtime coverage](docs/releases/v0.2.0.md#final-distribution-verification)

## Watch the demo

[![Watch the 80-second Faultline demo showing real HTTP 504 failures](docs/images/demo-preview.jpg)](https://github.com/user-attachments/assets/4fcc2604-4000-4d26-87f4-30af3e5577cc)

The captioned demo shows dependency latency, HTTP 504s, recovery, and portable
evidence comparison. The dashboard below shows actual persisted sample runs
from an earlier qualification.

![Read-only Faultline dashboard showing persisted 80 ms and 400 ms experiments](docs/images/dashboard.png)

## Architecture

```mermaid
flowchart LR
  CLI["Go experiment runner"] --> Frontend["Sample frontend"]
  Frontend --> Proxy["Toxiproxy"]
  Proxy --> Dependency["Sample dependency"]
  CLI -->|latency control| Proxy
  CLI --> History[("SQLite history")]
  CLI -. optional spans .-> Jaeger["Temporary Jaeger"]
  Frontend -. optional spans .-> Jaeger
  Dependency -. optional spans .-> Jaeger
  History --> API["Read-only loopback API"]
  API --> UI["React dashboard"]
  History --> Bundle["Portable .flb bundle"]
  Bundle --> Offline["faultline-bundle"]
  Policy["Versioned policy JSON"] --> Offline
  Offline -->|verify / inspect / compare| Evidence["Evidence and comparisons"]
  Offline -->|evaluate| Verdict["JSON verdict and exit code"]
```

## Documentation

- **Start here** — [Install and verify](docs/install.md) · [v0.2.0 release notes](docs/releases/v0.2.0.md)
- **Run and inspect** — [Architecture](docs/architecture.md) · [Tracing](docs/tracing.md) · [History](docs/history.md) · [Dashboard](docs/dashboard.md)
- **Share and evaluate** — [Evidence format and policy contract](docs/evidence.md#offline-reliability-gates) · [CI gate example](docs/ci.md#use-an-offline-gate-in-your-pipeline)
- **Contribute** — [Local checks and CI](docs/ci.md) · [Validation records](docs/validation.md) · [Roadmap](docs/roadmap.md) · [Security](SECURITY.md) · [Contributor instructions](AGENTS.md)

[MIT license](LICENSE)
