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


LONG = (
    "Good morning from Lemon Wagon. We squeeze every glass while you wait. "
    "Bring the whole family on Saturday. A large cup is only R20. Lemon Wagon is open until "
    "sunset. Come and say hello."
)


def compare_with_second_listen(second, start, first="Good morning from Lemon Wagon."):
    """The first listen stops early; the second one hears the rest."""
    heard = words(first)
    audio = np.zeros(int(20 * SAMPLE_RATE), dtype=np.float32)
    calls = []

    def relisten(a, b):
        calls.append((a, b))
        return [w for w in words(second, start=start) if a <= w.start and w.end <= b]

    comparison = Comparison(parse_script(LONG), heard, NAMES, audio, relisten)
    return comparison, comparison.findings(), calls


REST = LONG.split("Wagon. ", 1)[1]


def test_a_second_listen_that_hears_everything_leaves_nothing_to_report():
    _, found, _ = compare_with_second_listen(REST, 2.5)
    assert problems(found) == []


def test_a_wrong_name_in_a_passage_heard_on_the_second_listen_is_reported():
    said = REST.replace("Lemon Wagon is open", "Orange Cart is open")
    _, found, _ = compare_with_second_listen(said, 2.5)
    assert problems(found) == [("name-heard-differently", "please-check")]
    assert "Orange Cart" in next(f for f in found if f.level != "note").evidence


def test_a_line_missing_from_a_passage_heard_on_the_second_listen_is_reported():
    said = REST.replace("A large cup is only R20. ", "")
    _, found, _ = compare_with_second_listen(said, 2.5)
    assert [i for i, _ in problems(found)] == ["words-missing"]
    evidence = next(f for f in found if f.id == "words-missing").evidence
    assert "A large cup is only R20." in evidence and "Saturday" not in evidence


def test_words_the_second_listen_invents_at_its_edges_are_not_reported():
    _, found, _ = compare_with_second_listen(REST + " Thanks for watching!", 2.5)
    assert problems(found) == []


def test_words_from_the_second_listen_are_kept_for_the_other_checks():
    comparison, _, calls = compare_with_second_listen(REST, 2.5)
    text = " ".join(w.text for w in comparison.heard)
    assert "squeeze every glass" in text and text.count("Lemon Wagon") == 2
    times = [w.start for w in comparison.heard]
    assert times == sorted(times)
    assert len(calls) < 6


def test_one_address_heard_badly_in_two_places_is_one_finding():
    script = parse_script("Start free at lemon.co.za.")
    names = parse_names("Lemon\nlemon.co.za\n")
    found = Comparison(script, words("Start free at Katmas dot co dot zed."), names).findings()
    asked = [f for f in found if f.level != "note"]
    assert [f.id for f in asked] == ["address-heard-differently"]
    assert "lemon.co.za" in asked[0].title and "Katmas" in asked[0].evidence
