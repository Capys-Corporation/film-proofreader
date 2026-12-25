# Changelog

## 0.1.0 (not yet released)

First version.

- File checks: every frame and all sound decoded, blank stretches, files that end early, picture and sound of different length.
- Spoken words against a plain-text script, with sound clips.
- Names and web addresses, spoken and on screen.
- On-screen words: misspellings, prices, captions, text shown too briefly.
- Terminal summary, self-contained HTML report and JSON.
- Command line, MCP server over stdio and a GitHub Action.
- Safety with files from strangers: nothing from a film can act as a terminal or runner command, only local film and sound formats are opened, a stopped run leaves no FFmpeg behind, and the default speech models are checked by fingerprint.
