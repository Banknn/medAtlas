"""The chunker: pure, deterministic, and exact (ADR-0024, D3)."""

import random

from medatlas.search.service.chunker import split
from medatlas.search.type.chunking import CHUNK_VERSION, MAX_CHUNK_CHARS, Piece


def test_a_short_text_is_one_chunk() -> None:
    assert split("Chest pain, no fever.") == [Piece(0, 21)]


def test_a_text_of_only_whitespace_has_nothing_to_find() -> None:
    assert split(" \n\t  \n") == []
    assert split("") == []


def test_a_text_exactly_as_long_as_the_limit_is_one_chunk_and_one_more_is_two() -> None:
    assert split("a" * 20, limit=20) == [Piece(0, 20)]
    assert split("a" * 21, limit=20) == [Piece(0, 20), Piece(20, 21)]


def test_a_text_with_no_place_to_cut_is_cut_at_the_limit() -> None:
    assert split("x" * 50, limit=20) == [Piece(0, 20), Piece(20, 40), Piece(40, 50)]


def test_a_cut_prefers_a_line_break_then_a_sentence_end_then_a_space() -> None:
    # In each text the window is 40 characters and its last quarter starts at 30.
    line = "w" * 34 + "\n" + "v" * 20 + " " + "u" * 20
    assert split(line, limit=40)[0] == Piece(0, 35)  # after the line break
    sentence = "w" * 31 + ". " + "x" * 3 + " " + "v" * 20
    assert split(sentence, limit=40)[0] == Piece(0, 33)  # after the sentence end, not the space
    space = "w" * 36 + " " + "v" * 30
    assert split(space, limit=40)[0] == Piece(0, 37)  # after the space


def test_a_break_before_the_last_quarter_is_not_used() -> None:
    text = "w" * 5 + "\n" + "v" * 60
    assert split(text, limit=40)[0] == Piece(0, 40)


def test_the_pieces_are_the_text_in_order_with_nothing_lost() -> None:
    rng = random.Random(11)  # noqa: S311  (a fixed seed for a repeatable test, not security)
    alphabets = ["abc xyz. \n", "ก ข ค\n", "pain, fever. ", "ab"]
    for _ in range(300):
        alphabet = rng.choice(alphabets)
        text = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 400)))
        limit = rng.randint(5, 60)
        pieces = split(text, limit=limit)
        assert split(text, limit=limit) == pieces  # deterministic
        position = 0
        for piece in pieces:
            assert position <= piece.start < piece.end <= len(text)
            assert piece.end - piece.start <= limit
            assert text[piece.start : piece.end].strip(), "no piece is only whitespace"
            # what lies between two pieces (or before the first, after the last) is whitespace only
            assert not text[position : piece.start].strip()
            position = piece.end
        assert not text[position:].strip()


def test_characters_are_code_points_not_bytes() -> None:
    text = "café " * 10  # 50 characters, 60 bytes
    pieces = split(text, limit=20)
    assert pieces[0] == Piece(0, 20)
    assert "".join(text[p.start : p.end] for p in pieces) == text


def test_the_default_limit_is_the_one_the_table_and_the_version_assume() -> None:
    assert MAX_CHUNK_CHARS == 2000
    assert CHUNK_VERSION == "1"
    assert len(split("a" * 5000)) == 3


def test_a_known_text_makes_known_pieces() -> None:
    """A change to the break rules changes these ranges, and must come with a new CHUNK_VERSION."""
    sentence = "The note records chest pain on exertion. "  # 41 characters
    text = (sentence * 120).rstrip() + "\n" + "Plan: review in clinic. " * 40
    assert [(p.start, p.end) for p in split(text)] == [(0, 1968), (1968, 3936), (3936, 5880)]
