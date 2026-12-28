"""The frames printed in the guide, the README and the examples are right."""

import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from pm5_csafe import Monitor
from pm5_csafe.error_codes import ERRORS, explain_error
from pm5_csafe.explain import explain, text
from pm5_csafe.fake import FakeLink, FakePm5
from pm5_csafe.frame import FrameError, decode

ROOT = Path(__file__).parents[2]
FILES = [
    *sorted((ROOT / "docs").glob("*.md")),
    *sorted(ROOT.glob("*.md")),
    *sorted((ROOT / "python").glob("*.md")),
    *sorted((ROOT / "examples").glob("*/*.ino")),
    *sorted((ROOT / "python" / "examples").glob("*.py")),
]
FRAME = re.compile(r"\bF[01](?: [0-9A-F]{2})+? F2\b")


def printed_frames() -> list[tuple[str, str]]:
    found = []
    for path in FILES:
        for line in path.read_text().splitlines():
            # A line that shows a wrong frame says so.
            if "wrong" not in line and "damaged" not in line:
                found += [(path.name, frame) for frame in FRAME.findall(line)]
    return found


def test_frames_are_found_everywhere() -> None:
    names = {name for name, _ in printed_frames()}
    assert {"README.md", "Reset.ino", "reset.py", "what-cost-us-time.md"} <= names


@pytest.mark.parametrize(("name", "frame"), sorted(set(printed_frames())))
def test_printed_frame_is_valid(name: str, frame: str) -> None:
    try:
        decode(bytes.fromhex(frame))
    except FrameError as error:
        pytest.fail(f"{name}: {frame}: {error}")


def test_relative_links_lead_somewhere() -> None:
    broken = []
    for path in (p for p in FILES if p.suffix == ".md"):
        for target in re.findall(r"\]\((?!https?:|#)([^)#]+)", path.read_text()):
            if not (path.parent / target).exists():
                broken.append(f"{path.name}: {target}")
    assert broken == []


@pytest.mark.parametrize("name", [p.name for p in FILES if p.suffix == ".py" and p.name[0] != "_"])
def test_example_runs_on_the_simulator(name: str) -> None:
    if name == "live_measurements.py":
        pytest.skip("needs a real monitor")
    script = ROOT / "python" / "examples" / name
    done = subprocess.run([sys.executable, script], capture_output=True, text=True)
    assert (done.returncode, done.stderr) == (0, "")
    header = script.read_text().split('"""')[1]
    first = next(iter(FRAME.findall(header)), "F1")
    assert first in done.stdout  # the header shows what really leaves


@pytest.mark.parametrize("name", ["README.md", "python/README.md", "docs/commands.md"])
def test_printed_measurements_are_the_real_output(name: str) -> None:
    pm = FakePm5()
    pm.row(seconds=125, metres=500)
    pm.session.calories, pm.heart_rate = 32, 142
    frames: list[bytes] = []
    link = FakeLink(pm, trace=lambda _, data: frames.append(data))
    result = Monitor(link).measurements()
    printed = " ".join((ROOT / name).read_text().split())
    assert str(result) in printed
    if name == "docs/commands.md":
        assert len(frames) == 2
        for frame in frames:
            assert frame.hex(" ").upper() in printed


def test_the_simulator_page_runs_and_prints_what_it_says(capsys: pytest.CaptureFixture[str]) -> None:
    blocks = re.findall(r"^```python\n(.*?)^```", (ROOT / "docs" / "simulator.md").read_text(), re.M | re.S)
    assert len(blocks) == 3
    names: dict[str, Any] = {}
    for block in blocks:
        exec(block, names)
    said = re.findall(r"^print\(.*\)\s+# (.*)$", blocks[0], re.M)
    assert capsys.readouterr().out.split() == said == ["240", "FINISHED"]
    assert names["WithBattery"]().process(bytes.fromhex("7E 01 97")) == bytes.fromhex("81 7E 03 97 01 50")


def test_asking_for_help_never_opens_bluetooth(tmp_path: Path) -> None:
    (tmp_path / "bleak.py").write_text('raise ImportError("no radio here")')
    script = ROOT / "python" / "examples" / "live_measurements.py"
    environment = {**os.environ, "PYTHONPATH": str(tmp_path)}
    done = subprocess.run([sys.executable, script, "--help"], capture_output=True, text=True, env=environment)
    assert (done.returncode, done.stderr) == (0, "")
    assert "Connect screen" in done.stdout


def test_check_monitor_never_mixes_the_routes() -> None:
    script = ROOT / "python" / "examples" / "check_monitor.py"
    for route, wrappers in (("public", {"1A"}), ("proprietary", {"76"})):
        done = subprocess.run([sys.executable, script, "--route", route], capture_output=True, text=True)
        assert (done.returncode, done.stderr) == (0, "")
        assert "REFUSED" not in done.stdout and "SILENCE" not in done.stdout
        sent = re.findall(r"^> F1 (.*) F2$", done.stdout, re.M)
        assert set(re.findall(r"\b(?:1A|76)\b", " ".join(sent))) == wrappers


def test_explain_accounts_for_every_byte() -> None:
    for frame, reply in [
        ("F1 76 07 01 01 01 13 02 01 01 61 F2", False),
        ("F0 FD 00 80 80 F2", False),
        ("F1 81 76 01 05 F3 03 F2", True),
        ("F1 81 1A 02 C9 00 50 F2", True),  # a read that returns zero bytes
    ]:
        raw = bytes.fromhex(frame)
        assert b"".join(data for data, _ in explain(raw, reply)) == raw
    assert "status: frame OK, state READY, bit 7 = 1" in text(bytes.fromhex("F1 81 81 F2"), reply=True)


def test_error_codes_are_ours_to_say() -> None:
    assert ERRORS[65] == "the split does not suit the workout"


def test_the_guide_and_the_program_list_the_same_errors() -> None:
    page = (ROOT / "docs/errors.md").read_text()
    rows = re.findall(r"^\| (\d+) \| ([^|]+) \|", page, re.MULTILINE)
    assert {int(number): meaning for number, meaning in rows} == ERRORS


def test_an_error_is_explained_as_the_screen_shows_it() -> None:
    assert explain_error("65-1000") == "65: the split does not suit the workout (on screen 1000)"
    assert explain_error("128") == "128: command that needs an authorisation"
    assert "appendix D" in explain_error("9999")
    for wrong in ("", "F1", "65-", "-65", "6²"):
        with pytest.raises(ValueError, match="not an error number"):
            explain_error(wrong)


@pytest.mark.parametrize(
    ("arguments", "code", "lines"),
    [
        (["--error"], 0, len(ERRORS)),
        (["--error", "64", "65-1000"], 0, 2),
        (["--error", "x"], 1, 0),
        ([], 2, 0),
    ],
)
def test_the_program_explains_errors(arguments: list[str], code: int, lines: int) -> None:
    run = subprocess.run(
        [sys.executable, "-m", "pm5_csafe", *arguments], capture_output=True, text=True, check=False
    )
    assert (run.returncode, len(run.stdout.splitlines())) == (code, lines)
    assert "Traceback" not in run.stderr
