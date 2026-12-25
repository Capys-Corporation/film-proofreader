# Changelog

## 0.1.0 (not yet released)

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
