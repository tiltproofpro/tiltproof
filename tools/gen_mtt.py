"""Generate one pre-solved TiltProof MTT hand (8-max, big blind ante, 12-50BB). Usage: FTT_CHARTS=mtt_charts.json python3 gen_mtt.py SEED OUTFILE [RUNNER]"""
import json, random, subprocess, sys, time
from ranges import CH, weights, size, to_str, mult
RUNNER = sys.argv[3] if len(sys.argv) > 3 else '/home/claude/ftt/solver/runner/target/release/runner'
POS = ['UTG','UTG+1','LJ','HJ','CO','BTN','SB','BB']            # preflop order
POST = ['SB','BB','UTG','UTG+1','LJ','HJ','CO','BTN']           # postflop order (first = OOP)
RANKS = 'AKQJT98765432'; SUITS = 'cdhs'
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
            # SRP
            if call:
                out.append(('SRP', o, c, wr*sum(call[h]*ncombo(h) for h in call)/1326**2))
            # 3BP: c 3-bets, o calls
            t3 = f'{o} vs {c} · 3-Bet'
            if tb and exists(stack, t3):
                oc = clean(mult(rfi, weights(stack, t3, 'call')))
                out.append(('3BP', o, c, sum(oc[h]*ncombo(h) for h in oc)*sum(tb[h]*ncombo(h) for h in tb)/1326**2))
    return out

def build(stack, kind, o, c):
    rfi_size = size(stack, f'{o} · RFI', 'raise')
    if kind == 'SRP':
        r_o = clean(weights(stack, f'{o} · RFI', 'raise'))
        r_c = clean(weights(stack, f'{c} vs {o} · RFI', 'call'))
        put = rfi_size
    else:
        r_o = clean(mult(weights(stack, f'{o} · RFI', 'raise'), weights(stack, f'{o} vs {c} · 3-Bet', 'call')))
        r_c = clean(weights(stack, f'{c} vs {o} · RFI', 'raise'))
        put = size(stack, f'{c} vs {o} · RFI', 'raise')
    dead = 1 + (0.5 if 'SB' not in (o,c) else 0) + (1 if 'BB' not in (o,c) else 0)   # big blind ante = 1bb
    pot = 2*put + dead
    return r_o, r_c, rfi_size, put, pot

def sample_hand(rng, w, dead):
    items = []
    for h,x in w.items():
        for cmb in combos_of(h):
            if cmb[:2] in dead or cmb[2:] in dead: continue
            items.append((cmb, h, x))
    tot = sum(x for _,_,x in items); r = rng.random()*tot
    for cmb,h,x in items:
        r -= x
        if r <= 0: return cmb, h
    return items[-1][0], items[-1][1]

def chart_entry(stack, title, hand_class, line_action):
    c = CH[f'{stack}|{title}']
    return {'chart': title, 'actions': c['actions'], 'freq': c['grid'].get(hand_class, [0]*len(c['actions'])), 'line': line_action}

def run(spec):
    r = subprocess.run([RUNNER], input=json.dumps(spec), capture_output=True, text=True)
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

def gen(seed):
    rng = random.Random(seed)
    stack = rng.choice([12, 20, 30, 50])
    cands = spot_candidates(stack)
    want = '3BP' if rng.random() < 0.35 else 'SRP'
    # 12BB charts have no 3-bet-call ranges (shove/fold); fall back to the other pot type instead of crashing
    pool = [x for x in cands if x[0] == want] or [x for x in cands if x[0] != want]
    kind, o, c, _ = rng.choices(pool, weights=[x[3] for x in pool])[0]
    r_o, r_c, rfi_size, put, pot = build(stack, kind, o, c)
    hero_is_o = rng.random() < 0.5
    hero, vil = (o, c) if hero_is_o else (c, o)
    r_h, r_v = (r_o, r_c) if hero_is_o else (r_c, r_o)
    hcards, hclass = sample_hand(rng, r_h, set())
    vcards, vclass = sample_hand(rng, r_v, {hcards[:2], hcards[2:]})
    deck = [r+s for r in RANKS for s in SUITS if r+s not in (hcards[:2],hcards[2:],vcards[:2],vcards[2:])]
    board = rng.sample(deck, 5)
    # preflop decisions for hero
    pre = []
    if kind == 'SRP':
        if hero_is_o: pre.append(chart_entry(stack, f'{o} · RFI', hclass, 'raise'))
        else: pre.append(chart_entry(stack, f'{c} vs {o} · RFI', hclass, 'call'))
    else:
        if hero_is_o:
            pre.append(chart_entry(stack, f'{o} · RFI', hclass, 'raise'))
            pre.append(chart_entry(stack, f'{o} vs {c} · 3-Bet', hclass, 'call'))
        else: pre.append(chart_entry(stack, f'{c} vs {o} · RFI', hclass, 'raise'))
    oop, ip = sorted([o, c], key=POST.index)
    hero_p = 0 if hero == oop else 1
    r_oop, r_ip = (r_o, r_c) if oop == o else (r_c, r_o)
    eff = stack - put
    U = lambda bb: int(round(bb*10))
    base = dict(oop_range=to_str(r_oop), ip_range=to_str(r_ip), flop=''.join(board[:3]), turn=board[3], river=board[4],
                pot=U(pot), stack=U(eff), hero=hero_p, hero_hand=hcards, villain_hand=vcards)
    t0 = time.time()
    flop, err = run(dict(base, mode='flop', hero_min=0.03, iters=500, target_pct=1.0,
        flop_bets='33%, 75%', flop_raises='3x', turn_bets='66%', turn_raises='', river_bets='75%', river_raises=''))
    turns = []
    for e in flop['exits']:
        if U(eff) - (e['pot']-U(pot))//2 <= 0:
            turns.append({'pot': e['pot'], 'allin': True}); continue
        t, _ = run(dict(base, mode='turn', hero_min=0.03, iters=600, target_pct=0.5, oop_range=e['oop'], ip_range=e['ip'],
            pot=e['pot'], stack=U(eff) - (e['pot']-U(pot))//2,
            flop_bets='', flop_raises='', turn_bets='50%, 100%', turn_raises='3x', river_bets='33%, 75%, 125%', river_raises='3x'))
        turns.append({'pot': e['pot'], 'tree': compact(t['tree']), 'expl': round(t['expl'], 2)})
    return {
        'id': seed, 'stack': stack, 'kind': kind, 'fmt': 'mtt', 'ante': 1, 'opener': o, 'other': c, 'hero': hero, 'villain': vil,
        'heroIP': hero_p == 1, 'hand': hcards, 'vhand': vcards, 'board': board,
        'open': rfi_size, 'put': put, 'pot': pot, 'eff': eff, 'pre': pre,
        'flop': compact(flop['tree']), 'flopExpl': round(flop['expl'], 2), 'turns': turns,
        'secs': round(time.time()-t0)}

if __name__ == '__main__':
    h = gen(int(sys.argv[1]))
    json.dump(h, open(sys.argv[2], 'w'), separators=(',', ':'))
    print(h['id'], h['stack'], h['kind'], h['hero'], 'vs', h['villain'], h['hand'], h['board'], h['secs'], 's')
