"""Append newly solved hands to the published library.
usage: python3 pack_append.py MANIFEST_IN HANDS_DIR OUT_DIR
Writes OUT_DIR/hands/cNNN.json for each new full or partial chunk and OUT_DIR/manifest.json.
Only hands whose ids are not already in the manifest are added; new ids must start a fresh chunk."""
import json, glob, os, sys, time
man = json.load(open(sys.argv[1]))
have = set(man['ids'])
new = {}
for f in glob.glob(sys.argv[2] + '/h*.json'):
    try:
        h = json.load(open(f))
        if h['id'] not in have: new[h['id']] = h
    except Exception: pass
out = sys.argv[3]; os.makedirs(out + '/hands', exist_ok=True)
chunks = {}
for i in sorted(new): chunks.setdefault((i - 1) // 25 + 1, []).append(new[i])
existing = {c['f'] for c in man['chunks']}
written = []
for c, hs in sorted(chunks.items()):
    fn = f'hands/c{c:03d}.json'
    if fn in existing: raise SystemExit(f'{fn} already published; start new ids at a chunk boundary')
    json.dump(hs, open(f'{out}/{fn}', 'w'), separators=(',', ':'))
    man['chunks'].append({'f': fn, 'ids': [h['id'] for h in hs]}); written.append(fn)
man['ids'] = sorted(have | set(new)); man['updated'] = time.strftime('%Y-%m-%d')
json.dump(man, open(out + '/manifest.json', 'w'), separators=(',', ':'))
print(json.dumps({'added': len(new), 'total': len(man['ids']), 'files': written + ['manifest.json']}))
