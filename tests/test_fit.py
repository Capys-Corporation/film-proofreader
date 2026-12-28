"""The second listener: do these words fit this sound?"""

import numpy as np
from helpers import sound_of

from film_proofreader.fit import STEP, Sound, _pieces, features
from film_proofreader.text import number_words, said_aloud


def fits(sound, end, before, words, after):
    """How much worse than anything at all between the same neighbours."""
    return sound.score(f"{before} {words} {after}", 0, end) - sound.score(f"{before} * {after}", 0, end)


def test_the_right_words_fit_and_other_words_do_not():
    sound, end = sound_of("fresh lemonade on saturday")
    assert fits(sound, end, "fresh", "lemonade", "on saturday") > -1
    assert fits(sound, end, "fresh", "orangeade", "on saturday") < -8
    assert fits(sound, end, "fresh", "cold lemonade", "on saturday") < -8
    assert fits(sound, end, "fresh lemonade", "", "saturday") < -5  # "on" was said


def test_one_wrong_letter_that_changes_the_sound_costs_a_lot():
    sound, end = sound_of("only fifteen rand")
    assert fits(sound, end, "only", "fifteen", "rand") > -1
    assert fits(sound, end, "only", "fifty", "rand") < -5


def test_a_name_may_be_spelt_another_way_but_an_ordinary_word_may_not():
    sound, end = sound_of("kapis writes it")
    assert fits(sound, end, "", "~capys", "writes it") > -2
    assert fits(sound, end, "", "capys", "writes it") < -5
    assert fits(sound, end, "", "~copper", "writes it") < -5


def test_silent_letters_in_a_name_cost_little():
    sound, end = sound_of("the stock vil meets lerrato")
    assert fits(sound, end, "the", "~stokvel", "meets lerrato") > -4
    assert fits(sound, end, "the stock vil meets", "~lerato", "") > -1.5
    assert fits(sound, end, "the", "~stokkie", "meets lerrato") < -5


def test_an_h_that_makes_another_sound_is_not_silent():
    sound, end = sound_of("this is mahala chat today")
    assert fits(sound, end, "this is", "~mahalachat", "today") > -4
    assert fits(sound, end, "this is", "~mahala ~cat", "today") < -5
    sound, end = sound_of("this is mahala cat today")
    assert fits(sound, end, "this is", "~mahala ~chat", "today") < -5
    sound, end = sound_of("mister kumalo is here")
    assert fits(sound, end, "mister", "~khumalo", "is here") > -2


def test_a_neighbour_that_was_misheard_is_not_held_against_the_words():
    sound, end = sound_of("we play the tacks on friday")
    assert fits(sound, end, "we pay", "the", "tax on friday") > -1
    assert fits(sound, end, "we pay", "a", "tax on friday") < -4


def test_capitals_and_commas_make_no_difference():
    plain, end = sound_of("yes we do")
    marked, end_marked = sound_of("Yes, We do.")
    assert abs(plain.score("yes we do", 0, end) - marked.score("yes we do", 0, end_marked)) < 0.5


def test_the_best_path_is_the_best_of_all_paths():
    """Checked against every possible path of a tiny sound."""
    import itertools

    pieces = ["\u2581a", "b", "<blk>"]
    rows = np.log(np.random.default_rng(1).dirichlet(np.ones(3), size=5))
    sound = Sound(rows, pieces)

    def spelt(path):
        kept = [v for i, v in enumerate(path) if v != 2 and (i == 0 or v != path[i - 1])]
        return "".join(pieces[v] for v in kept).replace("\u2581", " ").strip()

    for text in ("a", "ab", "a a", "ab a", "a ab"):
        expected = max(sum(rows[t, v] for t, v in enumerate(path))
                       for path in itertools.product(range(3), repeat=5) if spelt(path) == text)
        assert abs(sound.score(text, 0, 5 * STEP) + np.log(sound.best).sum() - expected) < 1e-9
    assert sound.score("*", 0, 5 * STEP) == 0
    assert sound.score("* a *", 0, 5 * STEP) <= 0


def test_what_it_writes_down_by_itself():
    sound, end = sound_of("Too good, Mum.")
    said = sound.words()
    assert [w.text for w in said] == ["Too", "good,", "Mum."]
    assert 0 < said[0].start < said[0].end <= said[1].start < end


def test_long_sound_is_cut_where_it_is_quiet():
    sound = np.ones(100 * 1280)
    sound[25 * 1280:26 * 1280] = 0.0
    pieces = _pieces(sound, 30 * 1280, 1280)
    assert pieces[0] == (0, 25 * 1280) and pieces[-1][1] == sound.size
    assert all(b == c for (_, b), (c, _) in zip(pieces, pieces[1:]))


def test_silence_and_very_short_sound_do_not_break_it():
    assert features(np.zeros(100)).shape[1] == 80
    empty = Sound(np.zeros((0, 3)), ["\u2581a", "b", "<blk>"])
    assert empty.score("a", 0, 1) == -np.inf and empty.words() == []


def test_numbers_prices_and_addresses_are_said_in_words():
    assert number_words(4850) == "four thousand eight hundred and fifty"
    assert said_aloud(["Only", "R20."]) == ["only twenty rand"]
    assert "since twenty fourteen" in said_aloud(["since", "2014"])
    assert "lemon dot co dot z a" in said_aloud(["lemon.co.za"])
    assert said_aloud(["a", "QR", "code"])[0] == "a q r code"
    assert said_aloud(["Don\u2019t", "stop\u2014now!"]) == ["don't stop now"]
