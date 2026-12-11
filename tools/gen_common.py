"""Shared hand generator for TiltProof cash (gen.py) and MTT (gen_mtt.py).

One flop solve is walked for K different (hero hand, villain hand) pairs on the same spot and board,
so a single solve yields K playable hands. Turn re-solves are shared between pairs that reach the same
flop line (the runner merges identical lines), and each turn re-solve is walked for every pair that needs it.
"""
import json, random, subprocess, time
from ranges import CH, weights, size, to_str, mult

POS = ['UTG','UTG+1','LJ','HJ','CO','BTN','SB','BB']            # preflop order
POST = ['SB','BB','UTG','UTG+1','LJ','HJ','CO','BTN']           # postflop order (first = OOP)
RANKS = 'AKQJT98765432'; SUITS = 'cdhs'

# format-specific settings
FMTS = {
    'cash': dict(stacks=[100, 200], ante=0, extra={}),
    'mtt':  dict(stacks=[12, 20, 30, 50], ante=1, extra={'fmt': 'mtt', 'ante': 1}),
}

def combos_of(h):
    r1, r2 = h[0], h[1]
    if len(h) == 2: return [r1+a+r2+b for i,a in enumerate(SUITS) for b in SUITS[i+1:]]
    if h[2] == 's': return [r1+s+r2+s for s in SUITS]
    return [r1+a+r2+b for a in SUITS for b in SUITS if a != b]
def ncombo(h): return 6 if len(h)==2 else (4 if h[2]=='s' else 12)
def clean(w): return {h:x for h,x in w.items() if x >= 0.01}
def exists(stack, t): return f'{stack}|{t}' in CH

def spot_candidates(stack):
    out = []
    for i,o in enumerate(POS[:-1]):
        if not exists(stack, f'{o} · RFI'): continue
        rfi = clean(weights(stack, f'{o} · RFI', 'raise'))
        for c in POS[i+1:]:
            t = f'{c} vs {o} · RFI'
            if not exists(stack, t): continue
            call = clean(weights(stack, t, 'call')); tb = clean(weights(stack, t, 'raise'))
            wr = sum(rfi[h]*ncombo(h) for h in rfi)
            if call:                                   # single-raised pot
                out.append(('SRP', o, c, wr*sum(call[h]*ncombo(h) for h in call)/1326**2))
            t3 = f'{o} vs {c} · 3-Bet'                 # 3-bet pot: c 3-bets, o calls
            if tb and exists(stack, t3):
                oc = clean(mult(rfi, weights(stack, t3, 'call')))
                out.append(('3BP', o, c, sum(oc[h]*ncombo(h) for h in oc)*sum(tb[h]*ncombo(h) for h in tb)/1326**2))
    return out

def build(stack, kind, o, c, ante):
    rfi_size = size(stack, f'{o} · RFI', 'raise')
    if kind == 'SRP':
        r_o = clean(weights(stack, f'{o} · RFI', 'raise'))
        r_c = clean(weights(stack, f'{c} vs {o} · RFI', 'call'))
        put = rfi_size
    else:
        r_o = clean(mult(weights(stack, f'{o} · RFI', 'raise'), weights(stack, f'{o} vs {c} · 3-Bet', 'call')))
        r_c = clean(weights(stack, f'{c} vs {o} · RFI', 'raise'))
        put = size(stack, f'{c} vs {o} · RFI', 'raise')
    dead = ante + (0.5 if 'SB' not in (o,c) else 0) + (1 if 'BB' not in (o,c) else 0)
    pot = 2*put + dead
    return r_o, r_c, rfi_size, put, pot

def sample_hand(rng, w, dead):
    items = []
    for h,x in w.items():
        for cmb in combos_of(h):
            if cmb[:2] in dead or cmb[2:] in dead: continue
            items.append((cmb, h, x))
    if not items: return None, None
    tot = sum(x for _,_,x in items); r = rng.random()*tot
    for cmb,h,x in items:
        r -= x
        if r <= 0: return cmb, h
    return items[-1][0], items[-1][1]

def chart_entry(stack, title, hand_class, line_action):
    c = CH[f'{stack}|{title}']
    return {'chart': title, 'actions': c['actions'], 'freq': c['grid'].get(hand_class, [0]*len(c['actions'])), 'line': line_action}

def run(runner, spec):
    r = subprocess.run([runner], input=json.dumps(spec), capture_output=True, text=True)
    if r.returncode != 0: raise RuntimeError(r.stderr[-800:])
    return json.loads(r.stdout), r.stderr

def compact(n):
    if not isinstance(n, dict): return n
    if 'deal' in n: return {'d': compact(n['deal'])}
    if 'turn' in n: return n
    out = {'p': n['p'], 'a': [a+(str(m) if m else '') for a,m in zip(n['a'], n['m'])],
           's': [round(x*1000) for x in n['s']], 'eq': round(n['eq']*1000), 'tb': n['tb']}
    if 'ev' in n: out['ev'] = [round(x/10, 2) for x in n['ev']]   # chips (0.1bb) -> bb
    out['c'] = [compact(x) for x in n['c']]
    return out

def turn_refs(n, acc):
    """Exit ids a compacted/raw flop tree points to."""
    if isinstance(n, dict):
        if 'turn' in n: acc.add(n['turn'])
        for x in n.get('c', []): turn_refs(x, acc)
    return acc

def gen(seed, fmt, runner, k=1, first_id=None, solo=None):
    """Return a list of k hands (dicts). Hand ids are first_id .. first_id+k-1 (first_id defaults to seed)."""
    F = FMTS[fmt]
    first_id = seed if first_id is None else first_id
    rng = random.Random(seed)
    stack = rng.choice(F['stacks'])
    cands = spot_candidates(stack)
    want = '3BP' if rng.random() < 0.35 else 'SRP'
    # e.g. 12BB MTT charts have no 3-bet-call ranges: fall back to the other pot type
    pool = [x for x in cands if x[0] == want] or [x for x in cands if x[0] != want]
    kind, o, c, _ = rng.choices(pool, weights=[x[3] for x in pool])[0]
    r_o, r_c, rfi_size, put, pot = build(stack, kind, o, c, F['ante'])
    hero_is_o = rng.random() < 0.5
    hero, vil = (o, c) if hero_is_o else (c, o)
    r_h, r_v = (r_o, r_c) if hero_is_o else (r_c, r_o)

    # first pair, then the board (same order as the original one-hand generator)
    h0, hc0 = sample_hand(rng, r_h, set())
    v0, _ = sample_hand(rng, r_v, {h0[:2], h0[2:]})
    deck = [r+s for r in RANKS for s in SUITS if r+s not in (h0[:2],h0[2:],v0[:2],v0[2:])]
    board = rng.sample(deck, 5)
    bset = set(board)
    pairs = [(h0, hc0, v0)]
    # more pairs on the same board: prefer hero hands of a different class for variety
    tries = 0
    while len(pairs) < k and tries < 60:
        tries += 1
        h, hc = sample_hand(rng, r_h, bset)
        if h is None: break
        if any(h == p[0] for p in pairs): continue
        if tries < 40 and any(hc == p[1] for p in pairs): continue
        v, _ = sample_hand(rng, r_v, bset | {h[:2], h[2:]})
        if v is None: continue
        pairs.append((h, hc, v))

    first = first_id
    if solo is not None:                       # test hook: solve one pair of this deal on its own
        pairs = [pairs[solo]]; first = first_id + solo
    oop, ip = sorted([o, c], key=POST.index)
    hero_p = 0 if hero == oop else 1
    r_oop, r_ip = (r_o, r_c) if oop == o else (r_c, r_o)
    eff = stack - put
    U = lambda bb: int(round(bb*10))
    base = dict(oop_range=to_str(r_oop), ip_range=to_str(r_ip), flop=''.join(board[:3]), turn=board[3], river=board[4],
                pot=U(pot), stack=U(eff), hero=hero_p, hero_hand=pairs[0][0], villain_hand=pairs[0][2],
                pairs=[[p[0], p[2]] for p in pairs])
    t0 = time.time()
    flop, err = run(runner, dict(base, mode='flop', hero_min=0.03, iters=500, target_pct=1.0,
        flop_bets='33%, 75%', flop_raises='3x', turn_bets='66%', turn_raises='', river_bets='75%', river_raises=''))
    ftrees = flop.get('trees') or [flop['tree']]
    # which pairs need each exit
    need = {}
    for i, t in enumerate(ftrees):
        for e in turn_refs(t, set()): need.setdefault(e, []).append(i)
    # one turn re-solve per exit, walked for every pair that reaches it
    turns_by_pair = [[None]*len(flop['exits']) for _ in pairs]
    for e_id, e in enumerate(flop['exits']):
        users = need.get(e_id, [])
        if not users: continue
        if U(eff) - (e['pot']-U(pot))//2 <= 0:
            for i in users: turns_by_pair[i][e_id] = {'pot': e['pot'], 'allin': True}
            continue
        sub = [[pairs[i][0], pairs[i][2]] for i in users]
        t, _ = run(runner, dict(base, mode='turn', hero_min=0.03, iters=600, target_pct=0.5, oop_range=e['oop'], ip_range=e['ip'],
            pot=e['pot'], stack=U(eff) - (e['pot']-U(pot))//2, hero_hand=sub[0][0], villain_hand=sub[0][1], pairs=sub,
            flop_bets='', flop_raises='', turn_bets='50%, 100%', turn_raises='3x', river_bets='33%, 75%, 125%', river_raises='3x'))
        ttrees = t.get('trees') or [t['tree']]
        for j, i in enumerate(users):
            turns_by_pair[i][e_id] = {'pot': e['pot'], 'tree': compact(ttrees[j]), 'expl': round(t['expl'], 2)}
    secs = round((time.time()-t0) / len(pairs))
    hands = []
    for i, (hcards, hclass, vcards) in enumerate(pairs):
        pre = []
        if kind == 'SRP':
            if hero_is_o: pre.append(chart_entry(stack, f'{o} · RFI', hclass, 'raise'))
            else: pre.append(chart_entry(stack, f'{c} vs {o} · RFI', hclass, 'call'))
        else:
            if hero_is_o:
                pre.append(chart_entry(stack, f'{o} · RFI', hclass, 'raise'))
                pre.append(chart_entry(stack, f'{o} vs {c} · 3-Bet', hclass, 'call'))
            else: pre.append(chart_entry(stack, f'{c} vs {o} · RFI', hclass, 'raise'))
        # exits this pair never reaches stay as placeholders so the tree's {"turn": n} indexes still line up
        turns = [x if x is not None else {'pot': flop['exits'][j]['pot'], 'unused': True} for j, x in enumerate(turns_by_pair[i])]
        h = {'id': first + i, 'stack': stack, 'kind': kind}
        h.update(F['extra'])
        h.update({'opener': o, 'other': c, 'hero': hero, 'villain': vil,
            'heroIP': hero_p == 1, 'hand': hcards, 'vhand': vcards, 'board': board,
            'open': rfi_size, 'put': put, 'pot': pot, 'eff': eff, 'pre': pre,
            'flop': compact(ftrees[i]), 'flopExpl': round(flop['expl'], 2), 'turns': turns,
            'secs': secs, 'solve': seed})
        hands.append(h)
    return hands

def cli(fmt, default_runner, argv):
    """gen.py SEED OUT [RUNNER] [--k K] [--first-id N]
    With K=1 and OUT ending in .json, writes one file (the original behaviour).
    Otherwise OUT is a folder and each hand is written to OUT/h<ID>.json."""
    import argparse, os
    ap = argparse.ArgumentParser()
    ap.add_argument('seed', type=int); ap.add_argument('out'); ap.add_argument('runner', nargs='?', default=default_runner)
    ap.add_argument('--k', type=int, default=1); ap.add_argument('--first-id', type=int, default=None)
    a = ap.parse_args(argv)
    hands = gen(a.seed, fmt, a.runner, a.k, a.first_id)
    if a.k == 1 and a.out.endswith('.json'):
        json.dump(hands[0], open(a.out, 'w'), separators=(',', ':'))
    else:
        os.makedirs(a.out, exist_ok=True)
        for h in hands: json.dump(h, open(os.path.join(a.out, f"h{h['id']}.json"), 'w'), separators=(',', ':'))
    for h in hands: print(h['id'], h['stack'], h['kind'], h['hero'], 'vs', h['villain'], h['hand'], h['board'], h['secs'], 's')
