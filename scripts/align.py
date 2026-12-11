#!/usr/bin/env python3
"""Exact verse start times for one book of one audio recording.

    python scripts/align.py REC_ID ISO3 TEXT_DIR BOOK

REC_ID   audio.dbs.org recording id (e.g. ASMBCS_DAVR_FB_N)
ISO3     language code, used to romanize non-Latin scripts
TEXT_DIR folder from text.mjs (one JSON per book)
BOOK     USFM book code (e.g. JHN)

Writes timings/<REC_ID>/<BOOK>.json:
  {"1": {"v": ["1","2",...], "t": [4.12, 9.80, ...], "q": 0.71}, ...}
  t = second at which each verse starts; q = alignment confidence (0-1).
Method: Meta's MMS forced-alignment model (torchaudio MMS_FA, 1,100+ languages).
The chapter title and any music before or after the reading are absorbed by "*" tokens.
"""
import json, os, re, subprocess, sys, unicodedata, urllib.request, urllib.parse

import torch, torchaudio
import torchaudio.functional as F

DBS = 'https://audio.dbs.org'
ORDER = ('GEN EXO LEV NUM DEU JOS JDG RUT 1SA 2SA 1KI 2KI 1CH 2CH EZR NEH EST JOB PSA PRO ECC SNG ISA JER LAM '
         'EZK DAN HOS JOL AMO OBA JON MIC NAM HAB ZEP HAG ZEC MAL MAT MRK LUK JHN ACT ROM 1CO 2CO GAL EPH PHP '
         'COL 1TH 2TH 1TI 2TI TIT PHM HEB JAS 1PE 2PE 1JN 2JN 3JN JUD REV').split()
SR = 16000
CHUNK = 30 * SR

def get(url):
    # File names like "10_2 Samuel_018.mp3" have spaces: encode them for the URL.
    url = urllib.parse.quote(url, safe=':/?=&%')
    req = urllib.request.Request(url, headers={'User-Agent': 'verse-timing-tools (github.com/dillon-shib/verse-timing-tools)'})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()

def audio_files(rec):
    """BOOK -> {chapter: file name} from the recording's index.txt."""
    out = {}
    for line in get(f'{DBS}/{rec}/index.txt').decode('utf-8', 'replace').splitlines():
        m = re.match(r'^(\d{2})_(.+)_(\d+)\.mp3$', line.strip())
        if m and 1 <= int(m.group(1)) <= 66:
            out.setdefault(ORDER[int(m.group(1)) - 1], {})[int(m.group(3))] = line.strip()
    return out

_uroman = None
def romanize(s, iso):
    global _uroman
    if all(ord(c) < 0x250 or not c.isalpha() for c in s):
        return s
    if _uroman is None:
        import uroman
        _uroman = uroman.Uroman()
    return _uroman.romanize_string(s, lcode=iso)

def words_of(text, iso):
    s = romanize(text, iso).lower()
    s = unicodedata.normalize('NFKD', s)
    s = ''.join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[’`´]", "'", s)
    s = re.sub(r"[^a-z' ]+", ' ', s)
    return [w.strip("'") for w in s.split() if w.strip("'")]

def load_wav(mp3_bytes):
    """MP3 bytes -> 1 x N float tensor, 16 kHz mono (decoded by ffmpeg, no audio backend needed)."""
    out = subprocess.run(['ffmpeg', '-v', 'error', '-i', 'pipe:0', '-ac', '1', '-ar', str(SR), '-f', 'f32le', 'pipe:1'],
                         input=mp3_bytes, capture_output=True, check=True).stdout
    return torch.frombuffer(bytearray(out), dtype=torch.float32).unsqueeze(0)

def emissions(model, wav):
    parts = []
    with torch.inference_mode():
        for i in range(0, wav.size(1), CHUNK):
            seg = wav[:, i:i + CHUNK]
            if seg.size(1) < 800:
                seg = torch.nn.functional.pad(seg, (0, 800 - seg.size(1)))
            em, _ = model(seg)
            parts.append(em)
    return torch.cat(parts, dim=1)

def align_chapter(model, DICT, wav, verses, iso):
    # Transcript: * <verse 1 words> <verse 2 words> ... *
    words, owner = ['*'], [-1]
    for vi, (_, text) in enumerate(verses):
        for w in words_of(text, iso):
            w = ''.join(c for c in w if c in DICT)
            if w:
                words.append(w); owner.append(vi)
    words.append('*'); owner.append(-1)
    if len(words) < 4:
        return None
    tokens = [DICT[c] for w in words for c in w]
    em = emissions(model, wav)
    if em.size(1) < len(tokens) * 1.05:
        return None                                   # audio too short for this text: not the same reading
    targets = torch.tensor([tokens], dtype=torch.int32)
    ali, scores = F.forced_align(em, targets, blank=0)
    spans = F.merge_tokens(ali[0], scores[0].exp())
    sec = wav.size(1) / em.size(1) / SR
    # Group token spans back into words
    out, k = [], 0
    for w in words:
        out.append(spans[k:k + len(w)]); k += len(w)
    starts, conf = [None] * len(verses), []
    for w, sp, vi in zip(words, out, owner):
        if vi < 0 or not sp:
            continue
        conf.append(sum(s.score * len(s) for s in sp) / sum(len(s) for s in sp))
        if starts[vi] is None:
            starts[vi] = round(sp[0].start * sec, 2)
    # Verses with no letters (rare): halfway between neighbours
    for i in range(len(starts)):
        if starts[i] is None:
            prev = next((starts[j] for j in range(i - 1, -1, -1) if starts[j] is not None), 0.0)
            nxt = next((starts[j] for j in range(i + 1, len(starts)) if starts[j] is not None), wav.size(1) / SR)
            starts[i] = round((prev + nxt) / 2, 2)
    return {'v': [v for v, _ in verses], 't': starts, 'q': round(sum(conf) / max(1, len(conf)), 3)}

def main():
    rec, iso, text_dir, book = sys.argv[1:5]
    tf = os.path.join(text_dir, f'{book}.json')
    text = json.load(open(tf, encoding='utf-8')) if os.path.exists(tf) else {}
    files = audio_files(rec).get(book, {})
    bundle = torchaudio.pipelines.MMS_FA
    model = bundle.get_model(with_star=True).eval()
    DICT = bundle.get_dict(star='*')
    result, errors = {}, 0
    for ch in sorted(files):
        verses = text.get(str(ch))
        if not verses:
            continue
        try:
            wav = load_wav(get(f'{DBS}/{rec}/{files[ch]}'))
            r = align_chapter(model, DICT, wav, verses, iso)
        except Exception as e:
            print(f'{book} {ch}: {e}', flush=True); errors += 1; continue
        if r:
            result[str(ch)] = r
            print(f'{book} {ch}: {len(verses)} verses, confidence {r["q"]}', flush=True)
        else:
            print(f'{book} {ch}: skipped (audio and text do not match)', flush=True)
    if errors and not result:
        sys.exit(f'{book}: every chapter failed; nothing saved so it is tried again next run')
    os.makedirs(f'timings/{rec}', exist_ok=True)
    with open(f'timings/{rec}/{book}.json', 'w') as f:
        json.dump(result, f, separators=(',', ':'))

if __name__ == '__main__':
    main()
