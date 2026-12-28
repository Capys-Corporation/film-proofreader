from film_proofreader.align import align, differences


def groups(script, heard):
    s, h = script.split(), heard.split()
    return [(" ".join(s[g.i1:g.i2]), " ".join(h[g.j1:g.j2])) for g in differences(align(s, h), s, h)]


def test_same_words_have_no_differences():
    assert groups("the cat sat down", "the cat sat down") == []


def test_a_dropped_sentence_stays_in_one_piece():
    script = "we open at nine bring the whole family and the dog we close at five"
    heard = "we open at nine we close at five"
    assert groups(script, heard) == [("bring the whole family and the dog", "")]


def test_words_that_differ_only_in_spacing_match():
    assert groups("visit lemonwagon today", "visit lemon wagon today") == []
    assert groups("send an e mail now", "send an email now") == []
    assert groups("visit abcjuice today", "visit a b c juice today") == []


def test_one_swapped_word():
    assert groups("open every monday morning", "open every friday morning") == [("monday", "friday")]


def test_extra_words():
    assert groups("we are open", "we are now open") == [("", "now")]


def test_empty_sides():
    assert groups("", "hello") == [("", "hello")]
    assert groups("hello", "") == [("hello", "")]
    assert align([], []) == []


def test_a_narrow_band_gives_the_same_answer_as_the_whole_table():
    import random

    from film_proofreader.align import _align

    rnd = random.Random(7)
    some = "a the we open at nine lemon wagon lemonwagon on saturday every glass".split()
    for _ in range(25):
        script = [rnd.choice(some) for _ in range(rnd.randint(70, 110))]
        heard = [w for w in script if rnd.random() > 0.1]
        if rnd.random() < 0.5:  # a whole passage lost or added
            at = rnd.randint(0, len(heard) - 25)
            heard = heard[:at] + heard[at + 25:] if rnd.random() < 0.5 else heard[:at] + some * 2 + heard[at:]
        assert align(script, heard) == _align(script, heard, 1000)[1]
