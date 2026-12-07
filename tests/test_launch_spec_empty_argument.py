from __future__ import annotations

from pathlib import Path

import pytest

from applypilot.apply.agent_process import SubprocessLaunchSpec


def _spec(command: tuple[str, ...], tmp_path: Path) -> SubprocessLaunchSpec:
    return SubprocessLaunchSpec(
        run_id="turn", attempt_id="attempt", actor_id="actor", turn_id="turn",
        command=command, prompt="", cwd=tmp_path, env={},
        runtime_id="runtime", profile_id="profile",
    )


def test_empty_option_value_is_allowed(tmp_path: Path) -> None:
    assert _spec(("claude", "--tools", ""), tmp_path).command[-1] == ""


@pytest.mark.parametrize("command", [(), ("",), (" ", "--tools")])
def test_missing_executable_is_rejected(command: tuple[str, ...], tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="executable"):
        _spec(command, tmp_path)
