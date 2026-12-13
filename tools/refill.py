"""One-command library refill for TiltProof: build the solver, solve, check accuracy, pack, commit, push.

usage: python3 tools/refill.py cash|mtt [--solves 25] [--k 4] [--cap 2000] [--no-push]

Run it from a clone of tiltproofpro/tiltproof. It is safe to run again after it stops: work in progress is kept in
~/tp_work and solved hands are not redone. It ends by printing exactly one line that starts with
  DONE      hands were added (or none passed) - finished
  NOTHING   the library is already at the cap - finished
  CONTINUE  the --minutes budget ran out mid-plan - run the same command again (it resumes; nothing is pushed yet)
Anything else (a crash or a timeout) means: run the same command again.

--minutes M lets each call fit a short tool timeout (scheduled runs have no background commands): no new solve
starts once M minutes have passed. Hands are gated, packed and pushed only after the whole plan is finished.

Accuracy: every hand must pass check_hands.py (flop solve <= 1.0% of the pot exploitable, every turn re-solve <= 0.5%,
well-formed tree). Hands that fail are set aside in ~/tp_work/<fmt>/rejected and are never committed or pushed.
"""
import argparse, glob, json, math, os, shutil, subprocess, sys, time

TOOLS = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(TOOLS)
WORK = os.path.expanduser('~/tp_work')
RUNNER_DIR = os.path.join(WORK, 'runner')
RUNNER = os.path.join(RUNNER_DIR, 'target', 'release', 'runner')

def sh(cmd, cwd=None, env=None, check=True, timeout=None):
    r = subprocess.run(cmd, cwd=cwd, env=env, text=True, capture_output=True, timeout=timeout)
    if check and r.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)} failed:\n{r.stdout[-1500:]}\n{r.stderr[-1500:]}")
    return r

def log(msg): print(time.strftime('%H:%M:%S'), msg, flush=True)

def build_solver():
    """Clone postflop-solver and build the runner from tools/main.rs (rebuilt only when main.rs or Cargo.toml change)."""
    os.makedirs(WORK, exist_ok=True)
    ps = os.path.join(WORK, 'postflop-solver')
    if not os.path.isdir(os.path.join(ps, 'src')):
        shutil.rmtree(ps, ignore_errors=True)
        sh(['git', 'clone', '--depth', '1', 'https://github.com/b-inary/postflop-solver', ps])
    os.makedirs(os.path.join(RUNNER_DIR, 'src'), exist_ok=True)
    src = open(os.path.join(TOOLS, 'main.rs')).read() + open(os.path.join(TOOLS, 'Cargo.toml')).read()
    stamp = os.path.join(RUNNER_DIR, 'built_from.txt')
    if os.path.exists(RUNNER) and os.path.exists(stamp) and open(stamp).read() == src:
        return
    shutil.copy(os.path.join(TOOLS, 'Cargo.toml'), os.path.join(RUNNER_DIR, 'Cargo.toml'))
    shutil.copy(os.path.join(TOOLS, 'main.rs'), os.path.join(RUNNER_DIR, 'src', 'main.rs'))
    env = dict(os.environ, RUSTFLAGS='-A dangerous_implicit_autorefs -C target-cpu=native')
    log('building solver (a few minutes the first time)')
    sh(['cargo', 'build', '--release'], cwd=RUNNER_DIR, env=env)
    open(stamp, 'w').write(src)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('fmt', choices=['cash', 'mtt'])
    ap.add_argument('--solves', type=int, default=25)   # solves per run
    ap.add_argument('--k', type=int, default=4)         # hands per solve
    ap.add_argument('--cap', type=int, default=2000)    # library size limit
    ap.add_argument('--no-push', action='store_true')
    ap.add_argument('--minutes', type=float, default=0)   # 0 = no budget; else stop starting solves after this
    ap.add_argument('--solve-timeout', type=int, default=1800)
    a = ap.parse_args()
    t_start = time.time()

    pre = 'mtt/' if a.fmt == 'mtt' else ''
    man_path = os.path.join(REPO, pre + 'manifest.json')
    charts = os.path.join(REPO, pre + 'charts.json')
    gen = os.path.join(TOOLS, 'gen_mtt.py' if a.fmt == 'mtt' else 'gen.py')
    git = ['git', '-c', 'user.name=Claude', '-c', 'user.email=noreply@anthropic.com']
    # a previous run packed hands but stopped before committing: commit them now (they already passed the gate)
    dirty = sh(['git', 'status', '--porcelain', '--', pre + 'manifest.json', pre + 'hands'], cwd=REPO).stdout.strip()
    if dirty:
        sh(['git', 'add', '--', pre + 'manifest.json', pre + 'hands'], cwd=REPO)
        sh(git + ['commit', '-m', f'Add solved {"MTT " if pre else ""}hands (recovered from an interrupted run)'], cwd=REPO)
        log('committed hands packed by an interrupted run')
    man = json.load(open(man_path))
    ids = man['ids']; total = len(ids)
    if total >= a.cap:
        print(f'NOTHING to do: the {a.fmt} library has {total} hands (cap {a.cap}).'); return

    # plan: which ids each solve fills. Kept on disk so a re-run continues the same plan.
    wdir = os.path.join(WORK, a.fmt); hands_dir = os.path.join(wdir, 'hands'); os.makedirs(hands_dir, exist_ok=True)
    plan_path = os.path.join(wdir, 'plan.json')
    start = ((max(ids) + 24) // 25) * 25 + 1 if ids else 1   # next chunk boundary (pack_append.py needs this)
    plan = json.load(open(plan_path)) if os.path.exists(plan_path) else None
    if not plan or plan['start'] != start or plan['k'] != a.k or plan['total'] != total:
        room = a.cap - total
        n = min(a.solves, math.ceil(room / a.k))
        solves = []
        for s in range(n):
            k = min(a.k, room - s * a.k)
            if k > 0: solves.append({'first': start + s * a.k, 'k': k, 'tries': 0})
        plan = {'start': start, 'k': a.k, 'total': total, 'solves': solves}
        shutil.rmtree(hands_dir, ignore_errors=True); os.makedirs(hands_dir)
        shutil.rmtree(os.path.join(wdir, 'rejected'), ignore_errors=True)
        json.dump(plan, open(plan_path, 'w'))
    log(f'{a.fmt}: library {total}, this run fills ids {plan["solves"][0]["first"]}..{plan["solves"][-1]["first"] + plan["solves"][-1]["k"] - 1}')

    build_solver()
    env = dict(os.environ, FTT_CHARTS=charts, PYTHONPATH=TOOLS)
    for i, sv in enumerate(plan['solves']):
        want = [os.path.join(hands_dir, f'h{sv["first"] + j}.json') for j in range(sv['k'])]
        if all(os.path.exists(f) for f in want) or sv['tries'] >= 2:
            continue
        if a.minutes and time.time() - t_start > a.minutes * 60:
            left = sum(1 for s2 in plan['solves'] if not os.path.exists(os.path.join(hands_dir, f'h{s2["first"]}.json')) and s2['tries'] < 2)
            print(f'CONTINUE: {left} of {len(plan["solves"])} solves left; run the same command again.'); return
        sv['tries'] += 1; json.dump(plan, open(plan_path, 'w'))
        seed = sv['first']
        t0 = time.time()
        try:
            sh([sys.executable, gen, str(seed), hands_dir, RUNNER, '--k', str(sv['k']), '--first-id', str(sv['first'])],
               env=env, timeout=a.solve_timeout)
            log(f'solve {i + 1}/{len(plan["solves"])}: ids {sv["first"]}-{sv["first"] + sv["k"] - 1} in {round(time.time() - t0)}s')
        except Exception as e:
            log(f'solve {i + 1} failed (try {sv["tries"]}): {str(e)[-300:]}')
            for f in want:
                if os.path.exists(f): os.remove(f)
    # accuracy gate: failing hands are moved to rejected/ and never packed
    rej_dir = os.path.join(wdir, 'rejected')
    r = sh([sys.executable, os.path.join(TOOLS, 'check_hands.py'), hands_dir, '--reject-dir', rej_dir], check=False)
    gate = json.loads(r.stdout.strip().splitlines()[-1])
    skipped = sum(1 for sv in plan['solves'] if sv['tries'] >= 2 and not os.path.exists(os.path.join(hands_dir, f'h{sv["first"]}.json')))
    log(f'accuracy gate: {gate["passed"]} passed, {gate["failed"]} rejected {gate["failures"] if gate["failed"] else ""}')
    if gate['passed'] == 0:
        print(f'DONE: no hands passed the accuracy gate, nothing pushed ({gate["failed"]} rejected, {skipped} solves failed).')
        os.remove(plan_path); return

    out = json.loads(sh([sys.executable, os.path.join(TOOLS, 'pack_append.py'), man_path, hands_dir, os.path.join(REPO, pre.rstrip('/') or '.')]).stdout.strip().splitlines()[-1])
    files = [os.path.join(pre, f) for f in out['files']]
    label = 'MTT hands' if a.fmt == 'mtt' else 'hands'
    msg = f'Add {out["added"]} solved {label} (total {out["total"]})'
    sh(['git', 'add'] + files, cwd=REPO)
    sh(git + ['commit', '-m', msg + '\n\nEvery hand passed tools/check_hands.py (flop <= 1.0% of pot, turn <= 0.5%).\n\nCo-Authored-By: Claude <noreply@anthropic.com>'], cwd=REPO)
    if not a.no_push:
        p = sh(['git', '-c', 'push.negotiate=true', 'push', 'origin', 'HEAD:main'], cwd=REPO, check=False)
        if p.returncode != 0:   # main moved on (e.g. a site change): replay this commit on top and push again
            sh(['git', 'fetch', '--depth=50', 'origin', 'main'], cwd=REPO)
            sh(['git', 'rebase', 'origin/main'], cwd=REPO)
            sh(['git', '-c', 'push.negotiate=true', 'push', 'origin', 'HEAD:main'], cwd=REPO)
    # clear the work folder for the next run
    shutil.rmtree(hands_dir, ignore_errors=True); os.remove(plan_path)
    print(f'DONE: {msg}{"" if not a.no_push else " (not pushed: --no-push)"}; {gate["failed"]} rejected by the accuracy gate, {skipped} solves failed.')

if __name__ == '__main__':
    main()
