"""Accuracy and integrity gate for newly solved hands. Run it before pack_append.py.
usage: python3 check_hands.py HANDS_DIR [--reject-dir DIR]
Every h*.json in HANDS_DIR must pass; a failing hand is moved to --reject-dir (default HANDS_DIR/rejected)
so pack_append.py never sees it. Prints a JSON summary and exits 1 if any hand failed.

Pass rules (the same targets the solver is run with):
  - flop solve exploitability <= 1.0% of the pot, every turn re-solve <= 0.5%
  - every decision node: one strategy and one child per action, strategy sums to 100% (+-rounding),
    hero decision nodes carry EVs
  - every {"turn": n} reference points at a solved turn (or an all-in), never at an unused placeholder
  - cards: 5 distinct board cards, hero and villain hands distinct from each other and the board
  - 1-2 preflop chart steps
"""
import glob, json, os, shutil, sys

FLOP_MAX, TURN_MAX = 1.0, 0.5

def cards(s): return [s[i:i+2] for i in range(0, len(s), 2)]

def check_tree(n, hero_p, turns, errs, where, depth=0):
    if not isinstance(n, dict): return          # 0 = pruned branch, 1 = rarely-taken hero branch, None = terminal
    if 'turn' in n:
        i = n['turn']
        if not (isinstance(i, int) and 0 <= i < len(turns)): errs.append(f'{where}: bad turn index {i}'); return
        t = turns[i]
        if t.get('unused'): errs.append(f'{where}: points at an unused turn {i}')
        elif not t.get('allin') and 'tree' not in t: errs.append(f'{where}: turn {i} has no tree')
        return
    if 'd' in n: return check_tree(n['d'], hero_p, turns, errs, where + '/d', depth + 1)
    a, s, c = n.get('a'), n.get('s'), n.get('c')
    if not (isinstance(a, list) and isinstance(s, list) and isinstance(c, list)) or not (len(a) == len(s) == len(c)) or not a:
        errs.append(f'{where}: malformed node'); return
    if abs(sum(s) - 1000) > len(s) + 2: errs.append(f'{where}: strategy sums to {sum(s)}/1000')
    if n.get('p') == hero_p and ('ev' not in n or len(n['ev']) != len(a)): errs.append(f'{where}: hero node without EVs')
    for k, ch in enumerate(c): check_tree(ch, hero_p, turns, errs, f'{where}/{a[k]}', depth + 1)

def check(h):
    errs = []
    for key in ('id', 'stack', 'kind', 'hero', 'villain', 'hand', 'vhand', 'board', 'pre', 'flop', 'flopExpl', 'turns', 'heroIP'):
        if key not in h: errs.append(f'missing {key}')
    if errs: return errs
    b = h['board']; hc = cards(h['hand']); vc = cards(h['vhand'])
    allc = b + hc + vc
    if len(b) != 5 or len(set(allc)) != len(allc): errs.append('duplicate or missing cards')
    if not 1 <= len(h['pre']) <= 2: errs.append('preflop steps missing')
    if h['flopExpl'] > FLOP_MAX: errs.append(f"flop exploitability {h['flopExpl']}% > {FLOP_MAX}%")
    for i, t in enumerate(h['turns']):
        if 'tree' in t:
            if t.get('expl', 99) > TURN_MAX: errs.append(f"turn {i} exploitability {t.get('expl')}% > {TURN_MAX}%")
            check_tree(t['tree'], 1 if h['heroIP'] else 0, [], errs, f'turn{i}')
    check_tree(h['flop'], 1 if h['heroIP'] else 0, h['turns'], errs, 'flop')
    return errs

if __name__ == '__main__':
    d = sys.argv[1]
    rej = sys.argv[sys.argv.index('--reject-dir') + 1] if '--reject-dir' in sys.argv else os.path.join(d, 'rejected')
    ok, bad = [], {}
    for f in sorted(glob.glob(os.path.join(d, 'h*.json'))):
        try:
            e = check(json.load(open(f)))
        except Exception as x:
            e = [f'unreadable: {x}']
        if e:
            bad[os.path.basename(f)] = e[:5]
            os.makedirs(rej, exist_ok=True); shutil.move(f, os.path.join(rej, os.path.basename(f)))
        else:
            ok.append(os.path.basename(f))
    print(json.dumps({'passed': len(ok), 'failed': len(bad), 'failures': bad}))
    sys.exit(1 if bad else 0)
