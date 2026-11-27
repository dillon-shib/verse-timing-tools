#!/usr/bin/env python3
"""Translate the short word meanings (data/meanings.txt, one per line) into other languages.

    python scripts/translate_glosses.py MODEL_DIR fr es ar ...

Writes gloss/<ui>.json: a list in the same order as meanings.txt.
Uses Meta's NLLB-200 (distilled 600M) converted for CTranslate2, on CPU.
Meanings like "in/on/among" are split on "/" and each part translated, then joined again.
Bracketed notes such as "[Obj.]" are kept as they are.
"""
import json, os, re, sys

import ctranslate2
import sentencepiece as spm

NLLB = {
    'fr': 'fra_Latn', 'es': 'spa_Latn', 'pt': 'por_Latn', 'de': 'deu_Latn', 'ru': 'rus_Cyrl',
    'ar': 'arb_Arab', 'fa': 'pes_Arab', 'ur': 'urd_Arab', 'ps': 'pbt_Arab', 'hi': 'hin_Deva',
    'ne': 'npi_Deva', 'bn': 'ben_Beng', 'ta': 'tam_Taml', 'my': 'mya_Mymr', 'th': 'tha_Thai',
    'lo': 'lao_Laoo', 'km': 'khm_Khmr', 'vi': 'vie_Latn', 'zh': 'zho_Hans', 'ko': 'kor_Hang',
    'ja': 'jpn_Jpan', 'id': 'ind_Latn', 'ms': 'zsm_Latn', 'fil': 'tgl_Latn', 'tr': 'tur_Latn',
    'az': 'azj_Latn', 'uz': 'uzn_Latn', 'kk': 'kaz_Cyrl', 'tg': 'tgk_Cyrl', 'mn': 'khk_Cyrl',
    'sw': 'swh_Latn', 'am': 'amh_Ethi', 'ha': 'hau_Latn', 'so': 'som_Latn',
}

def parts_of(m):
    # "in/on/among" -> ["in", "on", "among"]; "[Obj.]" stays whole
    if m.startswith('[') and m.endswith(']'):
        return []
    return [p.strip() for p in m.split('/') if p.strip()]

def main():
    model_dir, langs = sys.argv[1], sys.argv[2:] or list(NLLB)
    meanings = open('data/meanings.txt', encoding='utf-8').read().split('\n')
    if meanings and meanings[-1] == '':
        meanings.pop()
    unique = sorted({p for m in meanings for p in parts_of(m)})
    sp = spm.SentencePieceProcessor(model_file=os.path.join(model_dir, 'sentencepiece.bpe.model'))
    tr = ctranslate2.Translator(model_dir, device='cpu', compute_type='int8', inter_threads=1, intra_threads=os.cpu_count() or 2)
    os.makedirs('gloss', exist_ok=True)
    src = [['eng_Latn'] + sp.encode(u, out_type=str) + ['</s>'] for u in unique]
    for ui in langs:
        tgt = NLLB[ui]
        res = tr.translate_batch(src, target_prefix=[[tgt]] * len(src), max_batch_size=128,
                                 beam_size=2, max_decoding_length=24)
        done = {}
        for u, r in zip(unique, res):
            toks = r.hypotheses[0][1:] if r.hypotheses[0] and r.hypotheses[0][0] == tgt else r.hypotheses[0]
            out = sp.decode(toks).strip().rstrip('.。').strip()
            done[u] = out or u
        glosses = []
        for m in meanings:
            ps = parts_of(m)
            glosses.append('/'.join(done[p] for p in ps) if ps else m)
        with open(f'gloss/{ui}.json', 'w', encoding='utf-8') as f:
            json.dump(glosses, f, ensure_ascii=False, separators=(',', ':'))
        print(f'{ui}: {len(glosses)} meanings ({len(unique)} parts translated)', flush=True)

if __name__ == '__main__':
    main()
