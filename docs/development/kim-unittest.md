# Local Python test runs in KIM

This optional developer workflow requires a trusted local Docker Engine running Linux containers. Use Docker Desktop in Linux container mode on Windows. Keep the Docker engine and its local socket under your own control. The source checkout needs the existing `sandbox-docker` extra. These commands prepare the optional runtime and download the pinned image once.

```sh
uv sync --locked --extra desktop --extra server --extra dev --extra sandbox-docker
docker pull python@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
```

1. Put a small Python project in its own subfolder of Documents. Include a standard library unittest file named `test_*.py`.
2. Say “Find py files in Documents”. Check the numbered paths.
3. Say “Run tests beside file one”, substituting the correct number. Review every listed file. All listed sources can execute. Say “cancel” or “yes”.
4. Treat the result as a report from the project. A test can print misleading output or omit checks. Verify the results independently before acting on them.

The command uses only the Python files in the selected folder, up to ten files with simple module names, 64 KiB and 500 lines each. It rejects detected secrets. Keep secrets out of this folder because detection is incomplete. Nested packages, additional dependencies, pytest and custom commands are unsupported.

The runner looks up a fixed local image by digest. It transfers the checked snapshot into a memory filesystem through standard input. It runs unittest as an unprivileged user with a read-only root, no host mounts, no network beyond loopback and no inherited proxy settings. It limits CPU, memory, processes, output and lifetime. There is no local shell fallback. Only run code you trust. A container shares a kernel with its Linux host and does not guarantee isolation from hostile code.

The optional integration test requires the pinned image and a running local daemon. Set `KIM_TEST_DOCKER=1` for the test process and run `uv run --no-sync pytest tests/server/test_voice_files.py -k unittest`. It checks both a passing example and a failing assertion using temporary files. This does not test microphone recognition or a Windows installation.
