"""The checks in deploy.sh that run before any install, build or upload."""

import json
import os
import re
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).parents[2]
WRANGLER_CONFIG = REPO_ROOT / "frontend/web/wrangler.jsonc"


def run(*args: str, cwd: Path = REPO_ROOT) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(REPO_ROOT / "scripts/deploy.sh"), *args],
        cwd=cwd,
        env={"PATH": os.environ["PATH"], "HOME": os.environ.get("HOME", "/")},
        capture_output=True,
        text=True,
        check=False,
    )


def test_it_refuses_an_unknown_argument_before_installing():
    result = run("--force")
    assert result.returncode == 1
    assert "the only option is --dry-run" in result.stderr
    assert "Installing" not in result.stdout


def test_it_refuses_to_run_outside_the_repo_root(tmp_path: Path):
    result = run(cwd=tmp_path)
    assert result.returncode == 1
    assert "Run scripts/deploy.sh from the repo root." in result.stderr


def test_the_worker_serves_the_static_export_with_its_404_page():
    # JSONC allows comments and trailing commas, which json.loads does not.
    text = re.sub(r"^\s*//.*$", "", WRANGLER_CONFIG.read_text(), flags=re.M)
    config = json.loads(re.sub(r",(\s*[}\]])", r"\1", text))
    assert config["assets"] == {"directory": "./out", "not_found_handling": "404-page"}
    # A Worker script would bill each request, and the site has no server code.
    assert "main" not in config


def test_the_worker_is_reachable_on_its_custom_domain_only():
    text = re.sub(r"^\s*//.*$", "", WRANGLER_CONFIG.read_text(), flags=re.M)
    config = json.loads(re.sub(r",(\s*[}\]])", r"\1", text))
    assert config["workers_dev"] is False
    assert config["preview_urls"] is False
