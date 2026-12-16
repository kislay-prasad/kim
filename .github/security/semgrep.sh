#!/usr/bin/env bash
# Use the same blocking policy for both scans and the isolated positive control.
set -euo pipefail

scan() {
  semgrep scan --config=p/python --config=p/security-audit --error --strict \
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
    scan semgrep.json "${args[@]}" src/ultron scripts/security
    ;;
  full)
    scan semgrep-full.json src/ultron scripts/security
    ;;
  control)
    # Scan only. This temporary Python source is never executed.
    fixture=$(mktemp -d)/semgrep_control.py
    printf '%s\n' 'def calculate(expression):' '    return eval(expression)' > "$fixture"
    status=0
    scan semgrep-control.json "$fixture" || status=$?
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
PY
    ;;
  *) exit 2 ;;
esac
