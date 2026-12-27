"""The C++ programs of tests/host that need more than the vectors."""

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
HOST = ROOT / "tests" / "host"
COMPILER = shutil.which("clang++") or shutil.which("g++")


@pytest.mark.skipif(COMPILER is None, reason="no C++ compiler")
@pytest.mark.parametrize("name", ["bluetooth", "monitor"])
def test_host_program(name: str, tmp_path: Path) -> None:
    program = tmp_path / name
    options = ["-std=c++17", "-Wall", "-Wextra", "-Werror", "-fsanitize=address,undefined"]
    if name == "bluetooth":
        options += ["-DARDUINO=10800", f"-I{HOST / 'arduino'}"]
    sources = [*sorted((ROOT / "src").glob("*.cpp")), HOST / f"{name}.cpp"]
    subprocess.run([COMPILER, *options, f"-I{ROOT / 'src'}", *sources, "-o", program], check=True)
    done = subprocess.run([program], capture_output=True, text=True)
    assert done.stdout == "ok\n"
