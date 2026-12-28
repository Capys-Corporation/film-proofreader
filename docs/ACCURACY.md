# How accurate it is

Read this before you trust a clean result. Expect some false alarms, and do not expect it to catch everything.

These are the figures of version 0.2.0, next to those of 0.1.0 on the same films.

## False alarms on finished adverts of our own

Fifty finished films of ours, 12 seconds to 3 and a half minutes long, each checked against the script it was made from or its caption file, with a names list, the default English models and no accent setting. The voices are synthetic South African voices in several accents, some of them whispered, over music, with names and some words in South African languages. Seven of the films have no spoken script, only lines that should be on screen.

**How we judged:** by the script, the captions in the picture and what both speech models wrote down. **Nobody listened to the sound clips.** A finding counts as a false alarm unless something in it is a real difference between film and script. "Reported" is likely wrong and please check together.

### On films no rule had seen

This is the fair test. Three times we chose a set of films, fixed the rules, and then ran the set for the first time.

| Set, at its first run | Films | False alarms, 0.1.0 | False alarms, new rules | For each film |
|---|---|---|---|---|
| 2 | 11 | 38 | 14 | 3.5 to 1.3 |
| 3 | 18 | 42 | 21 | 2.3 to 1.2 |
| 4 | 13 | 13 | 3 | 1.0 to 0.2 |

After sets 2 and 3 we looked for the causes, repaired those that were general, and chose the next set. Set 4 was run with the final rules; it was also an easier set, as the old version shows. So **expect between one false alarm in four films and one in each film**, more with an unusual style of lettering or an accent that ours do not have.

A fourteenth film chosen for set 4, a tutorial of 4 and a half minutes, was only checked for its speech, because reading its picture took too long on a busy computer. It is not in the tables: 6 notes with 0.1.0, 1 with 0.2.0.

### On all of them, with the final version

| Set | Films | Reported, 0.1.0 | False, 0.1.0 | Reported, 0.2.0 | False, 0.2.0 | False for each film |
|---|---|---|---|---|---|---|
| 1 | 8 | 31 | 26 | 10 | 5 | 3.3 to 0.6 |
| 2 | 11 | 38 | 38 | 4 | 4 | 3.5 to 0.4 |
| 3 | 18 | 47 | 42 | 12 | 7 | 2.3 to 0.4 |
| 4 | 13 | 14 | 13 | 4 | 3 | 1.0 to 0.2 |
| **All** | **50** | **130** | **119** | **30** | **19** | **2.4 to 0.4** |

Sets 1 to 3 were used to find causes, so their last column is better than you should expect.

**The real differences** (five in set 1, five in set 3, one in set 4) are all still reported: lines said differently or added, three "scripts" that are captions over music nobody speaks, and web addresses that a caption file lists but nobody says.

**What the false alarms were:** mostly words that Whisper dropped or swapped and the second model did hear, and names or South African words that a model spells its own way. The rest was lettering: words read together, a line half covered, headings and lists of an app compared with the script, a star read as "+".

**What is left:** words that neither model could make out ("Haffa" for "half past", "lock in" for "login"), a few names, and a greeting in Sesotho.

## Mistakes planted in those films

One mistake at a time, chosen by a program, in 38 films: those with a spoken script, without our two longest tutorials.

- **Speech:** the *script* was changed, not the film. The tool sees the same thing either way: film and script disagree.
- **Lettering:** two neighbouring letters were swapped (in one word, a letter was changed) in what the text reader had read, in every frame that showed the word. So this tests the rules, not the text reader.

| Planted mistake | Tried | Missed by 0.1.0 | Missed by 0.2.0 |
|---|---|---|---|
| A sentence in the script that the film never says | 201 | 6 | 0 |
| A line in the film that is not in the script | 173 | 11 | 2 |
| One word in the film that is not in the script | 167 | 18 | 11 |
| One word changed to a quite different one | 265 | 8 | 0 |
| One word changed to one that sounds close ("feed" to "seed") | 236 | 6 | 3 |
| A number, price or time changed ("fifteen" to "fifty") | 64 | 4 | 0 |
| A day or date changed | 18 | 3 | 0 |
| Another name, often one that sounds close ("Gavin" to "Kevin") | 30 | 1 | 2 |
| A web address changed | 51 | 0 | 0 |
| **All speech** | **1205** | **57** | **18** |
| Two letters swapped in a caption or title | 165 | 2 | 2 |
| Two letters swapped in lettering inside the scene | 85 | 76 | 76 |

- **Five that 0.1.0 found are missed now:** "on" for "in" and "in" for "on", "gold" for "goal", "Cappy" for "Capys", and one missing "want" that is reported as an added "on". Forty-four that 0.1.0 missed are found, most of them in a whispered film where 0.1.0 gave up.
- **On films no rule had seen:** in set 3, at its first run, 439 were planted; 0.1.0 missed 7 and the new rules 9. In set 4 164 were planted, and both missed the same one.
- **The lettering inside the scene** (app screens, printed pages) is left out on purpose, and the report says so.

**One caution about these figures.** They test whether a *difference* is noticed. They cannot show how often a voice says something wrong and both models write down the right word anyway. That is why the report never says that a word was pronounced correctly.

## On invented films with planted faults

These are small measurements on made films, which are easier than real ones.

### What was measured

Four invented adverts of about ten seconds each, built by the tests (`tests/scenarios.py`). Each was checked clean and then with one fault planted in it. Speech was tried with the default English models. The bigger `large-v3-turbo` model has **not** been measured.

The voice was one synthetic American voice (`slt` of [Flite](https://github.com/festvox/flite), which many builds of FFmpeg contain). It is an old and rather rough voice.

The lettering was large white type with a black edge on a plain moving background, which is the best case for reading it.

"Likely wrong" and "please check" both count as found. A note does not.

### Spoken words

| Planted fault | Films | Likely wrong | Please check | Missed |
|---|---|---|---|---|
| A sentence missing | 4 | 4 | 0 | 0 |
| One word swapped | 4 | 0 | 4 | 0 |
| Wrong brand name | 4 | 0 | 4 | 0 |
| A sentence said twice | 4 | 3 | 0 | 1 |
| A sentence added | 4 | 4 | 0 | 0 |
| Ending cut off | 4 | 2 | 1 | 1 |
| Second half of the file zeroed | 4 | 4 | 0 | 0 |
| **All** | **28** | **17** | **9** | **2** |

A swapped word or a wrong name is only ever "please check": one mis-heard word looks exactly like one wrong word.

False alarms, over all 32 films: none "likely wrong", 8 "please check". Seven are one and the same name in one story, which this voice says so that neither model knows it ("Lemonwetten" for "Lemon Wagon").

The misses: one sentence said twice was written down once by the speech model, and it completed one clipped last word by itself.

### Words on screen

| Planted fault | Films | Likely wrong | Please check | Missed |
|---|---|---|---|---|
| Misspelt title | 4 | 2 | 2 | 0 |
| Misspelt brand name | 4 | 2 | 1 | 1 |
| Wrong price | 3 | 0 | 3 | 0 |
| Text shown for 0.3 s | 4 | 0 | 3 | 1 |
| Second half of the file zeroed | 4 | 4 | 0 | 0 |
| **All** | **19** | **8** | **9** | **2** |

No false alarms on these 23 films.

The misses: "Harbour Owl" spelt "Harbour Ovvl Tutors" was too far from the name to be flagged as a near miss, and one line on screen for 0.3 s was never read at all.

## Time and memory

Measured on a virtual machine with 6 virtual CPUs (AMD Ryzen 5 7430U) and 17 GB of memory, which was busy with other work most of the time (load 9 to 17).

| What | Result |
|---|---|
| Eight adverts with version 0.1.0: file, speech and lettering, with the report | 1.4 to 5.4 minutes for each minute of film |
| What the second speech model adds | about 5 seconds for each minute of film, on two cores |
| The most memory a film took | 0.9 GB |

So allow several minutes for a one-minute film. A quiet computer should be faster; we have not measured one.

## To repeat it

```sh
pip install -e ".[test]"
python scripts/measure_accuracy.py out/speech --speech-only     # uses FFmpeg's flite voice
python scripts/measure_accuracy.py out/screen --screen-only
```
