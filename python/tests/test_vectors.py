"""Both cores give the vectors, and agree with each other on random input."""

import random
import shutil
import subprocess
from pathlib import Path

import pytest

from computed import compute, vectors

ROOT = Path(__file__).parents[2]
SOURCES = [p for p in sorted((ROOT / "src").glob("*.cpp")) if p.stem != "Pm5Bluetooth"]
COMPILER = shutil.which("clang++") or shutil.which("g++")


@pytest.mark.parametrize(("kind", "text", "expected", "source"), vectors())
def test_python_core_gives_the_vector(kind: str, text: str, expected: str, source: str) -> None:
    assert compute(kind, text) == expected, source


@pytest.fixture(scope="session")
def cpp(tmp_path_factory: pytest.TempPathFactory):
    if COMPILER is None:
        pytest.skip("no C++ compiler")
    program = tmp_path_factory.mktemp("cpp") / "vectors"
    main = ROOT / "tests" / "host" / "vectors.cpp"
    options = ["-std=c++11", "-Wall", "-Wextra", "-Werror", "-fsanitize=address,undefined"]
    command = [COMPILER, *options, f"-I{ROOT / 'src'}", *map(str, SOURCES), str(main), "-o", str(program)]
    subprocess.run(command, check=True)

    def run(cases: list[tuple[str, str]]) -> list[str]:
        text = "".join(f"{kind}\t{given}\n" for kind, given in cases)
        done = subprocess.run([program], input=text, capture_output=True, text=True, check=True)
        return done.stdout.splitlines()

    return run


def test_cpp_core_gives_the_vectors(cpp) -> None:
    rows = vectors()
    results = cpp([(kind, text) for kind, text, _, _ in rows])
    wrong = [(row, got) for row, got in zip(rows, results, strict=True) if got != row[2]]
    assert wrong == []


def _random_cases(count: int) -> list[tuple[str, str]]:
    source = random.Random(5)
    reserved = [0xF0, 0xF1, 0xF2, 0xF3]
    codes = [0x05, 0x1A, 0x24, 0x76, 0x80, 0x81, 0x85, 0xA0, 0xA1, 0xA6, 0xC9, 0xD0, 0x01, 0x02, 0x03]

    def text(low: int, high: int, favourites: list[int]) -> str:
        size = source.randint(low, high)
        data = (
            source.choice(favourites) if source.random() < 0.6 else source.randrange(256) for _ in range(size)
        )
        return " ".join(f"{byte:02X}" for byte in data)

    def framed() -> str:
        """Mostly valid frames, sometimes damaged."""
        contents = " ".join(text(1, 20, reserved).split())
        frame = compute("encode", contents).split()
        if source.random() < 0.5:
            frame[source.randrange(len(frame))] = f"{source.randrange(256):02X}"
        return " ".join(frame)

    cases: list[tuple[str, str]] = []
    goals = ["time", "distance", "calories"]
    for _ in range(count):
        cases.append(("encode", text(1, 130, reserved)))
        cases.append(("encode_to", text(3, 60, reserved)))
        cases.append(("decode", framed()))
        cases.append(("assemble", f"{framed()} {framed()}"))
        cases.append(("reply", text(1, 40, codes)))
        cases.append(("measurements", "05 A1 03 " + text(3, 3, codes)))
        amount = source.choice([source.randrange(0, 1200), source.randrange(0, 70_000)])
        extra = source.choice([0, 0, source.randrange(0, 700)])
        for route in ("public", "fixed", "interval"):
            cases.append((route, f"{source.choice(goals)} {amount} {extra}"))
        many = (
            f"{source.choice(goals)} {source.randrange(100, 900)} {source.randrange(0, 595)}"
            for _ in range(9)
        )
        cases.append(("variable", ", ".join(many)))
    return cases


def test_both_cores_agree_on_random_input(cpp) -> None:
    cases = _random_cases(1500)
    expected = [compute(kind, text) for kind, text in cases]
    wrong = [
        (case, python, other)
        for case, python, other in zip(cases, expected, cpp(cases), strict=True)
        if python != other
    ]
    assert wrong[:3] == []
    # The input must reach both outcomes, or the agreement proves little.
    for kind in ("encode", "decode", "reply", "public", "fixed", "interval"):
        verdicts = {out.startswith("error") for (k, _), out in zip(cases, expected, strict=True) if k == kind}
        assert verdicts == {True, False}, kind
