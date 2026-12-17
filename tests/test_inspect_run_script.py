"""replay/inspect/run.sh reads its arguments as its usage line says:
a harness checkout, an optional git ref, then options passed on to the
replay. Runs a copy of the script against a throwaway clone, with `uv`
and `sleep` replaced by stubs, so nothing is sent and no viewer is needed."""

import os
import shutil
import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "replay" / "inspect" / "run.sh"


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
    )


def _harness_clone(tmp_path: Path) -> Path:
    """A clone, so origin/main exists, holding one published run."""
    upstream = tmp_path / "upstream"
    (upstream / "runs" / "r1").mkdir(parents=True)
    (upstream / "runs" / "r1" / "inspect.eval").write_text("log")
    _git(upstream, "init", "-q", "-b", "main")
    _git(upstream, "add", "runs")
    _git(upstream, "commit", "-q", "-m", "one run")
    _git(tmp_path, "clone", "-q", str(upstream), "harness")
    return tmp_path / "harness"


def _run(tmp_path: Path, *args: str) -> tuple[subprocess.CompletedProcess[str], str]:
    """Runs a copy of run.sh in its own tree; returns the result and the
    uv calls it made."""
    script = tmp_path / "repo" / "replay" / "inspect" / "run.sh"
    script.parent.mkdir(parents=True)
    shutil.copy(SCRIPT, script)
    stubs = tmp_path / "bin"
    stubs.mkdir()
    calls = tmp_path / "uv-calls"
    (stubs / "uv").write_text(f'#!/bin/sh\necho "$*" >> "{calls}"\n')
    (stubs / "sleep").write_text("#!/bin/sh\n")
    for stub in stubs.iterdir():
        stub.chmod(0o755)
    env = {**os.environ, "PATH": f"{stubs}{os.pathsep}{os.environ['PATH']}"}
    result = subprocess.run(
        ["bash", str(script), *args], env=env, capture_output=True, text=True, check=False
    )
    return result, calls.read_text() if calls.exists() else ""


def test_an_option_without_a_ref_is_passed_on_not_read_as_the_ref(tmp_path: Path) -> None:
    harness = _harness_clone(tmp_path)
    result, calls = _run(tmp_path, str(harness), "--include-content")
    assert result.returncode == 0, result.stderr
    send = calls.splitlines()[0]
    assert send.endswith("--include-content")


def test_a_ref_before_the_options_is_used_as_the_ref(tmp_path: Path) -> None:
    harness = _harness_clone(tmp_path)
    result, calls = _run(tmp_path, str(harness), "main", "--include-content")
    assert result.returncode == 0, result.stderr
    assert "extracted 1 runs" in result.stdout
    assert calls.splitlines()[0].endswith("--include-content")
