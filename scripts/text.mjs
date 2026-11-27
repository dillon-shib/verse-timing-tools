// eBible USFM folder → one JSON per book: {"1": [["1", "verse text"], ...], ...}
// Uses the same parser as the reader, so verse numbers ("3-4" for bridged verses) match exactly.
//   node scripts/text.mjs <usfm dir> <out dir>
import fs from 'node:fs';
import path from 'node:path';
import { parseUsfm } from '../lib/usfm.js';

const [src, out] = process.argv.slice(2);
fs.mkdirSync(out, { recursive: true });
let n = 0;
for (const f of fs.readdirSync(src)) {
  if (!/\.(usfm|sfm)$/i.test(f)) continue;
  const b = parseUsfm(fs.readFileSync(path.join(src, f), 'utf8'));
  if (!b.code || !Object.keys(b.chapters).length) continue;
  const chapters = {};
  for (const [c, items] of Object.entries(b.chapters)) chapters[c] = items.filter(it => it.v).map(it => [it.v, it.t]);
  fs.writeFileSync(path.join(out, `${b.code}.json`), JSON.stringify(chapters));
  n++;
}
console.log(`${n} books`);
