"""The confirmation dialog must never splice message text into script source."""

import pytest

import scouts_cli.utils.safety as safety

HOSTILE = 'x" & (do shell script "id") & " $(Get-Process) `n ¬'


class FakeResult:
    returncode = 0
    stdout = "SEND-ABCD\n"


@pytest.fixture
def captured(monkeypatch):
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append((cmd, kwargs))
        return FakeResult()

    monkeypatch.setattr(safety.subprocess, "run", fake_run)
    return calls


def _script_and_data(cmd, kwargs):
    """Split a captured call into script source vs data channels."""
    if cmd[0] == "osascript":
        script = "\n".join(cmd[i + 1] for i, a in enumerate(cmd) if a == "-e")
        data = [a for i, a in enumerate(cmd)
                if a != "-e" and (i == 0 or cmd[i - 1] != "-e")]
        return script, " ".join(data)
    if cmd[0] == "powershell":
        script = cmd[-1]
        return script, " ".join((kwargs.get("env") or {}).values())
    raise AssertionError(f"unexpected command {cmd[0]}")


@pytest.mark.parametrize("platform", ["darwin", "win32"])
@pytest.mark.parametrize("field", ["title", "message"])
def test_untrusted_text_is_passed_as_data_not_code(captured, monkeypatch,
                                                   platform, field):
    monkeypatch.setattr(safety.sys, "platform", platform)
    args = {"title": "Confirm", "message": "Subject: hi", "code": "SEND-ABCD"}
    args[field] = HOSTILE
    answer = safety._show_gui_dialog(**args)

    assert answer == "SEND-ABCD"
    cmd, kwargs = captured[-1]
    script, data = _script_and_data(cmd, kwargs)
    assert HOSTILE not in script
    assert "do shell script" not in script
    assert HOSTILE in data
