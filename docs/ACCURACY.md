# How accurate it is

Read this before you trust a clean result. Expect false alarms, and do not expect it to catch everything.

## On eight finished adverts of our own

Eight finished adverts, 16 seconds to 3 minutes long (about 10 minutes of film), each checked against the script we held, with a names list, the default English model and no accent setting. They have South African names and some words in South African languages.

**How we judged:** we looked at the frames and captions behind the findings. **We did not listen to the sound clips.** So a spoken difference counts as a false alarm unless the film's own captions or pictures showed it was real.

The first version of the rules was far too noisy. We changed them using films 1 to 4 only, fixed them, and then ran films 5 to 8 once.

| Film | Length | Before: likely wrong / please check | Before: false alarms | Now: likely wrong / please check | Now: false alarms |
|---|---|---|---|---|---|
| 1 | 79 s | 3 / 66 | 69 | 0 / 4 | 4 |
| 2 | 78 s | 2 / 15 | 14 | 0 / 7 | 4 |
| 3 | 19 s | 0 / 2 | 1 | 0 / 1 | 0 |
| 4 | 135 s | 0 / 44 | 44 | 0 / 6 | 6 |
| 5 (unseen) | 19 s | 0 / 1 | 0 | 0 / 1 | 0 |
| 6 (unseen) | 16 s | 0 / 5 | 5 | 0 / 2 | 2 |
| 7 (unseen) | 71 s | 0 / 7 | 7 | 0 / 2 | 2 |
| 8 (unseen) | 172 s | 2 / 19 | 21 | 0 / 6 | 6 |
| **All** | | **7 / 159** | **161** | **0 / 29** | **24** |

- **Films 1 to 4:** false alarms went from 128 to 14.
- **Films 5 to 8, never used for tuning:** from 33 to 10.
- **Likely wrong:** all 7 under the old rules were false. There are none now.
- **False alarms now:** mostly the speech model hearing a name, a short word or a word in another language differently. Film 4 and film 8 still have 6 each, more than we would like.
- **The 5 real ones** are differences between the film and the script we held: two lines said differently or added, one group of small words that held a real added word, and two films whose "script" turned out to be captions over music that nobody speaks. We did not confirm any fault in a film itself.
- **What it missed is not known.** We have no independent list of mistakes in these films, so this table measures noise only.

Much of the old noise was lettering inside the picture (pages, app screens, moving words) read badly. That is now one note per film. In the busiest film it holds 430 pieces of lettering, and **a real spelling mistake among them would not be reported as a finding.**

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
| A sentence said twice | 4 | 3 | 0 | 1 |
| A sentence added | 4 | 4 | 0 | 0 |
| Ending cut off | 4 | 3 | 1 | 0 |
| Second half of the file zeroed | 4 | 4 | 0 | 0 |
| **All** | **28** | **18** | **9** | **1** |

A swapped word or a wrong name is only ever "please check": one mis-heard word looks exactly like one wrong word.

False alarms, over all 32 films: none "likely wrong", 8 "please check". Two of the four clean films had one: names and single words heard wrongly (for example "Owl" heard as "Isle").

The miss: a sentence said twice was written down once by the speech model. The voice is generated afresh on each run, so these figures move by a film or so from run to run.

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

Measured on a virtual machine with 6 virtual CPUs (AMD Ryzen 5 7430U) and 17 GB of memory, which was busy with other work the whole time (load 8 to 30).

| What | Result |
|---|---|
| The eight adverts above: file, speech and lettering | 2.5 to 7.5 minutes for each minute of film |
| The 78 second advert again, on a quieter spell (load about 13), with the report | 2 minutes 25 seconds, 0.9 GB of memory |

So allow several minutes for a one-minute film. A quiet computer should be faster; we have not measured one.

## To repeat it

```sh
pip install -e ".[test]"
FILM_PROOFREADER_VOICE=piper:voice.onnx python scripts/measure_accuracy.py out/speech --speech-only
python scripts/measure_accuracy.py out/screen --screen-only     # uses FFmpeg's flite voice
```
