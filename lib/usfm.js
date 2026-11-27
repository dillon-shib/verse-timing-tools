// Minimal, forgiving USFM → JSON converter.
// Output per book:
//   { code, name, long, chapters: { "1": [ item, ... ], ... } }
// where each chapter item is one of:
//   { h: "Section heading" }
//   { p: "p" | "q1" | "q2" | "m" | ... }   — start of a new paragraph / poetry line
//   { v: "1", t: "verse text" }             — verse ("1-2" for bridged verses)
//   { v, t, s: [[start, end, "H430"], …] }   — with { strong: true }: which
//       characters of t are which original-language word (Strong's number)
// Footnotes, cross-references and study markup are dropped.

const PARA = new Set(['p','m','pi','pi1','pi2','pi3','mi','nb','pc','pr','cls','pm','pmo','pmc','pmr','ph','ph1','ph2','li','li1','li2','li3','li4','q','q1','q2','q3','q4','qr','qc','qm','qm1','qm2','qa','qd','b','lit','tr']);
const HEAD = new Set(['s','s1','s2','s3','s4','ms','ms1','ms2','mr','sr','r','d','sp','qa']);
const DROP_LINE = new Set(['id','ide','rem','sts','usfm','toc3','restore','cl','cp','cd','is','is1','is2','ip','ipi','im','imi','ipq','imq','ipr','iq','iq1','iq2','ib','ili','ili1','ili2','iot','io','io1','io2','io3','ior','iex','imte','ie','imt','imt1','imt2','mte','mte1','mte2','lh','lf']);
const DROP_SPAN = ['f','fe','x','ef','ex','fig','rq','jmp']; // with content up to closing marker

export function cleanInline(s) {
  if (!s) return '';
  // Remove notes and other spans together with their content: \f ... \f*
  for (const m of DROP_SPAN) {
    const re = new RegExp(`\\\\\\+?${m}\\s[\\s\\S]*?\\\\\\+?${m}\\*`, 'g');
    s = s.replace(re, '');
  }
  // Word-level attributes: \w gracious|strong="H2603"\w*  → gracious
  s = s.replace(/\|[^\\]*?(?=\\\+?[a-z0-9]+\*)/gi, '');
  // Alternate/published verse numbers and character-level verse markers
  s = s.replace(/\\(va|vp|ca)\s[^\\]*\\\1\*/g, '');
  // Any remaining character markers (open or close), e.g. \wj, \+nd*, \add*
  s = s.replace(/\\\+?[a-z]+[0-9]*\*/gi, '');   // closing: keep following space
  s = s.replace(/\\\+?[a-z]+[0-9]*\s?/gi, '');   // opening: drop its separator space
  // Non-breaking-space marker
  s = s.replace(/~/g, ' ').replace(/\/\//g, ' ');
  return s.replace(/[ \t\r\n]+/g, ' ').trim();
}

// Verse text plus the Strong's number of each tagged word, as character
// ranges in the cleaned text: \w light|strong="G5457"\w* → [start, end, "G5457"].
const S1 = '\u0001', S2 = '\u0002', S3 = '\u0003';
export function cleanTagged(raw) {
  const marked = String(raw || '').replace(/\\\+?w\s([^|\\]*?)\|([^\\]*?)\\\+?w\*/g, (all, word, attrs) => {
    const m = /strong="([^"]*)"/.exec(attrs);
    const k = m && m[1].split(/[,\s]+/).map(x => x.replace(/^[a-z]+:/i, '')).map(x => /^([HG])0*(\d+)/.exec(x)).find(Boolean);
    return k && word.trim() ? S1 + word + S2 + k[1] + k[2] + S3 : word;
  });
  const clean = cleanInline(marked);
  let t = '', i = 0;
  const s = [];
  while (i < clean.length) {
    const a = clean.indexOf(S1, i);
    if (a < 0) { t += clean.slice(i); break; }
    t += clean.slice(i, a);
    const b = clean.indexOf(S2, a), c = clean.indexOf(S3, b);
    if (b < 0 || c < 0) { t += clean.slice(a).replace(/[\u0001-\u0003]/g, ''); break; }
    const start = t.length;
    t += clean.slice(a + 1, b);
    s.push([start, t.length, clean.slice(b + 1, c)]);
    i = c + 1;
  }
  return { t, s };
}

export function parseUsfm(text, { strong = false } = {}) {
  // Verse text, with Strong's ranges when asked for.
  const verseOf = (v, raw, extra = {}) => {
    if (!strong) return { v, t: cleanInline(raw), ...extra };
    const { t, s } = cleanTagged(raw);
    return s.length ? { v, t, ...extra, s } : { v, t, ...extra };
  };
  text = text.replace(/^﻿/, '').replace(/\r\n?/g, '\n');
  const book = { code: null, name: null, long: null, chapters: {} };
  let chapter = null;
  let items = null;
  let verse = null; // current verse item being filled

  // Tokenise into [marker, rest] at every backslash marker that begins a
  // paragraph-level unit or a chapter/verse. Character markers stay inline.
  const tokens = [];
  const re = /\\([a-z]+[0-9]*)(\*?)/gi;
  let last = 0; let m;
  let current = { mk: null, body: '' };
  const isStructural = mk => mk === 'c' || mk === 'v' || PARA.has(mk) || HEAD.has(mk) || DROP_LINE.has(mk) || /^(id|h|toc[123]|mt[0-9]?|mtx?)$/.test(mk);
  while ((m = re.exec(text))) {
    const mk = m[1].toLowerCase();
    const closing = m[2] === '*';
    if (!closing && isStructural(mk)) {
      current.body += text.slice(last, m.index);
      tokens.push(current);
      current = { mk, body: '' };
      last = re.lastIndex;
    }
  }
  current.body += text.slice(last);
  tokens.push(current);

  const flushVerse = () => {
    if (verse) {
      const it = verseOf(verse.v, verse.t);
      if (it.t) items.push(it);
      verse = null;
    }
  };

  for (const { mk, body } of tokens) {
    if (!mk) continue;
    if (mk === 'id') { book.code = body.trim().slice(0, 3).toUpperCase(); continue; }
    if (mk === 'h') { book.name = book.name || cleanInline(body); continue; }
    if (mk === 'toc2') { book.name = cleanInline(body) || book.name; continue; }
    if (mk === 'toc1') { book.long = cleanInline(body); continue; }
    if (/^mt/.test(mk)) { if (!book.long) book.long = cleanInline(body); continue; }
    if (DROP_LINE.has(mk)) continue;

    if (mk === 'c') {
      flushVerse();
      const n = (body.trim().match(/^\d+/) || [])[0];
      if (!n) continue;
      chapter = n;
      items = book.chapters[chapter] = book.chapters[chapter] || [];
      continue;
    }
    if (!items) continue; // content before \c 1 (introductions) is skipped

    if (mk === 'v') {
      flushVerse();
      const mm = body.match(/^\s*(\d+[a-z]?(?:[-–]\d+[a-z]?)?)\s?([\s\S]*)$/);
      if (!mm) continue;
      verse = { v: mm[1].replace('–', '-'), t: mm[2] };
      continue;
    }
    if (HEAD.has(mk)) {
      flushVerse();
      const h = cleanInline(body);
      if (h && mk !== 'r' && mk !== 'mr' && mk !== 'sr') items.push({ h });
      continue;
    }
    if (PARA.has(mk)) {
      // A paragraph marker can appear mid-verse (poetry). Split the verse.
      const rest = body;
      if (verse) {
        const it = verseOf(verse.v, verse.t);
        if (it.t) items.push(it);
        const v = verse.v;
        verse = null;
        if (mk !== 'b') items.push({ p: mk });
        const cont = verseOf(v, rest, { c: 1 });
        if (cont.t) items.push(cont); // c = continuation of same verse
      } else {
        if (mk !== 'b') items.push({ p: mk });
        // Text after a paragraph marker but before any \v: attach to previous verse
        const prev = [...items].reverse().find(i => i.v);
        const cont = prev && verseOf(prev.v, rest, { c: 1 });
        if (cont?.t) items.push(cont);
      }
      continue;
    }
  }
  flushVerse();

  // Drop empty paragraph markers that end a chapter or repeat
  for (const k of Object.keys(book.chapters)) {
    const arr = book.chapters[k];
    const out = [];
    for (const it of arr) {
      if (it.p && out.length && out[out.length - 1].p) out.pop();
      out.push(it);
    }
    while (out.length && out[out.length - 1].p) out.pop();
    book.chapters[k] = out;
    if (!out.some(i => i.v)) delete book.chapters[k];
  }
  return book;
}
