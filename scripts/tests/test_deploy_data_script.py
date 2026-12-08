"""The credential checks in deploy-data.sh, which run before any export or upload."""

import os
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parents[2]
SCRIPT = "scripts/deploy-data.sh"


@pytest.fixture(autouse=True)
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    # The script runs from a copy of the repo root, so the operator's own .env cannot change
    # the result.
    scripts = tmp_path / "root" / "scripts"
    scripts.mkdir(parents=True)
    (scripts / "deploy-data.sh").write_text((REPO_ROOT / SCRIPT).read_text())
    (scripts / "generate_report.sh").touch()
    monkeypatch.chdir(tmp_path / "root")
    return tmp_path / "root"


def run(*args: str, **env: str) -> subprocess.CompletedProcess[str]:
    # A clean environment, so the caller's own R2 or AWS settings cannot change the result.
    clean = {"PATH": os.environ["PATH"], "HOME": os.environ.get("HOME", "/"), **env}
    return subprocess.run(
        ["bash", SCRIPT, *args],
        env=clean,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize(
    ("env", "message"),
    [
        ({}, "R2_BUCKET is not set"),
        ({"R2_BUCKET": "b"}, "set R2_ENDPOINT or CLOUDFLARE_ACCOUNT_ID"),
        (
            {"R2_BUCKET": "b", "CLOUDFLARE_ACCOUNT_ID": "a"},
            "set AWS_PROFILE, or both AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY",
        ),
        (
            {
                "R2_BUCKET": "b",
                "R2_ENDPOINT": "https://e.test",
                "AWS_ACCESS_KEY_ID": "k",
            },
            "set AWS_PROFILE, or both AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY",
        ),
        (
            {
                "R2_BUCKET": "b",
                "R2_ENDPOINT": "https://e.test",
                "AWS_SECRET_ACCESS_KEY": "s",
            },
            "set AWS_PROFILE, or both AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY",
        ),
    ],
)
def test_the_upload_stops_before_the_export_without_a_complete_setup(env, message):
    result = run(**env)
    assert result.returncode == 1
    assert message in result.stderr
    assert "Exporting" not in result.stdout


BUCKET = {"R2_BUCKET": "b", "R2_ENDPOINT": "https://e.test"}


@pytest.mark.parametrize(
    ("env", "message"),
    [
        (
            {
                **BUCKET,
                "AWS_PROFILE": "p",
                "AWS_ACCESS_KEY_ID": "k",
                "AWS_SECRET_ACCESS_KEY": "s",
            },
            "set AWS_PROFILE or the key pair, not both",
        ),
        (
            {**BUCKET, "AWS_ACCESS_KEY_ID": "None", "AWS_SECRET_ACCESS_KEY": "None"},
            "set AWS_PROFILE, or both",
        ),
        (
            {**BUCKET, "AWS_ACCESS_KEY_ID": "", "AWS_SECRET_ACCESS_KEY": ""},
            "set AWS_PROFILE, or both",
        ),
        (
            {"R2_BUCKET": "None", "R2_ENDPOINT": "https://e.test"},
            "R2_BUCKET is not set",
        ),
        (
            {"R2_BUCKET": "b", "R2_ENDPOINT": "None"},
            "set R2_ENDPOINT or CLOUDFLARE_ACCOUNT_ID",
        ),
        ({**BUCKET, "AWS_PROFILE": "None"}, "set AWS_PROFILE, or both"),
    ],
)
def test_a_missing_none_or_doubled_credential_is_refused(env, message):
    result = run(**env)
    assert result.returncode == 1
    assert message in result.stderr
    assert "Holding" not in result.stdout


def test_the_error_never_prints_a_credential():
    result = run(R2_BUCKET="b", AWS_SECRET_ACCESS_KEY="zz-secret-value")
    assert "zz-secret-value" not in result.stdout + result.stderr


def test_an_unknown_argument_is_refused():
    result = run("--nope")
    assert result.returncode == 1
    assert "unknown argument" in result.stderr


def stub(folder: Path, name: str, body: str) -> None:
    path = folder / name
    path.write_text(f"#!/bin/sh\n{body}\n")
    path.chmod(0o755)


def test_the_holds_export_and_checks_run_under_the_normalize_lock(tmp_path):
    stub(tmp_path, "uv", 'echo "uv $*"')

    result = run("--dry-run", PATH=f"{tmp_path}:{os.environ['PATH']}")

    assert result.returncode == 0
    assert [line for line in result.stdout.splitlines() if line.startswith("uv ")] == [
        "uv run --frozen with-lock normalize -- bash scripts/export-checked.sh"
    ]


def test_the_locked_script_holds_then_exports_then_checks():
    script = (REPO_ROOT / "scripts/export-checked.sh").read_text()
    commands = [
        line for line in script.splitlines() if line.startswith(("uv ", "bash "))
    ]

    assert commands == [
        "uv run --frozen privacy-holds mark",
        "bash scripts/generate_report.sh",
        "uv run --frozen check-export data/export",
    ]


def upload_target(root: Path, tmp_path: Path, **env: str) -> str:
    stubs = tmp_path / "bin"
    stubs.mkdir(exist_ok=True)
    stub(stubs, "uv", "true")
    stub(stubs, "aws", "true")

    result = run(PATH=f"{stubs}:{os.environ['PATH']}", **env)

    assert result.returncode == 0, result.stderr
    return next(line for line in result.stdout.splitlines() if "Syncing" in line)


def test_a_hand_run_reads_the_bucket_and_account_from_env_file(root, tmp_path):
    (root / ".env").write_text("R2_BUCKET=from-file\nCLOUDFLARE_ACCOUNT_ID=acct\n")

    target = upload_target(root, tmp_path, AWS_PROFILE="p")

    assert target == "→ Syncing to bucket from-file at acct.r2.cloudflarestorage.com..."


def test_a_value_in_the_environment_wins_over_env_file(root, tmp_path):
    (root / ".env").write_text("R2_BUCKET=from-file\nCLOUDFLARE_ACCOUNT_ID=acct\n")

    target = upload_target(root, tmp_path, AWS_PROFILE="p", R2_BUCKET="from-env")

    assert "bucket from-env at acct" in target


@pytest.mark.parametrize(
    "line",
    [
        "AWS_PROFILE=p",
        "export AWS_ACCESS_KEY_ID=k",
        "  AWS_SECRET_ACCESS_KEY=s",
    ],
)
@pytest.mark.parametrize("args", [(), ("--dry-run",)])
def test_an_aws_credential_in_env_file_stops_the_run(root, line, args):
    (root / ".env").write_text(f"R2_BUCKET=b\n{line}\n")

    result = run(*args, AWS_PROFILE="p")

    assert result.returncode == 1
    assert "keep AWS credentials out of .env" in result.stderr
    assert "Holding" not in result.stdout


def test_a_broken_env_file_reports_the_missing_value(root):
    (root / ".env").write_text("R2_BUCKET=b\nfalse\nnot a command here\n")

    result = run(AWS_PROFILE="p")

    assert result.returncode == 1
    assert "set R2_ENDPOINT or CLOUDFLARE_ACCOUNT_ID" in result.stderr
