# verse-timing-tools

Small batch jobs that run on GitHub Actions:

- **align** — exact verse start times for chapter audio recordings, using Meta's MMS forced-alignment model (via torchaudio). Output: `timings/<recording>/<BOOK>.json` — for each chapter, the verse numbers, the second each verse starts, and a confidence score.
- **glosses** — short word meanings (`data/meanings.txt`) machine-translated into 34 languages with Meta's NLLB-200 model. Output: `gloss/<language>.json`, same order as the input.

Sources: audio from audio.dbs.org; text from eBible.org; meanings from STEPBible TAGNT/TAHOT (CC BY 4.0, STEPBible.org).
