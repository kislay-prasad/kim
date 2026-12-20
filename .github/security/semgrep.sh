#!/usr/bin/env bash
# Use the same blocking policy for both scans and the isolated positive control.
set -euo pipefail

targets=(src/ultron scripts/security frontend/src)

scan() {
  semgrep scan --config=p/python --config=p/security-audit --error --strict \
    --config=.github/security/frontend.yml \
    --metrics=off --disable-version-check --skip-unknown-extensions \
    --json --output "$@"
}

case "$1" in
  differential)
    args=()
    if [[ -n ${BASELINE:-} && $BASELINE != 0000000000000000000000000000000000000000 ]]; then
      git cat-file -e "$BASELINE^{commit}"
      args+=(--baseline-commit "$BASELINE")
    fi
    scan semgrep.json "${args[@]}" "${targets[@]}"
    ;;
  full)
    scan semgrep-full.json "${targets[@]}"
    python3 - <<'PY'
import json
import subprocess
from pathlib import Path

tracked = subprocess.check_output(["git", "ls-files", "-z", "--", "frontend/src"])
expected = {name for name in tracked.decode().split("\0") if name.endswith((".ts", ".tsx"))}
report = json.loads(Path("semgrep-full.json").read_text())
missing = expected.difference(report["paths"]["scanned"])
if not expected or missing:
    raise SystemExit(f"Incomplete frontend scan. Missing files: {sorted(missing)}")
print(f"Verified coverage of {len(expected)} tracked TypeScript and TSX files")
PY
    ;;
  control)
    # Scan only. Neither fixture is executed.
    fixtures=$(mktemp -d)
    printf '%s\n' 'def calculate(expression):' '    return eval(expression)' > "$fixtures/semgrep_control.py"
    printf '%s\n' 'export function calculate(expression: string) {' '  return eval(expression)' '}' \
      > "$fixtures/semgrep_control.tsx"
    status=0
    scan semgrep-control.json "$fixtures/semgrep_control.py" "$fixtures/semgrep_control.tsx" || status=$?
    if [[ $status != 1 ]]; then
      echo "Expected finding exit code 1, got $status" >&2
      exit 1
    fi
    python3 - <<'PY'
import json
from pathlib import Path

report = json.loads(Path("semgrep-control.json").read_text())
if report["errors"] or not any(
    Path(hit["path"]).name == "semgrep_control.py"
    and hit["check_id"].endswith(".eval-detected")
    and hit["start"]["line"] == 2
    for hit in report["results"]
):
    raise SystemExit("Missing expected eval finding or scanner reported errors")
if not any(
    Path(hit["path"]).name == "semgrep_control.tsx"
    and hit["check_id"].split(".")[-1] == "kim-frontend-eval"
    and hit["start"]["line"] == 2
    for hit in report["results"]
):
    raise SystemExit("Missing expected frontend eval finding")
PY
    ;;
  *) exit 2 ;;
esac
