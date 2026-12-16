# Semgrep findings triage (P0-3)

The CI security job runs Semgrep with `p/python` and `p/security-audit` and
fails on any finding (`--error`). The scan settings were not changed. On the
imported OpenUltron code it reported 41 findings. Each one is listed here
with what was done.

A finding is suppressed only with a `# nosemgrep: <rule>` comment directly
above the line, under a `# Reviewed in P0-3:` comment that gives the reason.
Any new finding anywhere else still fails CI.

## Fixed in code (16)

| Rule | Where | Fix |
|---|---|---|
| dynamic-urllib-use-detected (11) | agents/hybrid/advisors.py, agents/hybrid/conductor.py, cli/_version_check.py, cli/gui_cmd.py, cli/mine_cmd.py (4), evals/datasets/webchorearena.py (2), mining/cpu_pearl.py | New `ultron.security.http_open.urlopen_http`: refuses non-http(s) URLs before any I/O and uses an opener with no file, FTP or data handlers, so redirects can't reach them either. |
| use-defused-xml (3) | connectors/apple_health.py, connectors/news_rss.py, tools/storage/ingest.py | Parse with `defusedxml` (new dependency, pure Python). Entity tricks raise instead of expanding. |
| nan-injection (2) | server/auth_middleware.py | Preflight check compares header text instead of casting it with `bool()`. Same behaviour. |

## Gated and annotated (3)

| Rule | Where | Why it stays | What changed |
|---|---|---|---|
| eval-detected, exec-detected | tools/repl.py | The REPL tool exists to run model-written Python. | Its in-process limits can be escaped (object introspection reaches real builtins and `subprocess.Popen`; shown in tests), so the tool now has `requires_confirmation=True`. Server paths refuse it; a person must approve it elsewhere. |
| exec-detected | agents/rlm_repl.py | The RLM agent works by running model-written Python. | The `rlm_repl` tool is now confirmation-gated and the agent passes its confirmation settings through. |

## Reviewed as not a vulnerability (22)

| Rule | Where | Reason |
|---|---|---|
| python-logger-credential-disclosure (9) | cli/ask.py, cli/serve.py, connectors/google_auth.py, connectors/slack_connector.py, core/credentials.py (2), engine/ollama.py (2), security/boundary.py | The rule matches words like "token" or "credential" in the message. None of these log a secret value: they log counts, file paths, an expiry time, a destination name, or model control tokens. The Slack case has a test proving the token is not in the message. |
| insecure-hash-algorithm-sha1 | connectors/whatsapp.py | Used only to make a document id, with `usedforsecurity=False`. Changing it would give stored documents new ids. |
| eval-detected | core/config.py | Evaluates a dataclass type annotation from the module's own source, never user input. |
| eval-detected (2), exec-detected (7) | evals/execution/webchorearena_env.py, evals/scorers/coding_assistant.py, evals/scorers/coding_task.py, evals/scorers/pinchbench.py | Benchmark harness code. It runs only when a developer runs evals, and executes benchmark or model code by design. Not reachable from the KIM app. See limitations. |
| subprocess-shell-true (2) | tools/shell_exec.py, security/subprocess_sandbox.py | The shell tool runs commands by design and is confirmation-gated. `run_sandboxed` is an API for caller-supplied shell commands and has no callers in `src`. |

## Limitations

- The eval scorers run model-written code in the developer's own process.
  Running evals should move to a separate sandbox before anyone runs
  untrusted benchmarks.
- `p/python` and `p/security-audit` are fetched from the Semgrep registry at
  run time, so a registry rule update can add findings without a code change.
