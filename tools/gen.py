"""Generate pre-solved TiltProof cash hands (8-max, 100/200 BB).
Usage: python3 gen.py SEED OUTFILE.json [RUNNER]                 one hand, id = SEED
       python3 gen.py SEED OUTDIR [RUNNER] --k 4 --first-id N    K hands from one solve, ids N..N+K-1 (OUTDIR/hN.json)
Needs FTT_CHARTS pointing at the repo's charts.json (see ranges.py)."""
import sys
from gen_common import cli
RUNNER = '/home/claude/ftt/solver/runner/target/release/runner'
if __name__ == '__main__':
    cli('cash', RUNNER, sys.argv[1:])
