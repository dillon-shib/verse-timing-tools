// Keeps a copy of the newest signed mirror list (livelist.json) in this repo, so it can be
// fetched from raw.githubusercontent.com and cdn.jsdelivr.net when the mirrors themselves
// are hard to reach. Only a list with a valid Ed25519 signature from a trusted key is kept,
// and never an older one than the copy already here.
import crypto from 'node:crypto';
import fs from 'node:fs';

const TRUSTED_KEYS = ['t9py7e2EuZjKglF5Snild5RPhL+HTST+T1TKK999PEY=', '/+BFrxOI+MIBVseb0usSTsgB2W/8JBJhLW8dEFekRFs='];
const SEEDS = [
  'https://6976151976.pages.dev/', 'https://sparq-bots.github.io/3702681587/', 'https://8848612337.surge.sh/',
  'https://8347871756.vercel.app/', 'https://9783879365-b3ee3f.gitlab.io/', 'https://1333292958.web.app/',
];
const canonical = v => v === null || typeof v !== 'object' ? JSON.stringify(v)
  : Array.isArray(v) ? '[' + v.map(canonical).join(',') + ']'
  : '{' + Object.keys(v).filter(k => v[k] !== undefined).sort().map(k => JSON.stringify(k) + ':' + canonical(v[k])).join(',') + '}';
function verify(doc) {
  if (!doc?.sig || doc.sig.alg !== 'ed25519' || !TRUSTED_KEYS.includes(doc.sig.key) || doc.network !== 'bmn-1') return false;
  const { sig, ...body } = doc;
  try {
    const key = crypto.createPublicKey({ key: Buffer.concat([Buffer.from('302a300506032b6570032100', 'hex'), Buffer.from(sig.key, 'base64')]), format: 'der', type: 'spki' });
    return crypto.verify(null, Buffer.from(canonical(body)), key, Buffer.from(sig.value, 'base64'));
  } catch { return false; }
}
let cur = null;
try { cur = JSON.parse(fs.readFileSync('livelist.json', 'utf8')); } catch {}
const sources = [...new Set([...SEEDS, ...(cur?.mirrors || []).map(m => m.url)])];
const docs = await Promise.all(sources.map(async base => {
  try {
    const r = await fetch(new URL('livelist.json', base), { signal: AbortSignal.timeout(10000), headers: { 'cache-control': 'no-cache' } });
    const d = r.ok ? await r.json() : null;
    return verify(d) ? d : null;
  } catch { return null; }
}));
const best = docs.filter(Boolean).sort((a, b) => b.seq - a.seq)[0];
if (!best) { console.log('no source answered with a valid list'); process.exit(0); }
if (cur && best.seq <= cur.seq) { console.log(`up to date (#${cur.seq})`); process.exit(0); }
fs.writeFileSync('livelist.json', JSON.stringify(best, null, 1) + '\n');
console.log(`saved list #${best.seq} (${best.mirrors.length} mirrors)`);
