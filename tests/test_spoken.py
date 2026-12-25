import numpy as np
from helpers import ids, words

from film_proofreader.media import SAMPLE_RATE
from film_proofreader.names import parse_names
from film_proofreader.script import parse_script
from film_proofreader.spoken import Comparison, cut_at_end, names_without_script

SCRIPT = (
    "Good morning from Lemon Wagon. We squeeze every glass while you wait. "
    "Bring the whole family on Saturday. A large cup is only R20."
)
NAMES = parse_names("Lemon Wagon\n")


def compare(heard, script=SCRIPT, names=NAMES, **kwargs):
    return Comparison(parse_script(script), words(heard, **kwargs), names).findings()


def problems(findings):
    return [(f.id, f.level) for f in findings if f.level != "note"]


def test_the_same_words_give_no_finding_but_a_note_about_names():
    found = compare(
        "Good morning from Lemon Wagon. We squeeze every glass while you wait. "
        "Bring the whole family on Saturday. A large cup is only twenty rand."
    )
    assert ids(found) == [("names-to-listen-to", "note")]


def test_a_missing_sentence_is_likely_wrong():
    found = compare(
        "Good morning from Lemon Wagon. We squeeze every glass while you wait. "
        "A large cup is only R20."
    )
    assert problems(found) == [("words-missing", "likely-wrong")]
    missing = next(f for f in found if f.id == "words-missing")
    assert "Bring the whole family" in missing.evidence


def test_a_missing_sentence_that_holds_a_name_is_still_likely_wrong():
    found = compare(SCRIPT.replace("Good morning from Lemon Wagon. ", ""))
    assert ("words-missing", "likely-wrong") in problems(found)


def test_one_changed_word_is_please_check():
    found = compare(SCRIPT.replace("Saturday", "Sunday"))
    assert problems(found) == [("word-heard-differently", "please-check")]


def test_a_name_heard_differently_is_never_likely_wrong():
    found = compare(SCRIPT.replace("Lemon Wagon", "Melon Dragon"))
    assert problems(found) == [("name-heard-differently", "please-check")]


def test_an_accepted_hearing_of_a_name_is_accepted():
    names = parse_names("Lemon Wagon | heard: Lemon Waggin\n")
    found = compare(SCRIPT.replace("Wagon", "Waggin"), names=names)
    assert problems(found) == []


def test_a_line_said_twice():
    found = compare(SCRIPT.replace("on Saturday.", "on Saturday. Bring the whole family on Saturday."))
    assert problems(found) == [("words-repeated", "likely-wrong")]


def test_a_whole_line_that_is_not_in_the_script():
    found = compare(SCRIPT + " Thank you so much for watching our little video.")
    assert problems(found) == [("words-added", "likely-wrong")]


def test_no_speech_at_all():
    assert ids(compare("")) == [("no-speech-heard", "likely-wrong")]


def test_a_second_listen_can_clear_a_missing_line():
    heard = words(
        "Good morning from Lemon Wagon. We squeeze every glass while you wait. A large cup is only R20."
    )
    script = parse_script(SCRIPT)
    again = lambda start, end: words("Bring the whole family on Saturday.")
    found = Comparison(script, heard, NAMES, relisten=again).findings()
    assert problems(found) == []


def _talking(seconds, cut):
    time = np.arange(int(seconds * SAMPLE_RATE)) / SAMPLE_RATE
    audio = (0.2 * np.sin(2 * np.pi * 180 * time)).astype(np.float32)
    if not cut:
        audio[-SAMPLE_RATE // 2:] = 0
    return audio


def test_cut_off_needs_speech_right_up_to_the_end():
    heard = words("one two three four five", step=0.6)  # ends at 2.94 s
    assert cut_at_end(_talking(3.0, cut=True), heard)
    assert not cut_at_end(_talking(3.6, cut=False), heard)


def test_missing_last_words_and_a_hard_stop_is_likely_wrong():
    heard = words("We close at", step=0.5)
    audio = _talking(1.5, cut=True)
    found = Comparison(parse_script("We close at five."), heard, [], audio).findings()
    assert ("ending-cut-off", "likely-wrong") in ids(found)


def test_names_are_checked_without_a_script():
    found = names_without_script(words("welcome to the lemon wagons stall for lemon juice"), NAMES)
    assert ids(found) == [("name-heard-differently", "please-check")]
    assert names_without_script(words("welcome to lemon wagon"), NAMES) == []
