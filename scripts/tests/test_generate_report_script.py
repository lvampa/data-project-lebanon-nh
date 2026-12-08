"""How generate_report.sh finds the database. It runs from a copy, so no .env is read."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "generate_report.sh"


def run(root: Path, **env: str) -> subprocess.CompletedProcess[str]:
    scripts = root / "scripts"
    scripts.mkdir()
    shutil.copy(SCRIPT, scripts / SCRIPT.name)
    # `echo` stands in for report-gen, and prints the arguments it was given.
    clean = {"PATH": os.environ["PATH"], "REPORT_GEN_BIN": "/bin/echo", **env}
    return subprocess.run(
        ["bash", str(scripts / SCRIPT.name)],
        env=clean,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize("env", [{}, {"POSTGRES_PASSWORD": ""}], ids=["unset", "empty"])
def test_a_missing_password_stops_the_export(tmp_path, env):
    result = run(tmp_path, **env)

    assert result.returncode != 0
    assert "POSTGRES_PASSWORD is not set" in result.stderr
    assert "--output-dir" not in result.stdout


@pytest.mark.parametrize(
    "env",
    [{"POSTGRES_PASSWORD": "made-up"}, {"DATABASE_URL": "postgresql://u@h/d"}],
    ids=["password", "database_url"],
)
def test_the_export_runs_with_a_password_or_a_url(tmp_path, env):
    result = run(tmp_path, **env)

    assert result.returncode == 0
    assert "--output-dir" in result.stdout
