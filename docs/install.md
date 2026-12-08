# Installation and demonstration

[Download Faultline v0.2.0](https://github.com/raimbekalish/faultline/releases/tag/v0.2.0)
for offline evidence verification, inspection, comparison, and reliability gates.
Choose one archive and its accompanying `SHA256SUMS`. Full fault experiments use
the [source workflow](#full-experiment-demonstration).
See the [v0.2.0 release notes](releases/v0.2.0.md) for scope and qualification.

The historical 2026-10-25 qualification archives lack required notices and must
not be distributed; see [the dated validation record](validation.md).

## Choose the offline tool

Choose the suffix that matches the target OS and architecture. Runtime
evidence is revision-specific. See the matrices in the [v0.1.0 notes](releases/v0.1.0.md)
and [v0.2.0 notes](releases/v0.2.0.md).

All are CGO-disabled. The existing-bundle workflow needs no Docker, SQLite,
collector, Go installation, network or account. Windows is unsupported.

**macOS policy limitation:** no package has Developer ID signing or notarization.
The ARM64 executable has a linker ad-hoc signature. AMD64 is unsigned. Gatekeeper
assessment rejected the v0.1.0 candidates even though local execution worked.
An externally downloaded or quarantined execution journey remains unqualified.
Do not disable security policy automatically. If blocked, follow organizational
policy and consider building reviewed source locally. Source building does not
imply publisher authentication or guaranteed permission under managed policies.

## Verify and extract a package

From the directory containing the downloaded archive and outer manifest, run
the block below. The example selects macOS ARM64. Set `archive_file` to the
exact filename for your target. The block stops if either checksum check fails.

```sh
(
set -eu
archive_file='faultline-bundle_0.2.0_5a719aa8fd7d_darwin_arm64.tar.gz'
case "$(uname -s)" in
  Darwin) checksum() { shasum -a 256 "$@"; } ;;
  Linux) checksum() { sha256sum "$@"; } ;;
  *) printf '%s\n' 'Use macOS or Linux for this walkthrough.' >&2; exit 1 ;;
esac
actual=$(checksum "$archive_file")
grep -Fx -- "$actual" SHA256SUMS
mkdir faultline-offline
tar -xzf "$archive_file" -C faultline-offline
cd faultline-offline
checksum -c SHA256SUMS
./faultline-bundle --version
)
```

Use a new extraction directory you own. SHA-256 checksums verify file integrity
and consistency. They do not authenticate the publisher. Open `USAGE.md` in the
extracted directory or follow the [offline quickstart](../README.md#offline-quickstart)
for the synthetic evidence and all three verdicts.

Inspect real evidence copied from another machine:

```sh
./faultline-bundle verify /absolute/path/to/left.flb
./faultline-bundle inspect /absolute/path/to/left.flb
./faultline-bundle compare /absolute/path/to/left.flb /absolute/path/to/right.flb
```

Inputs must be regular `.flb` files. Inspect includes actual samples, status,
cleanup, provenance and trace references; missing evidence is not reconstructed.
Compare uses right-minus-left deltas in ms and failure-rate percentage points.
Undefined relative changes are null. Exit 0 includes `not_comparable`: check
eligibility and reasons before using deltas. Recorded condition equality does not
prove controlled execution, independent replication or statistical significance.
See [evidence semantics](evidence.md).

The v0.1.0 binaries lack `evaluate` and the packaged quickstart.

## Reviewed-source fallback

Build prerequisites: Git and Go 1.26.8. A first build can need module downloads;
this is distinct from the network-independent executable. No C compiler or SQLite
is needed for this tool. The example builds the reviewed v0.2.0 revision.
For another release, cross-check the full revision in its `VERSION.json` against
the official source and release record. Checksums and metadata do not authenticate
the source.

```sh
(
set -eu
git clone https://github.com/raimbekalish/faultline.git
cd faultline
reviewed_revision='5a719aa8fd7d4a62847c2e3e78dae5cb4b39b4e1'
reviewed_version='0.2.0'
git switch --detach "$reviewed_revision"
test "$(git rev-parse HEAD)" = "$reviewed_revision"
source_revision=$(git rev-parse HEAD)
mkdir -p artifacts/bin
CGO_ENABLED=0 go build -buildvcs=false -trimpath \
  -ldflags="-X github.com/raimbekalish/faultline/internal/buildinfo.Version=$reviewed_version -X github.com/raimbekalish/faultline/internal/buildinfo.Revision=$source_revision" \
  -o artifacts/bin/faultline-bundle ./cmd/faultline-bundle
./artifacts/bin/faultline-bundle --version
)
```

No security settings are modified. The 2026-10-25 qualification checked a clean
tracked-source export/build and real bundle verification; that historical snapshot
is not a permanent installation pin. Build only the reviewed revision you selected.

## Full experiment demonstration

Prerequisites: the source checkout, Git, a POSIX shell, local Docker/Compose with a
Unix socket, and permission to run its isolated sample. Images/build dependencies
may need network access initially. No Docker socket is mounted into containers.
Use a **new** output directory and retain your evidence:

```sh
(
set -eu
mkdir -p artifacts
mkdir artifacts/demo-v020
./scripts/experiment.sh run -spec examples/latency.json \
  -db artifacts/demo-v020/history.sqlite > artifacts/demo-v020/latency.json
./scripts/experiment.sh --tracing run -spec examples/timeouts.json \
  -db artifacts/demo-v020/history.sqlite > artifacts/demo-v020/timeouts.json
)
```

Each command tears down its owned stack. For export/dashboard from source,
Go/C and Node/npm are additional build prerequisites; they are not needed for
standalone offline bundle inspection:

```sh
make cli offline
./artifacts/bin/faultline history list -db artifacts/demo-v020/history.sqlite
```

Choose the 80 ms and 400 ms history IDs from that output, replacing LEFT_ID/RIGHT_ID:

```sh
./artifacts/bin/faultline bundle export -db artifacts/demo-v020/history.sqlite \
  -out artifacts/demo-v020/left.flb LEFT_ID
./artifacts/bin/faultline bundle export -db artifacts/demo-v020/history.sqlite \
  -out artifacts/demo-v020/right.flb RIGHT_ID
./artifacts/bin/faultline-bundle compare artifacts/demo-v020/left.flb artifacts/demo-v020/right.flb
./scripts/dashboard.sh -db artifacts/demo-v020/history.sqlite -ttl 30m
```

Open the exact printed loopback URL. The dashboard reads persisted evidence with
experiment services already stopped. Ctrl-C requests shutdown; lifetime is bounded.
No browser experiment execution or arbitrary targets exist.

The demonstration differs in configuration, sample count and tracing, so expect
`descriptive_only`. A 400 ms injection exceeds the frontend's 250 ms dependency
deadline; actual HTTP outcomes and recovery must be inspected, not assumed. During
the historical 2026-10-25 qualification: 80 ms fault mean 82.613667 ms, 0/10
failures; 400 ms fault mean 252.369658 ms, 5/5 HTTP504; baseline/recovery all successful, cleanup confirmed.
These are recorded examples, not predictions or causal/significance claims.
Temporary Jaeger traces disappear at teardown; references do not keep them alive.

## Interrupted-run cleanup

Ctrl-C/SIGTERM request cleanup. SIGKILL, Docker failure, or a host crash can leave
resources behind. If interrupted forcibly, use `docker compose ls -a` to identify
the exact project created by your run. From the source checkout, replace
`REPLACE_WITH_OWNED_PROJECT` with that project name before running:

```sh
project='REPLACE_WITH_OWNED_PROJECT'
test "$project" != 'REPLACE_WITH_OWNED_PROJECT' &&
  FAULTLINE_PROJECT="$project" docker compose -p "$project" \
  -f deploy/compose.yaml -f deploy/compose.tracing.yaml -f deploy/compose.ui.yaml \
  down --volumes --remove-orphans --timeout 12
```

Use all three files even if tracing was disabled: this also selects any optional
Jaeger container and viewer network left by an interrupted run. Teardown does not
create missing services. Never substitute another project's name.

## Native package decision

The historical 2026-10-25 macOS ARM64 CLI/dashboard candidate passed tests on macOS
26.6.2, but its CGO executables embed minimum macOS **26.0** / SDK 26.5. The offline
binaries' embedded 12.0 minimum is different and is not a tested-old-OS claim.
The v0.2.0 binary release ships the four offline archives and their checksum
manifest. Use the source checkout for the native CLI and dashboard.
