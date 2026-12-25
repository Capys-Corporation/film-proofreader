from film_proofreader.names import parse_names
from film_proofreader.script import parse_script


def test_script_keeps_spoken_words_and_screen_lines_apart():
    script = parse_script(
        "# Advert 3\n"
        "[a kitchen, morning]\n"
        "MUM: Put the kettle on. (laughs) Please!\n"
        "SCREEN: Free delivery this week\n"
        "Narrator: Order today.\n"
    )
    assert script.words == ["Put", "the", "kettle", "on.", "Please!", "Order", "today."]
    assert script.sentence == [0, 0, 0, 0, 1, 2, 2]
    assert script.screen_lines == ["Free delivery this week"]


def test_an_ordinary_colon_is_not_a_speaker():
    assert parse_script("Remember: bring a friend.").words[0] == "Remember:"


def test_a_subtitle_file_works_as_a_script():
    srt = (
        "1\n00:00:00,000 --> 00:00:03,118\nWe dug up your\nold diary.\n\n"
        "2\n00:00:03,130 --> 00:00:06,008\n[A skeleton wears a tie.]\n\n"
        "3\n00:00:06,020 --> 00:00:08,748\n<i>And your friend.</i>\n"
    )
    script = parse_script(srt)
    assert script.words == ["We", "dug", "up", "your", "old", "diary.", "And", "your", "friend."]
    vtt = "WEBVTT\n\n00:01.000 --> 00:02.000\nHello there.\n"
    assert parse_script(vtt).words == ["Hello", "there."]


def test_names_with_other_spellings_and_hearings():
    names = parse_names(
        "# brands\n"
        "Lemon Wagon | also: LemonWagon | heard: lemon waggon, lemon wagons\n"
        "lemonwagon.example\n"
        "\n"
    )
    assert [n.text for n in names] == ["Lemon Wagon", "lemonwagon.example"]
    assert names[0].also == ["LemonWagon"]
    assert names[0].heard == ["lemon waggon", "lemon wagons"]
    assert not names[0].address and names[1].address
    assert names[0].written_keys() == ["lemonwagon", "lemonwagon"]
    assert names[1].token_variants() == [["lemonwagon", "dot", "example"]]
