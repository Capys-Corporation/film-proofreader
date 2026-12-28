# film-proofreader

Watches and listens to a finished short film and tells you where it differs from its script.

It runs on an ordinary computer without a graphics card. It is free, uses no paid AI service, and sends us nothing.

![An example report: three things to fix in a made-up lemonade advert](docs/report.png)

## What it checks

| Check | Examples |
|---|---|
| Is the file whole? | frames or sound that will not decode, stretches of zero bytes, a file that ends early, picture and sound of different length |
| Do the spoken words match the script? | a line missing, added, changed or said twice, an ending cut off mid-word |
| Do names match your list? | a brand, person or web address where both speech models heard something else: a prompt to listen, not a check of how it was said |
| Are the words on screen right? | a misspelt name or title, a price that is not in the script, text gone too quickly to read |

Without a script it still checks the file, the names and the words on screen, and tells you what it could not check.

## Install

You need Python 3.10 or newer and [FFmpeg](https://ffmpeg.org/download.html) (both `ffmpeg` and `ffprobe` on your PATH).

```sh
git clone https://github.com/Capys-Corporation/film-proofreader
pip install ./film-proofreader
film-proofreader models      # downloads the two speech models once, about 590 MB
```

## Use it from the command line

```sh
film-proofreader check film.mp4 --script script.txt --names names.txt
```

It prints a short summary and writes `film-proof.html`, one file with the findings, cropped pictures and sound clips built in. Add `--json results.json` for machine-readable results.

| Option | Meaning |
|---|---|
| `--report PATH`, `--no-report` | where to write the HTML report |
| `--json PATH` | write JSON (`-` prints it) |
| `--fail-on please-check` | exit with 1 for anything that needs a look |
| `--model large-v3-turbo` | a bigger speech model (about 1.6 GB, slower; we have not measured it) |
| `--language af` | spoken language, or `auto`; only English has been measured, and the spelling check is English only |
| `--one-listener` | leave out the second speech model: quicker, but far more false alarms |
| `--no-speech`, `--no-screen` | skip a check |

Exit code: `0` nothing likely wrong, `1` something likely wrong, `2` it could not check.

### The script

Plain text, the words as they should be said.

```text
# Lines starting with # are ignored.
MUM: Put the kettle on. [directions in brackets are ignored]
Order today, only R20.
SCREEN: Free delivery this week
```

A subtitle file (`.srt` or `.vtt`) also works as the script.

Lines starting with `SCREEN:` are words that should appear in the picture. Numbers, prices, web addresses and British or American spelling are compared by meaning, so `R20` matches "twenty rand".

### The names file

One name per line. After a bar you can add other correct spellings (`also:`) and ways the name may be heard (`heard:`).

```text
Lemon Wagon | also: LemonWagon | heard: lemon waggon
lemonwagon.example
```

## Use it from an AI assistant (MCP)

```sh
pip install "./film-proofreader[mcp]"
```

Then add this to your assistant's MCP settings:

```json
{
  "mcpServers": {
    "film-proofreader": { "command": "film-proofreader", "args": ["mcp"] }
  }
}
```

Two tools: `check_film` (everything) and `check_file` (only whether the file is whole, which is quick). Answers are short, worst findings first, with the path of the full HTML report. A full check of a one-minute film takes a few minutes, so give the assistant's tool time limit room.

## Use it in GitHub Actions

```yaml
permissions:
  contents: read

jobs:
  proofread:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false
      - uses: Capys-Corporation/film-proofreader@v0.2.0
        with:
          film: advert/film.mp4
          script: advert/script.txt
          names: advert/names.txt
```

The action installs FFmpeg if it is missing, keeps the speech models between runs, writes a job summary and uploads the report. **The report holds pieces of the film's sound and picture and the words it heard. GitHub stores it, and in a public project other people can open it, so only check films there that you have the right to share.** Please do not attach reports that show people's faces, voices or private details.

The report is kept for 14 days; `artifact-name: ""` keeps nothing. The action needs a Linux runner and no secrets or write permissions. A complete workflow is in [examples/workflow.yml](examples/workflow.yml).

## Two listeners

One speech model alone gives many false alarms: it drops short words and writes names it never met as words it knows. So a difference is reported only when **two different speech models** both fail to find the script's words:

1. Whisper (`small.en`) writes down what it hears, and that is compared with the script.
2. Wherever that differs, a second, smaller model (NVIDIA Parakeet, 110 million weights) is asked. If it wrote down exactly the script's words there, or if the script's words explain the sound nearly as well as any other words could, the difference is dropped. Names and words from other languages are compared by sound, because no model knows how to spell them.

Where Whisper loses a whole passage and the second model does not, the second model's words are compared.

Neither model is ever told what the script says. The comparison comes afterwards, so they cannot "hear" words just because you expected them. When both hear the same unscripted words, the difference always stays in the report. When they hear two different things, the report says **hard to hear** instead of heard differently.

The second model only knows English. For other languages there is one listener, and more false alarms.

## What it judges, and what it only notes

Films are full of lettering that is not a caption: a page someone is holding, a shop sign, an app screen. The text reader often gets it wrong, so **spelling, names and prices are judged only on lettering that behaves like a caption or title**: large enough, level, staying in one place, read the same way for at least 0.6 seconds, not cut off by the edge and not one line of a full page. A subtitle shown over such a page is still judged, when the voice says it or when it sits where the other subtitles sit. All other lettering is counted and listed in one note, and under "not checked". A real spelling mistake there will not be reported as a finding.

**Too brief** means a caption or title shows for less time than reading it at 20 characters a second, or less than 0.8 seconds. A subtitle of words the voice is saying at that moment is never reported.

**Small speech differences** (one short common word, or words that sound alike) are gathered into one finding with a sound clip each. Names, numbers, prices, addresses and whole lines that are missing stay findings of their own. If very little of the script is heard at all, you get one finding saying so.

**Likely wrong** is kept for cases where little else could explain it: a damaged file, a run of words missing, added or changed where everything around it matches, or a misspelling one letter from your word in large, steady lettering.

## What the levels mean

| Level | Meaning | Typical cases |
|---|---|---|
| Likely wrong | fix it, or prove it is right | damaged file, a whole line missing or said twice, a clear misspelling of a name |
| Please check | listen or look | one or two words heard differently, any name or web address heard differently, unclear lettering |
| Note | worth knowing | names that matched, a word the dictionary does not know |

## Limits

Please read these before you trust it.

- **"No difference heard" never means "pronounced correctly".** Speech recognition can turn a badly said word into the right spelling, and names are compared by sound with some room to spare. Listen to names yourself.
- **A slip that sounds nearly like the right word can pass:** "on" for "in", "gold" for "goal", "Cappy" for "Capys" where the voice swallows the last letter. A name that differs from yours only in a vowel will usually pass.
- **It cannot hear a mistake that both speech models correct by themselves.** They sometimes write down the word that ought to be there.
- It does not check exclamations ("hey", "eish", "shhh"), a second price beside the price in your script, or amounts in a list on an app screen.
- It cannot tell strong accents and unclear speech from a wrong word. It then says "hard to hear", and you have to listen.
- Speech recognition is weaker on African accents than on American and British ones, and weaker still on names. Our figures come from adverts with made (synthetic) South African voices. We have no figures for real people talking.
- Singing, loud music and people talking over each other cause extra or missing words.
- Fancy, moving, small or low-contrast lettering is misread or not seen at all. Text on signs inside your footage is read too.
- Text on screen for less than about half a second may not be read at all.
- The spelling check is English only. It cannot see a wrong word that is spelt correctly ("form" for "from") unless your script has the line.
- It checks what was said and shown, not whether it is true.
- It does not measure loudness, flashing, black or frozen pictures or platform safe areas. Tools such as [prewatch](https://github.com/ArunSiddardha/prewatch) and [video-lint](https://github.com/tz1335/video-lint) do.
- It is made for short films. A long one will work but takes a long time.

Measured results, including what it missed, are in [docs/ACCURACY.md](docs/ACCURACY.md).

## What it found on our own adverts

On fifty finished films of our own version 0.2.0 gave 19 false alarms, about two for every five films; version 0.1.0 gave 119. On films that no rule had seen before it was between one in four films and one in each film. We judged by the pictures, the captions and what the speech models wrote down, not by ear.

Then we planted mistakes in 38 of them. It noticed 1187 of 1205 differences between script and speech (0.1.0: 1148), and 163 of 165 misspellings in captions and titles. It noticed only 9 of the 85 misspellings in lettering inside the scene, such as app screens, which it does not judge. Read [the figures](docs/ACCURACY.md) before you rely on it.

## Privacy

When you run it yourself, your film, script and names file stay on your computer. The tool makes no network requests while checking, with one exception: the first time, the speech models are downloaded, one from Hugging Face and one from GitHub. After `film-proofreader models` it works offline. The HTML report contains pieces of your sound and picture, so share it as carefully as the film.

### What is checked about the download

The two default models (`small.en` for English, `small` for other languages) are fetched over https from one fixed revision on Hugging Face. The second listener is one archive from a release of the [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) project on GitHub; only two named files are taken out of it. Each file must have the size and SHA-256 fingerprint written in [models.py](src/film_proofreader/models.py), or nothing is kept. Any other `--model` name is downloaded by faster-whisper, over https but without these two checks.

## Hostile files

A film, a script or a file name from a stranger is treated as data. Control and text-direction signs are removed from everything the tool prints, only local film and sound formats are opened (no playlists, no network addresses), and in GitHub Actions the check cannot issue runner commands. The video decoding itself is done by your FFmpeg, so keep it up to date.

## Developing

```sh
pip install -e ".[test]"
pytest                 # fast tests, no models
pytest -m models       # the real models on small films made by the tests
python scripts/measure_accuracy.py out/accuracy
```

## Licence

MIT, see [LICENSE](LICENSE). It depends on other people's work, listed in [THIRD-PARTY.md](THIRD-PARTY.md). FFmpeg is a separate program that you install yourself.

Questions: support@capyscorporation.co.za
