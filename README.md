# verse-timing-tools

A batch job that runs on GitHub Actions:

- **align** — exact verse start times for chapter audio recordings, using Meta's MMS forced-alignment model (via torchaudio). Output: `timings/<recording>/<BOOK>.json` — for each chapter, the verse numbers, the second each verse starts, and a confidence score.

Sources: audio from audio.dbs.org; text from eBible.org.
