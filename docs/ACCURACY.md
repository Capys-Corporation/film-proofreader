# How accurate it is

Read this before you trust a clean result. These are small measurements on made films, which are easier than real ones.

## What was measured

Four invented adverts of about ten seconds each, built by the tests (`tests/scenarios.py`). Each was checked clean and then with one fault planted in it. Speech was tried with the default English model, `small.en`. The bigger `large-v3-turbo` model has **not** been measured.

The voice was one synthetic British English voice ([Piper](https://github.com/OHF-Voice/piper1-gpl), `en_GB-alba-medium`, run as a separate program; it is not part of this project). No South African, African or other accent was measured, and no real person's voice.

The lettering was large white type with a black edge on a plain moving background, which is the best case for reading it.

"Likely wrong" and "please check" both count as found. A note does not.

## Spoken words

| Planted fault | Films | Likely wrong | Please check | Missed |
|---|---|---|---|---|
| A sentence missing | 4 | 4 | 0 | 0 |
| One word swapped | 4 | 0 | 4 | 0 |
| Wrong brand name | 4 | 0 | 4 | 0 |
| A sentence said twice | 4 | 3 | 0 | 1 |
| A sentence added | 4 | 4 | 0 | 0 |
| Ending cut off | 4 | 1 | 3 | 0 |
| Second half of the file zeroed | 4 | 4 | 0 | 0 |
| **All** | **28** | **16** | **11** | **1** |

A swapped word or a wrong name is only ever "please check": one mis-heard word looks exactly like one wrong word.

False alarms, over all 32 films: none "likely wrong", 13 "please check". Three of the four clean films had at least one. They were names and single words heard wrongly (for example "Owl" heard as "Isle", "We check" heard as "Reject").

The miss: a sentence said twice was written down once by the speech model.

## Words on screen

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

REALFILMS

## Time and memory

TIMES

## To repeat it

```sh
pip install -e ".[test]"
FILM_PROOFREADER_VOICE=piper:voice.onnx python scripts/measure_accuracy.py out/speech --speech-only
python scripts/measure_accuracy.py out/screen --screen-only     # uses FFmpeg's flite voice
```
