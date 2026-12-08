# Continuous integration

The [CI workflow](../.github/workflows/ci.yml) runs for pull requests targeting
`main`, pushes to `main`, and manual dispatches. It uses four standard hosted jobs.

| Check | Runtime | Local equivalent |
| --- | --- | --- |
| Backend | Ubuntu 24.04 AMD64, Go 1.26.8 with CGO, C compiler and Python 3 | `make check` |
| Frontend | Ubuntu 24.04 AMD64, Node.js 24 and npm | `make frontend-check` |
| Extracted-package smoke | Ubuntu 24.04 AMD64 and macOS 15 ARM64, Go 1.26.8 and Python 3 | [Build and smoke-test a candidate](release.md#offline-gate-archive-smoke-test) |

The backend checks the shell wrapper, packaging, Go formatting, vet and race
tests. The frontend installs from the lockfile and runs the formatting, Vitest,
TypeScript and Vite build checks. Each smoke job builds offline candidates and
executes only its matching archive. The smoke log is retained for seven days.
The workflow uses Go and npm caches keyed to dependency files. These checks
require no Docker, Jaeger, private credentials or release publishing permissions.
Real fault experiments, tracing integration and browser end-to-end tests are
separate from ordinary PR checks.

Run the commands from a clean checkout without ignored experiment artifacts
containing Go source, since `go vet ./...` and `go test ./...` also discover
untracked Go packages. On macOS, if the filesystem tests reject a symlinked
temporary path, point `TMPDIR` at a new private directory with a canonical path.

Native Linux AMD64 and macOS ARM64 are the workflow's intended runtime coverage.
Consult the [Actions runs](https://github.com/raimbekalish/faultline/actions/workflows/ci.yml)
for observed results. Earlier local candidate checks exercised macOS ARM64
natively and macOS AMD64 through Rosetta. Cross-builds do not qualify the other
archives. Local extraction does not qualify downloaded macOS packages under
Gatekeeper. See the [release limitations](release.md#platform-evidence).

## Use an offline gate in your pipeline

Obtain an existing finalized `.flb` from a trusted previous job or another
machine. A producer can export an existing run with
`faultline bundle export -db HISTORY.sqlite -out evidence/run.flb RUN_ID`.
Make that file available in the evaluation job, for example by downloading
the producer's artifact into `evidence/`. Use a verified, compatible
`faultline-bundle` build that supports `evaluate` and commit your schema-1
policy with your application. The example below uses Faultline's sample
[dependency policy](../examples/policies/dependency-budget.json). Set the paths
to match your checkout, evidence and policy.

```yaml
steps:
  # Run after checkout and after placing the verified binary and evidence.
  - name: Evaluate recorded Faultline evidence
    shell: sh
    env:
      TOOL: ./faultline-bundle
      EVIDENCE: evidence/run.flb
      POLICY: examples/policies/dependency-budget.json
    run: |
      set -eu
      mkdir -p gate-results
      if "$TOOL" verify "$EVIDENCE" >gate-results/verification.json 2>gate-results/verification.stderr; then
        :
      else
        status=$?
        printf 'Evidence verification failed (exit %s)\n' "$status" >&2
        cat gate-results/verification.stderr >&2
        exit "$status"
      fi

      status=0
      "$TOOL" evaluate "$EVIDENCE" --policy "$POLICY" \
        >gate-results/evaluation.json 2>gate-results/evaluation.stderr || status=$?
      case "$status" in
        0) echo 'PASS: recorded observations meet the policy' ;;
        3) echo 'FAIL: a reliability threshold was violated' >&2 ;;
        4) echo 'INDETERMINATE: insufficient or unsuitable evidence' >&2 ;;
        1) echo 'ERROR: invalid evidence or policy, I/O failure, or cancellation' >&2 ;;
        2) echo 'ERROR: invalid command usage' >&2 ;;
        *) printf 'ERROR: unexpected exit %s\n' "$status" >&2 ;;
      esac
      cat gate-results/evaluation.stderr >&2
      exit "$status"
  - name: Retain gate results
    if: ${{ !cancelled() }}
    uses: actions/upload-artifact@b7c566a772e6b6bfb58ed0dc250532a479d7789f # v6.0.0
    with:
      name: faultline-gate-results
      path: gate-results/
      retention-days: 7
```

This fails the job closed unless the evaluator returns `PASS`. Exit `3`
means sufficiently supported observations violated a policy. Exit `4` means
the evidence cannot support a decision. Valid evaluations return JSON for all
three outcomes. Errors may leave an empty JSON file, so retain stderr as well.
The gate judges the recorded observations. When the same pipeline runs an
experiment, require the experiment wrapper's own successful exit separately.
Its execution and Compose teardown status cannot be inferred from a gate
verdict. The evaluation job needs no Docker.
