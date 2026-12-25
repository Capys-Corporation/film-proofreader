"""Rules that keep the tool quiet on busy, finished films.

The scenes here are invented: a shopping list on a swinging clipboard, and
subtitles under a voice.
"""

from helpers import ids, on_screen, words

from film_proofreader import onscreen
from film_proofreader.names import parse_names
from film_proofreader.screen import Box, Merger
from film_proofreader.script import parse_script
from film_proofreader.spoken import Comparison, soften_by_captions

NAMES = parse_names("Lemon Wagon\nlemonwagon.example\n")
SCRIPT = parse_script("Fresh lemonade delivered on Saturday. Large cups cost R20.\n")


def loud(findings):
    return [(f.id, f.level) for f in findings if f.level != "note"]


def merged(readings, width=720, height=1280):
    """readings: a list of (time, [Box, ...])."""
    merger = Merger()
    for time, boxes in readings:
        merger.add(time, boxes, [b""] * len(boxes))
    return merger.texts(height, 0.2, width)


def box(text, x=100.0, y=600.0, height=60.0, angle=0.0, score=0.98, width=420.0):
    return Box(text, score, x, y, x + width, y + height, angle)


def test_lettering_on_a_swinging_clipboard_is_not_judged():
    readings = [(i * 0.4, [box("Lemon Wagom shoping list", x=100 + 35 * i, y=500 + 20 * i)])
                for i in range(5)]
    found = onscreen.check(merged(readings), SCRIPT, NAMES)
    assert ids(found) == [("lettering-not-judged", "note")]
    assert "1 piece" in found[0].detail and "0:00" in found[0].detail


def test_tilted_lettering_is_not_judged():
    readings = [(i * 0.4, [box("Fresh lemonade delivred", angle=9.0)]) for i in range(5)]
    assert ids(onscreen.check(merged(readings), SCRIPT, NAMES)) == [("lettering-not-judged", "note")]


def test_a_reading_that_keeps_changing_is_not_judged():
    seen = ["Fresh lemonade delivred", "Fresh lemonade deliverd", "Fresh lemonade dehvered",
            "Fresh lemonade delivored", "Fresh lemonade delirered"]
    readings = [(i * 0.4, [box(text)]) for i, text in enumerate(seen)]
    assert loud(onscreen.check(merged(readings), SCRIPT, NAMES)) == []


def test_a_title_that_stays_put_is_judged():
    readings = [(i * 0.4, [box("Fresh lemonade delivred")]) for i in range(5)]
    assert loud(onscreen.check(merged(readings), SCRIPT, NAMES)) == [
        ("screen-word-differs-from-script", "likely-wrong")]


def test_a_title_shown_only_a_moment_is_never_likely_wrong():
    readings = [(i * 0.2, [box("Fresh lemonade delivred")]) for i in range(4)]
    assert all(level != "likely-wrong" for _, level in loud(onscreen.check(merged(readings), SCRIPT, NAMES)))


def test_a_name_and_a_price_on_scene_lettering_are_only_noted():
    readings = [(i * 0.4, [box("Lemon Wagom R28", x=100 + 40 * i, angle=7.0)]) for i in range(5)]
    found = onscreen.check(merged(readings), SCRIPT, NAMES)
    assert ids(found) == [("lettering-not-judged", "note")]
    assert "Wagom" in found[0].evidence


def test_a_subtitle_the_voice_is_saying_is_never_too_brief():
    caption = on_screen("That is not my umbrella.", start=2.0, end=2.7)
    said = words("That's not my umbrella.", start=1.9)
    assert onscreen.check([caption], None, [], said) == []


def test_brief_text_is_judged_at_twenty_characters_a_second():
    short = on_screen("Open all week", start=2.0, end=3.0)
    long = on_screen("Offer ends on the last Friday of the month", start=5.0, end=6.0)
    found = onscreen.check([short, long], None, [])
    assert [f.id for f in found] == ["text-too-brief"] and "Friday" in found[0].evidence


def test_a_bar_read_as_a_letter_is_not_a_misspelling():
    assert loud(onscreen.check([on_screen("ldelivered on Saturdayl")], SCRIPT, NAMES)) == []


def test_a_caption_that_matches_the_voice_is_not_held_against_an_old_script():
    caption = on_screen("Fresh lemonade delivered on Sunday", start=1.0, end=3.0)
    said = words("Fresh lemonade delivered on Sunday.", start=1.0)
    assert loud(onscreen.check([caption], SCRIPT, NAMES, said)) == []


def test_a_capital_word_inside_a_title_is_taken_for_a_name():
    found = onscreen.check([on_screen("Zanele Glow Studio")], SCRIPT, NAMES)
    assert loud(found) == []


HEARD_SCRIPT = (
    "Not one crease in this whole letter. Do they know the way home? "
    "She could have come in Afrikaans. We open at nine."
)


def compare(heard, script=HEARD_SCRIPT, names=()):
    return Comparison(parse_script(script), words(heard), list(names)).findings()


def test_single_short_words_are_one_finding_together():
    found = compare("One crease in this whole letter. Do you know the way home? "
                    "She could have come in Africans. We open at nine.")
    assert loud(found) == [("small-speech-differences", "please-check")]
    text = found[0].evidence
    assert "Not" in text and "you" in text and "Africans" in text


def test_not_lost_with_other_words_stays_its_own_finding():
    found = compare("crease in this whole letter. Do they know the way home? "
                    "She could have come in Afrikaans. We open at nine.")
    assert ("words-missing", "please-check") in loud(found)


def test_a_script_the_sound_does_not_follow_gives_one_finding():
    found = compare("Gossip travels round the whole street and nobody can keep a secret here")
    assert loud(found) == [("sound-does-not-follow-script", "please-check")]
    assert "SCREEN:" in found[0].detail + found[0].howToFix


def test_lost_words_the_captions_show_are_only_please_check():
    found = compare("Not one crease in this whole letter. We open at nine.")
    missing = next(f for f in found if f.id == "words-missing")
    assert missing.level == "likely-wrong"
    captions = [on_screen("Do they know the way home?", start=missing.start, end=missing.start + 2)]
    soften_by_captions(found, captions)
    assert missing.level == "please-check" and "caption" in missing.detail


def test_lost_words_in_a_muddled_stretch_are_only_please_check():
    found = compare("Not one kettle in his holy ladder. We open at noon sharp today ok.")
    assert all(level != "likely-wrong" for _, level in loud(found))


def test_a_line_read_while_it_slides_in_is_not_called_brief():
    part = on_screen("cor forgotten things", start=1.0, end=1.2, y=900)
    full = on_screen("A group for forgotten things", start=1.8, end=5.0, y=700)
    assert loud(onscreen.check([part, full], None, [])) == []


def test_one_name_heard_differently_again_and_again_is_one_finding():
    script = "Zivo sends the slip. Zivo keeps the list. Zivo does the sums for you."
    heard = "Sivo sends the slip. Sivo keeps the list. Sivo does the sums for you."
    found = compare(heard, script=script, names=parse_names("Zivo\n"))
    assert loud(found) == [("name-heard-differently", "please-check")]
    assert "3 times" in found[0].detail


def test_codes_and_web_paths_on_screen_are_not_spelling():
    shown = on_screen("https://lemonwagon.example/bill/086b6c85b708c3efad758")
    assert loud(onscreen.check([shown], SCRIPT, NAMES)) == []


def test_two_short_words_that_are_nearly_the_same_are_small():
    found = compare("We pay the text on the last day of the month.",
                    script="We pay the tax on the last day of the month.")
    assert loud(found) == [("small-speech-differences", "please-check")]


def test_a_wide_title_that_nearly_fills_the_picture_is_not_cut_off():
    readings = [(i * 0.4, [Box("lemonwagon.exampel", 0.98, 1.0, 1059.0, 717.0, 1146.0)])
                for i in range(5)]
    found = onscreen.check(merged(readings), SCRIPT, NAMES)
    assert loud(found) == [("address-misspelt-on-screen", "likely-wrong")]


def test_a_repeated_line_next_to_a_misheard_word_is_still_a_repeat():
    script = ("Lemons are picked before sunrise each day. We check the cups and the cart "
              "before we open.")
    heard = ("Lemons are picked before sunrise each day. Lemons are picked before sunrise "
             "each day. Reject the cups and the cart before we open.")
    assert "words-repeated" in [name for name, _ in loud(compare(heard, script=script))]
