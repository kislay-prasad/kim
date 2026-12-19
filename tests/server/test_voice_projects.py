"""Local project edits require approval of the reviewed version."""

import pytest

pytest.importorskip("fastapi")
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from ultron.server import assistant_tools, ultron_brain, ultron_safety, voice_projects  # noqa: E402


@pytest.fixture
def say(monkeypatch, tmp_path):
    monkeypatch.setattr(ultron_safety, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(ultron_brain, "_DRAFTS", {})
    monkeypatch.setattr(ultron_brain, "_modules", lambda: (assistant_tools,))

    def fail(*a, **kw):
        pytest.fail("Unexpected provider access")

    for method in ("_prefetch", "_chat_stream", "_local"):
        monkeypatch.setattr(ultron_brain, method, fail)

    def send(text, session="projects"):
        return ultron_brain.reply(
            session, [{"role": "user", "content": text}], local_only=False
        )

    return send


def test_project_lifecycle_and_local_view(say):
    assert say("Hey Kim, create project Atlas.")[1]
    assert not voice_projects.snapshots()
    say("cancel")
    assert not voice_projects.snapshots()
    say("create project Atlas")
    assert "project 1" in say("yes")[0]
    fields = {
        "objective": "launch",
        "decision": "use blue",
        "task": "finish design",
        "deadline": "2027-07-19",
        "milestone": "first build",
        "blocker": "missing data",
    }
    for field, value in fields.items():
        assert say(f"set project 1 {field} to {value}")[1]
        assert "updated" in say("yes")[0]
    assert "Atlas" in say("list my projects")[0]
    assert "missing data" in say("show project 1")[0]
    assert "finish design" in say("morning brief")[0]
    assert "Atlas" not in str(ultron_safety.recent_actions())
    app = FastAPI()
    app.include_router(ultron_brain.ultron_router)
    with TestClient(app, base_url="http://localhost") as client:
        url = "/v1/ultron/projects"
        assert (
            client.get(url, headers={"Origin": "https://example.invalid"}).status_code
            == 403
        )
        response = client.get(url)
        assert response.headers["cache-control"] == "no-store"
        assert response.json()["projects"] == [
            {"id": 1, "name": "Atlas", "details": fields}
        ]
    assert say("delete project 1")[1]
    assert "deleted" in say("yes")[0]
    assert not voice_projects.snapshots()


def test_stale_deletion_and_invalid_deadline(say):
    say("create project Apollo")
    say("yes")
    assert not say("set project 1 deadline to 2027-02-30")[1]
    say("delete project 1")
    say("set project 1 task to test the build", "other")
    say("yes", "other")
    assert "changed" in say("yes")[0]
    assert "test the build" in say("show project 1")[0]


def test_local_handoff_preview_requires_approval_and_excludes_unrelated_fields(say):
    for cmd in (
        "create project Atlas",
        "set project 1 task to review pages",
        "set project 1 deadline to 2027-07-19",
        "set project 1 decision to keep confidential",
    ):
        assert say(cmd)[1]
        say("yes")
    before = voice_projects.snapshots()
    cmd = "Hey Kim, preview handoff for project 1."
    prompt, pending = say(cmd)
    assert pending and "aloud" in prompt and "review pages" not in prompt
    say("cancel")
    assert say(cmd)[1]
    response, pending = say("yes")
    assert not pending and "review pages" in response and "2027-07-19" in response
    assert "confidential" not in response and "Nothing was sent" in response
    assert before == voice_projects.snapshots()
    assert "review pages" not in str(ultron_safety.recent_actions())


def test_changed_task_requires_another_review(say):
    say("create project Vega")
    say("yes")
    assert say("preview handoff for project 1")[1]
    say("set project 1 task to private design", "other")
    say("yes", "other")
    text, pending = say("yes")
    assert not pending and "changed" in text and "private design" not in text
    assert "Unknown" in voice_projects.execute({"number": 1, "revision": 1})
    assert "private design" in say("show project 1")[0]


@pytest.mark.parametrize(
    "cmd",
    [
        "Pair my laptop with code 123456",
        "List paired devices",
        "Continue this conversation on my second computer",
        "Send this task to my phone",
        "Enable cross-device sync",
        "Preview handoff for project 1 and send it to my PC",
    ],
)
def test_unsupported_device_operations_do_not_reach_a_provider(cmd, say):
    text, pending = say("Hey Kim, " + cmd)
    assert not pending and "disabled" in text and "123456" not in text
    assert not ultron_safety.recent_actions()


def test_handoff_rechecks_mode_before_speaking(say, monkeypatch):
    from ultron.server import voice_modes

    monkeypatch.setattr(voice_modes, "_sessions", {})
    say("create project Atlas")
    say("yes")
    say("set project 1 task to private review")
    say("yes")
    assert say("preview handoff for project 1")[1]
    voice_modes.command("projects", "companion mode")
    assert say("yes") == (voice_modes.DENIED, False)
    assert say("preview handoff for project 1") == (voice_modes.DENIED, False)


def test_voice_lists_reach_older_projects_without_disclosing_other_pages(say):
    for n in range(10):
        assert say(f"create project Atlas {n}")[1]
        say("yes")
    first, pending = say("list my projects")
    assert not pending and "Atlas 9" in first and "Atlas 1" not in first
    assert "page 2" in first
    second, pending = say("Hey Kim, list projects page 2.")
    assert not pending and "Atlas 0" in second and "Atlas 1" in second
    assert "Atlas 9" not in second and "page 3" not in second
    assert "No projects" in say("show my projects page 3")[0]
    assert "Atlas" not in str(ultron_safety.recent_actions())


def test_clear_project_field_preserves_other_details_and_rechecks_revision(say):
    for cmd in (
        "create project Atlas",
        "set project 1 blocker to waiting for parts",
        "set project 1 task to build prototype",
    ):
        assert say(cmd)[1]
        say("yes")
    prompt, pending = say("Hey Kim, clear project 1 blocker.")
    assert pending and "waiting for parts" in prompt and "Atlas" in prompt
    assert "build prototype" not in prompt
    say("cancel")
    assert "waiting for parts" in say("read project 1")[0]
    assert say("clear project 1 blocker")[1]
    assert say("set project 1 blocker to waiting for budget", "other")[1]
    say("yes", "other")
    assert "changed" in say("yes")[0]
    assert "waiting for budget" in say("read project 1")[0]
    assert say("clear project 1 blocker")[1]
    assert "updated" in say("confirm")[0]
    assert voice_projects.snapshots()[0]["details"] == {"task": "build prototype"}
    assert not say("clear project 1 blocker")[1]
    assert "waiting for budget" not in str(ultron_safety.recent_actions())


@pytest.mark.parametrize(
    "command",
    ["set project 1 task to", "clear project 1", "clear project 1 task and deadline"],
)
def test_incomplete_project_edits_are_local_and_never_mutate(say, command):
    say("create project Atlas")
    say("yes")
    answer, pending = say(command)
    assert answer and not pending
    assert voice_projects.snapshots()[0]["details"] == {}


def test_spoken_project_ids_preserve_review_and_revision_checks(say):
    with ultron_safety.db() as con:
        con.executemany(
            "INSERT INTO projects (id,name) VALUES (?,?)",
            [(20, "Neighbour"), (21, "Atlas"), (100, "Vega")],
        )
    assert "Atlas" in say("Hey Kim, read project twenty-one.")[0]
    edit = "Set project number twenty one task to review plans"
    prompt, pending = say(edit)
    assert pending and "Project 21, Atlas" in prompt
    say("cancel")
    assert "review plans" not in say("show project 21")[0]
    assert say(edit)[1]
    assert "updated" in say("yes")[0]
    prompt, pending = say("Preview handoff for project twenty-one")
    assert pending and "review plans" not in prompt
    reply = say("yes")[0]
    assert "review plans" in reply and "Nothing was sent" in reply
    assert say("clear project TWENTY ONE task")[1]
    assert say("update project 21 task to inspect parts", "other")[1]
    say("yes", "other")
    assert "changed" in say("yes")[0]
    assert say("delete project one hundred")[1]
    assert "deleted" in say("yes")[0]
    assert "inspect parts" in say("read project twenty one")[0]
    assert "Neighbour" in say("read project twenty")[0]
    assert "review plans" not in str(ultron_safety.recent_actions())


def test_spoken_project_pages_and_malformed_numbers(say):
    with ultron_safety.db() as con:
        con.executemany(
            "INSERT INTO projects (id,name) VALUES (?,?)",
            [(i, f"Saffron {i}") for i in range(1, 11)],
        )
    assert say("show my projects page two") == say("list projects page 2")
    assert "Saffron 1" in say("read projects page two")[0]
    before = voice_projects.snapshots()
    for token in ("zero", "one and two", "two-three", "one hundred one", "1.5"):
        for cmd in (
            f"delete project {token}",
            f"list projects page {token}",
            f"set project {token} task to wrong",
            f"preview handoff for project {token}",
        ):
            text, pending = say(cmd)
            assert not pending and "Saffron" not in text
    text, pending = say("Preview handoff for project two and send it to my phone")
    assert not pending and "disabled" in text
    assert voice_projects.snapshots() == before


def test_project_task_can_start_with_another_field_name(say):
    assert say("create project Delta")[1]
    say("yes")
    assert say("set project one task decision review")[1]
    assert "updated" in say("yes")[0]
    assert voice_projects.snapshots()[0]["details"] == {"task": "decision review"}
