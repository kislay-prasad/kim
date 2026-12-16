# Semgrep findings triage (P0-3)

The CI security job runs Semgrep with `p/python` and `p/security-audit` and
fails on any finding (`--error`). CI now runs both differential and full checks with those rules. On the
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

## Reviewed exceptions (22)

| Rule | Where | Reason |
|---|---|---|
| python-logger-credential-disclosure (9) | cli/ask.py, cli/serve.py, connectors/google_auth.py, connectors/slack_connector.py, core/credentials.py (2), engine/ollama.py (2), security/boundary.py | The rule matches words like "token" or "credential" in the message. The intended fields are counts, file paths, an expiry time, a destination name, or model control tokens. The Slack case has a test proving the token is not in the message. |
| insecure-hash-algorithm-sha1 | connectors/whatsapp.py | Used only to make a document id, with `usedforsecurity=False`. Changing it would give stored documents new ids. |
| eval-detected | core/config.py | Evaluates a dataclass type annotation from the module's own source, never user input. |
| eval-detected (2), exec-detected (7) | evals/execution/webchorearena_env.py, evals/scorers/coding_assistant.py, evals/scorers/coding_task.py, evals/scorers/pinchbench.py | Benchmark harness code. It runs only when a developer runs evals, and executes benchmark or model code by design. Treat these as trusted developer operations only. See limitations. |
| subprocess-shell-true (2) | tools/shell_exec.py, security/subprocess_sandbox.py | The shell tool runs commands by design and is confirmation-gated. `run_sandboxed` is an API for caller-supplied shell commands and has no callers in `src`. |

## Limitations

- The eval scorers run model-written code in the developer's own process.
  Running evals should move to a separate sandbox before anyone runs
  untrusted benchmarks.
- `p/python` and `p/security-audit` are fetched from the Semgrep registry at
  run time, so a registry rule update can add findings without a code change.


## Independent reconciliation against the original report

The [original CI run](https://github.com/kislay-prasad/kim/actions/runs/49742219867)
produced artifact `16972821682`. Rescanning the two configured roots at
`8b93ff9` with Semgrep 1.185.0 reproduced all 41 entries by full rule ID,
path and start line. The table uses their original JSON order and lines,
relative to `src/ultron/`. The review target was `fa717fe`. No additional
exceptions were introduced.

| IDs | Original locations | Review outcome |
|---|---|---|
| 1–2 | agents/hybrid/advisors.py:83, agents/hybrid/conductor.py:179 | Both model probes use the HTTP-only opener. |
| 3 | agents/rlm_repl.py:218 | Execution remains. The RLM tool declares confirmation and forwards the runtime policy. |
| 4, 6 | cli/_version_check.py:194, cli/gui_cmd.py:386 | Both probes use the same restricted opener. |
| 5, 11 | cli/ask.py:1085, cli/serve.py:750 | Token budget and model name, then tool names and counts. Neither message formats key values. |
| 7–10 | cli/mine_cmd.py:95,103,114,129 | Metrics, URL and both request calls use the restricted opener. |
| 12, 14, 41 | connectors/apple_health.py:18, connectors/news_rss.py:14, tools/storage/ingest.py:10 | All three parser imports switched to defusedxml. Regression tests cover entity rejection for each input. |
| 13, 15 | connectors/google_auth.py:89, connectors/slack_connector.py:403 | Expiry metadata and validation error text respectively. Retain the Slack error redaction test. |
| 16 | connectors/whatsapp.py:280 | Non-security document identity only. Changing the hash affects existing IDs. |
| 17 | core/config.py:1910 | Resolves a source-defined field annotation. Keep the exception limited to those types. |
| 18–19 | core/credentials.py:123,128 | File and backup paths. Paths and exception diagnostics still deserve privacy controls. |
| 20–21 | engine/ollama.py:261,475 | Both branches check for model control tokens. This is a narrow classification, not a general guarantee about logging model output. |
| 22–23, 33 | evals/datasets/webchorearena.py:128,142, mining/cpu_pearl.py:169 | Both dataset requests and the mining request use the restricted opener. |
| 24–25 | evals/execution/webchorearena_env.py:397,432 | URL and element expressions still execute in the benchmark process. Trusted fixtures only. |
| 26–27 | evals/scorers/coding_assistant.py:93,101 | Both solution and test execution remain in-process. Isolation remains outstanding. |
| 28–31 | evals/scorers/coding_task.py:53,68,81,86 | Solution, test and both per-line execution sites retain the same isolation risk. |
| 32 | evals/scorers/pinchbench.py:391 | Generated code still runs in-process. Same restriction as the other scorers. |
| 34 | security/boundary.py:100 | Warning formats the destination rather than outbound content. Keep secrets out of destination labels. |
| 35 | security/subprocess_sandbox.py:99 | No direct caller found under src. Reassess before enabling a caller. |
| 36–37 | server/auth_middleware.py:69,70 | Both checks compare nonempty strings. The OPTIONS requirement remains. |
| 38–39 | tools/repl.py:330,336 | Expression and statement execution share a confirmation-required tool. Approval does not provide isolation. |
| 40 | tools/shell_exec.py:182 | Intentional shell semantics. Depends on enforcement of the tool's confirmation flag. |

The 16 code fixes, 3 gated sites and 22 reviewed exceptions reconcile to 41.
A passing scan does not certify end-to-end permission enforcement (P0-4)
or safe execution of untrusted benchmarks. The full check uses the same
target roots, file selection, rules and inline exceptions as the differential
check, without commit comparison. The control report is expected to contain
an isolated finding and must be evaluated separately from production results.
