"""with-lock, on the real test database."""

import subprocess
import sys

import pytest
from postgres import get_engine
from postgres.lock import NORMALIZE, advisory_lock

from scripts import with_lock


def test_the_lock_is_held_while_the_command_runs(db_connection, monkeypatch):
    seen: list[tuple[list[str], bool]] = []

    def run(command, check):
        # What a normalize run would find: it takes the same lock before it starts.
        with advisory_lock(get_engine(), NORMALIZE) as acquired:
            seen.append((command, acquired))
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(with_lock.subprocess, "run", run)

    assert with_lock.main(["normalize", "--", "bash", "export.sh"]) == 0
    assert seen == [(["bash", "export.sh"], False)]
    with advisory_lock(get_engine(), NORMALIZE) as acquired:
        assert acquired


def test_nothing_runs_while_normalize_holds_the_lock(
    db_connection, monkeypatch, capsys
):
    ran: list[object] = []
    monkeypatch.setattr(with_lock.subprocess, "run", lambda *a, **k: ran.append(a))

    with advisory_lock(get_engine(), NORMALIZE) as acquired:
        assert acquired
        result = with_lock.main(["normalize", "--", "bash", "export.sh"])

    assert (result, ran) == (1, [])
    assert "holds the normalize lock" in capsys.readouterr().err


def test_the_exit_code_is_the_commands(db_connection):
    command = [sys.executable, "-c", "raise SystemExit(3)"]

    assert with_lock.main(["normalize", "--", *command]) == 3


def test_a_lock_no_job_takes_is_refused():
    with pytest.raises(SystemExit):
        with_lock.main(["normalise", "--", "true"])
