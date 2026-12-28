"""Two listeners: a difference is reported only if neither finds the script's words."""

from helpers import sound_of, words

from film_proofreader.names import parse_names
from film_proofreader.script import parse_script
from film_proofreader.spoken import Comparison


def loud(script, first, second, names=""):
    sound, _ = sound_of(second)
    found = Comparison(parse_script(script), words(first), parse_names(names), sound=sound).findings()
    return [(f.id, f.evidence) for f in found if f.level != "note"]


def test_a_short_word_only_the_second_listener_heard_is_not_reported():
    assert loud("Not one crease in the whole letter.", "One crease in the whole letter.",
                "not one crease in the whole letter") == []


def test_a_word_the_first_listener_made_up_is_not_reported():
    assert loud("Page six is swimming. I am a photo.", "Page six is swimming. There. I am a photo.",
                "page six is swimming i am a photo") == []


def test_a_name_that_only_looks_different_is_not_reported():
    assert loud("Today Zivo sends the slip.", "Today Sivoh sends the slip.", "today zyvo sends the slip", "Zivo") == []


def test_a_name_written_as_several_words_by_both_is_not_reported():
    assert loud("A solo recorder. Amapiano, you are on air.", "A solo recorder. I'm a piano, you are on air.",
                "a solo recorder i'm a piano you are on air", "Amapiano") == []
    assert loud("A solo recorder. Amapiano, you are on air.", "A solo recorder. My violin, you are on air.",
                "a solo recorder my violin you are on air", "Amapiano")


def test_words_of_another_language_are_compared_by_sound():
    script = "Bring your team along. Ke a leboha, and thank you."
    assert loud(script, "Bring your team along. Kia lebokha, and thank you.",
                "bring your team along ki a lebuha and thank you") == []
    assert loud("The stokvel meets on Friday.", "The stock veil meets on Friday.", "the stokvil meets on friday") == []
    assert loud(script, "Bring your team along. Siyabonga, and thank you.", "bring your team along siyabonga and thank you")


def test_a_whole_line_only_the_second_listener_heard_is_not_reported():
    assert loud("We open at nine. Bring your own cup. We close at five.", "We open at nine. We close at five.",
                "we open at nine bring your own cup we close at five") == []


def test_a_difference_both_listeners_heard_is_reported():
    assert loud("We open at nine on Monday.", "We open at ten on Monday.", "we open at ten on monday")
    assert loud("Today Zivo sends the slip.", "Today Pablo sends the slip.", "today pablo sends the slip", "Zivo")
    assert loud("Not one crease in the letter.", "Crease in the letter.", "crease in the letter")
    assert loud("We open at nine.", "We always open at nine.", "we always open at nine")


def test_a_difference_the_second_listener_hears_as_something_else_again_is_reported():
    assert loud("We open at nine on Monday.", "We open at ten on Monday.", "we open at den on monday")


def test_extra_words_beside_a_word_said_twice_are_still_reported():
    found = loud("That was rude. Me? Monday! I am being renewed.",
                 "That was rude. Monday he said Monday. I am being renewed.",
                 "that was rude m monday he said monday i am being renewed")
    assert found and "he said" in found[0][1]


def test_an_extra_word_at_the_very_start_or_end_is_still_reported():
    assert loud("We open at nine.", "Well we open at nine.", "well we open at nine")
    assert loud("We open at nine.", "We open at nine tomorrow.", "we open at nine tomorrow")


def test_a_script_only_the_second_listener_could_follow_is_compared_with_its_words():
    whispered = "nobody move she is asleep when did she last eat ask mum"
    assert loud("Nobody move. She is asleep. When did she last eat? Ask Mum.", "you", whispered) == []
    found = loud("Nobody move. She is asleep. When did she last sleep? Ask Mum.", "you", whispered)
    assert [name for name, _ in found] == ["word-heard-differently"]


def test_without_a_second_listener_nothing_changes():
    found = Comparison(parse_script("Not one crease in the letter."), words("One crease in the letter."), []).findings()
    assert [f.level for f in found] == ["please-check"]


def test_a_question_is_narrowed_down_to_the_words_that_differ():
    found = loud("When they forget, tap Chase. Zivo writes a polite message.",
                 "When they forget, tap boats. Sivo writes a polite message.",
                 "when they forget tap boats zyvo writes a polite message", "Zivo")
    assert found == [("word-heard-differently", 'script: "Chase."; heard: "boats."')]


def test_wrong_and_hard_to_hear_are_told_apart():
    def finding(first, second):
        sound, _ = sound_of(second)
        script = parse_script("We open at nine on Monday.")
        return Comparison(script, words(first), [], sound=sound).findings()[0]

    both = finding("We open at eleven on Monday.", "we open at eleven on monday")
    assert "agree" in both.detail and "hard to hear" not in both.title
    apart = finding("We open at eleven on Monday.", "we open at gravel on monday")
    assert "hard to hear" in apart.title and "gravel" in apart.detail


def test_narrowing_never_hides_other_words_that_were_heard():
    found = loud("I cost four hundred cents. Any day now.", "I cost manager generator. Any day now.",
                 "i cost wrap cents any day now")
    assert len(found) == 1 and "generator" in found[0][1]


LONG = "We open at nine. Bring your own cup and a friend. The lemons are picked before sunrise. We close at five."
HEARD = "we open at nine bring your own cup and a friend the lemons are {} before sunrise we close at five"


def test_a_long_passage_the_first_listener_lost_is_taken_from_the_second():
    assert loud(LONG, "We open at nine. Head. We close at five.", HEARD.format("picked")) == []
    # one letter misheard inside it is still judged by itself, not together with the whole passage
    found = loud(LONG, "We open at nine. Head. We close at five.", HEARD.format("pickt"))
    assert [evidence for _, evidence in found] in ([], ['"picked" heard as "pickt" at 0:08.1'])


def test_a_real_difference_inside_such_a_passage_is_still_reported():
    found = loud(LONG, "We open at nine. Head. We close at five.", HEARD.format("bought long"))
    assert found and all("bought long" in evidence for _, evidence in found)
    found = loud(LONG, "We open at nine. Head. We close at five.", HEARD.replace("a friend", "a friend and a dog").format("picked"))
    assert found and "dog" in found[0][1]


def test_words_that_sound_the_same_without_an_r_at_the_end():
    script = "Was that a burp or a tuba? Tap it."
    assert loud(script, "Was that a burp or a cuber? Tap it.", "was that a burp or a tuber tap it") == []
    assert loud(script, "Was that a burp or a tuna? Tap it.", "was that a burp or a tuna tap it")


def test_sounds_that_are_not_words_are_only_noted():
    from film_proofreader.spoken import Comparison

    script = parse_script("Then Friday. Shhh! Is she hungry? Big company, hey. Fifty people.")
    sound, _ = sound_of("then friday is she hungry big company fifty people")
    found = Comparison(script, words("Then Friday. Is she hungry? Big company, fifty people."), [], sound=sound).findings()
    assert [(f.id, f.level) for f in found] == [("small-sounds", "note")] and "hey" in found[0].evidence
    # a word that carries meaning is not a small sound
    assert loud("Big company, no. Fifty people.", "Big company, fifty people.", "big company fifty people")


def test_a_word_the_first_listener_had_right_counts_when_the_second_takes_over():
    script = LONG.replace("We close at five.", "It costs fifty rand. We close at five.")
    second = HEARD.format("picked").replace("we close", "it costs fifty rent we close")
    assert loud(script, "We open at nine. Head rand. We close at five.", second) == []
    assert loud(script.replace("rand", "cents"), "We open at nine. Head rand. We close at five.", second)


def test_a_short_passage_is_taken_over_too():
    script = "Take us down. Ag, sorry man! I never got the invoice."
    assert loud(script, "Take us down. And I never got the invoice.",
                "take us down sorry man i never got the invoice") == []


def test_the_second_listener_alone_does_not_prove_that_the_end_is_cut_off():
    import numpy as np

    from film_proofreader.media import SAMPLE_RATE

    script = parse_script("Nobody move now. It thinks we are going to town.")
    sound, end = sound_of("nobody move now it thinks we are going to downwn", pause=0)
    noise = 0.3 * np.sin(np.arange(int(end * SAMPLE_RATE)) / 5.0)
    found = Comparison(script, words("Nobody move now."), [], noise, sound=sound).findings()
    assert "ending-cut-off" not in [f.id for f in found]


def test_an_afrikaans_place_name_is_compared_by_sound():
    script = "The Highveld. Five in the morning."
    assert loud(script, "The High Fields. Five in the morning.", "the hifeld five in the morning", "Highveld") == []
    assert loud(script, "The low field. Five in the morning.", "the lowfeld five in the morning", "Highveld")


def test_a_name_has_to_fit_better_than_an_ordinary_word():
    from film_proofreader import second

    assert second.ENOUGH_FOR_A_NAME < second.ENOUGH
    script = "Today Thandi sends the slip."
    assert loud(script, "Today Tandy sends the slip.", "today tandy sends the slip", "Thandi") == []
    assert loud(script.replace("Thandi", "Sandy"), "Today Thandi sends the slip.", "today thandy sends the slip", "Sandy")


def test_south_african_exclamations_are_only_noted():
    script = "I thought you did. Eish. Last fed two hours ago."
    assert loud(script, "I thought you did. Nice. Last fed two hours ago.", "i thought you did ace last fed two hours ago") == []
    assert loud("Ag, shame. One tap.", "Ugh, shame. One tap.", "ug shame one tap") == []


def test_two_spellings_of_one_word_are_no_difference():
    script = "Flip on airplane mode. Spelled wrong? Open the dialler."
    heard = "Flip on aeroplane mode. Spelt wrong? Open the dialer."
    assert Comparison(parse_script(script), words(heard), []).findings() == []


def test_a_film_only_the_second_listener_could_hear_is_still_compared():
    whispered = "nobody move she is asleep when did she last eat ask mum"
    script = parse_script("Nobody move. She is asleep. When did she last eat? Ask Mum.")
    sound, _ = sound_of(whispered)
    assert Comparison(script, [], [], sound=sound).findings() == []
    silence, _ = sound_of("")
    assert [f.id for f in Comparison(script, [], [], sound=silence).findings()] == ["no-speech-heard"]
