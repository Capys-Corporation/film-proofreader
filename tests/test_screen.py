from helpers import ids, on_screen

from film_proofreader import onscreen
from film_proofreader.names import parse_names
from film_proofreader.screen import Box, Merger, consensus
from film_proofreader.script import parse_script
from film_proofreader.spelling import is_run_together, is_word, suggestion

NAMES = parse_names("Lemon Wagon | also: LemonWagon\nlemonwagon.example\n")
SCRIPT = parse_script("Fresh lemonade delivered on Saturday. Large cups cost R20.\n")


def box(text, score=0.97, y=100.0):
    return Box(text, score, 50.0, y, 400.0, y + 50.0)


def test_the_most_common_reading_wins():
    readings = [box("Free delivery"), box("Free delivery"), box("Free delivry", 0.8)]
    text, score, agreement = consensus(readings)
    assert text == "Free delivery"
    assert score == 0.97
    assert round(agreement, 2) == 0.67


def test_the_same_text_over_several_frames_is_one_text():
    merger = Merger()
    for i in range(4):
        merger.add(i * 0.4, [box("Open daily"), box("Lemon Wagon", y=300)], [b"a", b"b"])
    merger.add(1.6, [box("Lemon Wagon", y=300)], [b"c"])
    texts = merger.texts(frame_height=1000, step=0.2)
    assert [t.text for t in texts] == ["Open daily", "Lemon Wagon"]
    daily, name = texts
    assert daily.start == 0 and 1.2 < daily.end < 1.6
    assert name.end > daily.end and name.readings == 5


def test_text_that_types_itself_on_is_one_text():
    merger = Merger()
    for i, shown in enumerate(["Fre", "Free del", "Free delivery", "Free delivery", "Free delivery"]):
        merger.add(i * 0.4, [Box(shown, 0.95, 50, 100, 50 + 28 * len(shown), 150)], [b""])
    assert [t.text for t in merger.texts(1000, 0.2)] == ["Free delivery"]


def test_dictionary():
    assert all(is_word(w) for w in ["colour", "color", "Saturday's", "braai", "don't", "sign-up"])
    assert not is_word("delivry")
    assert suggestion("recieve") == "receive"
    assert is_run_together("freedelivery")
    assert not is_run_together("delivry")


def check(*texts, script=SCRIPT, names=NAMES):
    return onscreen.check(list(texts), script, names)


def test_correct_text_is_left_alone():
    found = check(
        on_screen("Lemon Wagon"), on_screen("Fresh lemonade delivered", y=200),
        on_screen("LARGE CUPS R20", y=300), on_screen("www.lemonwagon.example", y=400),
    )
    assert found == []


def test_a_misspelt_name_is_likely_wrong_when_read_steadily():
    assert ids(check(on_screen("Lemon Wagom"))) == [("name-misspelt-on-screen", "likely-wrong")]


def test_an_unsteady_reading_of_a_name_is_only_noted():
    found = check(on_screen("Lemon Wagom", score=0.75, readings=1, end=1.4))
    assert ids(found) == [("lettering-not-judged", "note")]
    assert "Wagom" in found[0].evidence


def test_look_alike_characters_are_not_a_fault():
    assert check(on_screen("Lernon Wagon"), on_screen("Lemon Wag0n", y=200)) == []


def test_a_misspelt_web_address():
    found = check(on_screen("lemonwagan.example"))
    assert ids(found) == [("address-misspelt-on-screen", "likely-wrong")]


def test_a_misspelt_word_from_the_script():
    found = check(on_screen("Fresh lemonade delivred"))
    assert ids(found) == [("screen-word-differs-from-script", "likely-wrong")]
    assert "delivered" in found[0].evidence


def test_a_misspelt_word_without_a_script():
    found = check(on_screen("Please recieve our thanks"), script=None, names=[])
    assert ids(found) == [("possible-misspelling", "please-check")]


def test_a_price_that_the_script_does_not_have():
    assert ids(check(on_screen("Large cups R25"))) == [("price-not-in-script", "please-check")]


def test_a_caption_that_disagrees_with_the_voice():
    found = check(on_screen("Fresh lemonade delivered on Sunday"))
    assert ids(found) == [("screen-text-differs-from-script", "please-check")]


def test_a_line_the_script_asks_for():
    script = parse_script("Hello.\nSCREEN: Open every weekend\n")
    assert check(on_screen("Open every weekend"), script=script) == []
    assert ids(check(on_screen("Come and visit"), script=script)) == [("screen-text-missing", "please-check")]


def test_text_that_flashes_past():
    found = check(on_screen("Offer ends this Friday", start=2.0, end=2.4, readings=1), script=None)
    assert ids(found) == [("text-too-brief", "please-check")]
    assert check(on_screen("Offer ends this Friday", start=2.0, end=4.0), script=None) == []


def test_the_same_slip_is_reported_once():
    found = check(on_screen("Lemon Wagom"), on_screen("Lemon Wagom", start=6.0, end=8.0))
    assert len(found) == 1


def test_a_misspelt_line_the_script_asks_for_is_reported_once():
    script = parse_script("Hello.\nSCREEN: Fresh juice every morning\n")
    found = check(on_screen("Fresh juice every mroning"), script=script)
    assert [f.id for f in found] == ["screen-word-differs-from-script"]


def page_of_text(merger, headline=True):
    boxes = [box(f"line number {n} of a printed page", y=60.0 * n) for n in range(10)]
    boxes = [Box(b.text, b.score, b.x1, b.y1, b.x2, b.y1 + 30) for b in boxes]
    if headline:
        boxes.append(Box("Large caption", 0.98, 50, 900, 600, 990))
    merger.add(0.0, boxes, [b""] * len(boxes))


def test_the_lines_of_a_printed_page_are_marked_as_background():
    merger = Merger()
    page_of_text(merger)
    texts = merger.texts(frame_height=1000, step=0.2, frame_width=720)
    marked = {t.text: t.background for t in texts}
    assert marked.pop("Large caption") is False
    assert marked and all(marked.values())


def test_a_few_lines_are_not_a_page():
    merger = Merger()
    merger.add(0.0, [box("Open daily"), box("Lemon Wagon", y=300)], [b"", b""])
    assert not any(t.background for t in merger.texts(1000, 0.2, frame_width=720))


def test_text_touching_the_edge_is_marked_as_cut():
    merger = Merger()
    merger.add(0.0, [Box("out me", 0.97, 0.0, 100, 300, 150), Box("this docume", 0.97, 400, 300, 720, 350)],
               [b"", b""])
    first, second = merger.texts(1000, 0.2, frame_width=720)
    assert (first.cut_left, first.cut_right) == (True, False)
    assert (second.cut_left, second.cut_right) == (False, True)


def test_odd_words_on_a_printed_page_become_one_note():
    texts = [on_screen("Fresh lemonade delivred", y=100), on_screen("on Saturdy morning", y=200)]
    for text in texts:
        text.background = True
    found = check(*texts)
    assert ids(found) == [("lettering-not-judged", "note")]
    assert "delivred" in found[0].evidence and "Saturdy" in found[0].evidence


def test_a_name_on_a_printed_page_is_only_noted():
    text = on_screen("Lemon Wagom")
    text.background = True
    assert ids(check(text)) == [("lettering-not-judged", "note")]


def test_a_word_cut_by_the_edge_is_not_a_misspelling():
    text = on_screen("elivered on Saturd")
    text.cut_left = text.cut_right = True
    assert ids(check(text)) == [("lettering-not-judged", "note")]


def test_brief_text_that_the_voice_is_saying_is_left_alone():
    caption = on_screen("Fresh lemonade delivered on", start=2.0, end=2.4)
    assert [f for f in check(caption) if f.level != "note"] == []
    page = on_screen("Offer ends this Friday", start=2.0, end=2.4)
    page.background = True
    assert [f for f in check(page, script=None) if f.level != "note"] == []


# subtitles that show over a page, a sign or an app screen


def over_a_page(text, **kwargs):
    shown = on_screen(text, **kwargs)
    shown.background = True
    return shown


def test_a_misspelt_subtitle_over_a_page_is_judged_when_the_voice_says_it():
    from helpers import words

    subtitle = over_a_page("Fresh lemonade delivred on Saturday", start=2.0, end=4.0)
    heard = words("Fresh lemonade delivered on Saturday.", start=2.0)
    found = onscreen.check([subtitle], SCRIPT, NAMES, heard)
    assert "screen-word-differs-from-script" in [f.id for f in found]


def test_a_misspelt_subtitle_over_a_page_is_judged_when_it_sits_where_the_subtitles_sit():
    clean = [on_screen(t, start=s, end=s + 2) for s, t in
             ((0, "Fresh lemonade"), (3, "Large cups"), (6, "Open on Sunday"))]
    subtitle = over_a_page("delivred cold", start=9.0, end=11.0)
    found = check(*clean, subtitle)
    assert "screen-word-differs-from-script" in [f.id for f in found]


def test_a_line_of_a_page_elsewhere_in_the_picture_is_still_only_noted():
    clean = [on_screen(t, start=s, end=s + 2) for s, t in
             ((0, "Fresh lemonade"), (3, "Large cups"), (6, "Open on Sunday"))]
    line = over_a_page("delivred cold", start=9.0, end=11.0, y=500)
    assert ids(check(*clean, line)) == [("lettering-not-judged", "note")]


def test_lines_of_one_page_shown_together_do_not_make_each_other_subtitles():
    lines = [over_a_page(t, y=100.0) for t in ("delivred cold", "Large cups", "Open", "Sunday")]
    assert ids(check(*lines)) == [("lettering-not-judged", "note")]
