# How accurate it is

Read this before you trust a clean result. Expect false alarms, and do not expect it to catch everything.

## On eight finished adverts of our own

Eight finished adverts, 16 seconds to 3 minutes long (about 10 minutes of film), each checked against the script we held, with a names list, the default English model and no accent setting. They have South African names and some words in South African languages.

**How we judged:** we looked at the frames and captions behind the findings. **We did not listen to the sound clips.** So a spoken difference counts as a false alarm unless the film's own captions or pictures showed it was real.

The first version of the rules was far too noisy. We changed them using films 1 to 4 only, and then ran films 5 to 8 once: 10 false alarms there, down from 33. After that we planted mistakes in six of the films (next section), found two faults and fixed them. That added one false alarm, in film 8. So films 5 to 8 are no longer quite unseen.

| Film | Length | Before: likely wrong / please check | Before: false alarms | Now: likely wrong / please check | Now: false alarms |
|---|---|---|---|---|---|
| 1 | 79 s | 3 / 66 | 69 | 0 / 4 | 4 |
| 2 | 78 s | 2 / 15 | 14 | 0 / 7 | 4 |
| 3 | 19 s | 0 / 2 | 1 | 0 / 1 | 0 |
| 4 | 135 s | 0 / 44 | 44 | 0 / 6 | 6 |
| 5 | 19 s | 0 / 1 | 0 | 0 / 1 | 0 |
| 6 | 16 s | 0 / 5 | 5 | 0 / 2 | 2 |
| 7 | 71 s | 0 / 7 | 7 | 0 / 2 | 2 |
| 8 | 172 s | 2 / 19 | 21 | 0 / 7 | 7 |
| **All** | | **7 / 159** | **161** | **0 / 30** | **25** |

- **Films 1 to 4:** false alarms went from 128 to 14.
- **Films 5 to 8:** from 33 to 11.
- **Likely wrong:** all 7 under the old rules were false. There are none now.
- **False alarms now:** mostly the speech model hearing a name, a short word or a word in another language differently. Film 4 still has 6 and film 8 has 7, more than we would like.
- **The 5 real ones** are differences between the film and the script we held: two lines said differently or added, one group of small words that held a real added word, and two films whose "script" turned out to be captions over music that nobody speaks. We did not confirm any fault in a film itself.
- **What it missed is not in this table.** We have no independent list of mistakes in these films. The next section measures misses with planted ones.

Much of the old noise was lettering inside the picture (pages, app screens, moving words) read badly. That is now one note per film. In the busiest film it holds 430 pieces of lettering, and **a real spelling mistake among them would not be reported as a finding.**

## Mistakes planted in six of those adverts

We took six of the eight films (the two others have no spoken script) and planted one mistake at a time, 187 in all, chosen at random by a program.

- **Speech:** the *script* was changed, not the film. The tool sees the same thing either way: film and script disagree.
- **Lettering:** two neighbouring letters were swapped (in one word, a letter was changed) in what the text reader had read, in every frame that showed the word. So this tests the rules, not the text reader.

| Planted mistake | Tried | Likely wrong | Please check | Missed |
|---|---|---|---|---|
| A sentence in the script that the film never says | 36 | 30 | 6 | 0 |
| A line in the film that is not in the script | 33 | 17 | 14 | 2 |
| One word changed | 45 | 2 | 43 | 0 |
| A number changed | 21 | 0 | 21 | 0 |
| Another brand name | 8 | 0 | 8 | 0 |
| **All speech** | **143** | **49** | **92** | **2** |
| Two letters swapped in a caption or title | 21 | 19 | 2 | 0 |
| Two letters swapped in lettering inside the scene | 23 | 0 | 0 | 23 |

- **The two lines it missed** were never written down by the speech model, or stood after the last words of the script that it heard on a second listen.
- **The 23 misses** are app screens, a printed page and a rubber stamp. The rules leave such lettering out on purpose, and say so in the report.
- Before the two fixes the same test missed 7 spoken differences and 2 misspelt captions. The faults were: a difference inside a passage that was only heard on the second listen was dropped, and a subtitle shown over a busy page was taken for part of the page.

## On invented films with planted faults

These are small measurements on made films, which are easier than real ones.

### What was measured

Four invented adverts of about ten seconds each, built by the tests (`tests/scenarios.py`). Each was checked clean and then with one fault planted in it. Speech was tried with the default English model, `small.en`. The bigger `large-v3-turbo` model has **not** been measured.

The voice was one synthetic British English voice ([Piper](https://github.com/OHF-Voice/piper1-gpl), `en_GB-alba-medium`, run as a separate program; it is not part of this project). No South African, African or other accent was measured, and no real person's voice.

The lettering was large white type with a black edge on a plain moving background, which is the best case for reading it.

"Likely wrong" and "please check" both count as found. A note does not.

### Spoken words

| Planted fault | Films | Likely wrong | Please check | Missed |
|---|---|---|---|---|
| A sentence missing | 4 | 4 | 0 | 0 |
| One word swapped | 4 | 0 | 4 | 0 |
| Wrong brand name | 4 | 0 | 4 | 0 |
| A sentence said twice | 4 | 2 | 0 | 2 |
| A sentence added | 4 | 4 | 0 | 0 |
| Ending cut off | 4 | 2 | 1 | 1 |
| Second half of the file zeroed | 4 | 4 | 0 | 0 |
| **All** | **28** | **16** | **9** | **3** |

A swapped word or a wrong name is only ever "please check": one mis-heard word looks exactly like one wrong word.

False alarms, over all 32 films: none "likely wrong", 10 "please check". One of the four clean films had one. They are names and single words heard wrongly (for example "Owl" heard as "Isle").

The misses: two sentences said twice were written down once by the speech model, and it completed one clipped last word by itself. The voice is generated afresh on each run, so these figures move: an earlier run found 27 of 28.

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
| The eight adverts above: file, speech and lettering, with the report | 1.4 to 5.4 minutes for each minute of film |
| The most memory any of them took | 0.9 GB |

So allow several minutes for a one-minute film. A quiet computer should be faster; we have not measured one.

## To repeat it

```sh
pip install -e ".[test]"
FILM_PROOFREADER_VOICE=piper:voice.onnx python scripts/measure_accuracy.py out/speech --speech-only
python scripts/measure_accuracy.py out/screen --screen-only     # uses FFmpeg's flite voice
```
