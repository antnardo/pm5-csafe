import pytest

from pm5_csafe.frame import FrameAssembler, FrameError, chunks, decode, encode


def test_every_byte_survives_the_round_trip() -> None:
    for byte in range(256):
        for contents in (bytes((byte,)), bytes((0x21, byte, 0xF2))):
            assert decode(encode(contents)).contents == contents


def test_no_reserved_byte_travels_inside_a_frame() -> None:
    frame = encode(bytes(range(0xE8, 0x100)))
    assert not set(frame[1:-1]) & {0xF0, 0xF1, 0xF2}


def test_chunks_respect_the_limit_and_lose_nothing() -> None:
    frame = encode(bytes(range(60)))
    pieces = chunks(frame)
    assert [len(p) for p in pieces] == [20, 20, 20, 3]
    assert b"".join(pieces) == frame


def test_assembler_joins_pieces_cut_anywhere() -> None:
    frame = encode(bytes(range(40)))
    for cut in range(1, len(frame)):
        assembler = FrameAssembler()
        assert assembler.feed(frame[:cut]) == []
        assert assembler.feed(frame[cut:]) == [frame]


def test_a_frame_without_end_does_not_grow_for_ever() -> None:
    assembler = FrameAssembler()
    assert assembler.feed(b"\xf1" + bytes(5000) + b"\xf2") == []
    assert assembler.feed(encode(b"\x80")) == [encode(b"\x80")]
    assert assembler.truncated == 1


def test_error_says_what_is_wrong() -> None:
    with pytest.raises(FrameError) as caught:
        decode(bytes.fromhex("F1 81 80 F2"))
    assert caught.value.reason == "checksum"
