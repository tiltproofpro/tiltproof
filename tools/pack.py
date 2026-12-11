"""Pack solved hands into site/hands/cNNN.json chunks + site/manifest.json"""
import json, glob, os, sys, time
src = sys.argv[1] if len(sys.argv) > 1 else '/home/claude/ftt/hands'
site = sys.argv[2] if len(sys.argv) > 2 else '/home/claude/ftt/site'
hands = {}
for f in glob.glob(src + '/h*.json'):
    try: h = json.load(open(f)); hands[h['id']] = h
    except Exception: pass
os.makedirs(site + '/hands', exist_ok=True)
chunks = {}
for i in sorted(hands): chunks.setdefault((i - 1) // 25 + 1, []).append(hands[i])
man = {'ids': sorted(hands), 'chunks': [], 'updated': time.strftime('%Y-%m-%d')}
for c, hs in sorted(chunks.items()):
    fn = f'hands/c{c:03d}.json'
    json.dump(hs, open(f'{site}/{fn}', 'w'), separators=(',', ':'))
    man['chunks'].append({'f': fn, 'ids': [h['id'] for h in hs]})
json.dump(man, open(site + '/manifest.json', 'w'), separators=(',', ':'))
print(len(hands), 'hands in', len(chunks), 'chunks')
