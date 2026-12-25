import pytest

from film_proofreader.text import canon_list, edit_distance, is_address


@pytest.mark.parametrize("written, heard", [
    ("R20", "twenty rand"),
    ("R20", "20 rand"),
    ("R19.99", "nineteen rand ninety nine"),
    ("R1 500", "one thousand five hundred rand"),
    ("R1,500", "fifteen hundred rand"),
    ("R 20", "twenty rands"),
    ("$5", "five dollars"),
    ("2026", "twenty twenty six"),
    ("2026", "two thousand and twenty six"),
    ("150", "a hundred and fifty"),
    ("21st", "twenty first"),
    ("3 million", "three million"),
    ("R3 million", "three million rand"),
    ("2 hundred", "two hundred"),
    ("50%", "fifty per cent"),
    ("Don't stop", "do not stop"),
    ("It's here", "it is here"),
    ("colour", "color"),
    ("organise", "organize"),
    ("Favourite centre", "favorite center"),
    ("We travelled", "we traveled"),
    ("fish & chips", "fish and chips"),
    ("example.co.za", "example dot co dot za"),
    ("www.example.com/shop", "www dot example dot com slash shop"),
    ("hello@example.com", "hello at example dot com"),
    ("sign-up", "sign up"),
    ("Okay, um, go.", "ok go"),
    ("\u201cQuoted\u201d words!", "quoted words"),
])
def test_written_and_heard_forms_meet(written, heard):
    assert canon_list(written) == canon_list(heard)


@pytest.mark.parametrize("one, other", [
    ("R20", "R200"),
    ("fifteen", "fifty"),
    ("Monday", "Friday"),
    ("can", "cannot"),
])
def test_real_differences_stay_different(one, other):
    assert canon_list(one) != canon_list(other)


def test_separate_numbers_in_a_phone_number_join_up():
    assert canon_list("082 555 0100") == canon_list("oh eight two, five five five, oh one oh oh")


def test_oh_on_its_own_stays_a_word():
    assert canon_list("oh we are open") == ["oh", "we", "are", "open"]


def test_addresses_are_recognised():
    assert is_address("example.co.za")
    assert is_address("https://example.com/a")
    assert not is_address("e.g.")
    assert not is_address("Hello.")


def test_edit_distance_counts_a_swap_once():
    assert edit_distance("recieve", "receive") == 1
    assert edit_distance("abc", "abc") == 0


def test_an_address_heard_in_pieces_keeps_its_dots():
    assert canon_list("lemonwagon .co .za") == canon_list("lemonwagon dot co dot za")
    assert "dot" not in canon_list("well ...so it goes")


def test_hey_and_hay_sound_the_same():
    assert canon_list("hey") == canon_list("hay")
