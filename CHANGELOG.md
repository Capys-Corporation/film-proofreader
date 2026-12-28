# Changelog

## 0.2.0 (28 December 2026)

Far fewer false alarms. The figures are in [docs/ACCURACY.md](docs/ACCURACY.md).

- A second, different speech model (NVIDIA Parakeet, 110 million weights, English) settles the doubts of the first. A difference is reported only when both fail to find the script's words. The download grows by about 100 MB, a check by a few seconds. `--one-listener` leaves it out.
- Where Whisper loses whole passages, the second model's words are compared instead.
- Names, made-up words and words from other languages are compared by sound.
- "Hard to hear" is told apart from "heard differently".
- A question is narrowed down to the words that differ. A web address is one question, not two.
- Sounds such as "Shhh!", "hey" and "eish" are only noted. "Aeroplane" and "airplane", "spelt" and "spelled" are one word.
- On screen: no more false alarms for a word half covered by something, a heading of an app screen, the number of a step, a decorative star read as "+", a name read without the space beside it, a long number spread over two captions, "want a" read as one word, a line that a sheet slides over, text that can be read elsewhere in the film, a second price beside the one in the script, or a list of amounts in an app. "R 500,00" is read as R500.
- Long scripts are lined up several times faster, with the same result.

## 0.1.0 (25 December 2026)

First version.

- File checks: every frame and all sound decoded, blank stretches, files that end early, picture and sound of different length.
- Spoken words against a plain-text script, with sound clips.
- Names and web addresses, spoken and on screen.
- On-screen words: misspellings, prices, captions, text shown too briefly.
- Spelling, names, prices and reading time are judged only on lettering that behaves like a caption or title; other lettering is counted in one note.
- Where whole lines are not heard, the tool listens a second time and compares what it hears then.
- Small speech differences are grouped, one question per name, and "likely wrong" is kept for cases with little room for doubt.
- Terminal summary, self-contained HTML report and JSON.
- Command line, MCP server over stdio and a GitHub Action.
- Safety with files from strangers: nothing from a film can act as a terminal or runner command, only local film and sound formats are opened, a stopped run leaves no FFmpeg behind, and the default speech models are checked by fingerprint.
