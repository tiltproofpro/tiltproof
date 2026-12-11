"""Generate pre-solved TiltProof MTT hands (8-max, big blind ante, 12-50 BB).
Usage: FTT_CHARTS=<repo>/mtt/charts.json python3 gen_mtt.py SEED OUTFILE.json [RUNNER]            one hand, id = SEED
       FTT_CHARTS=<repo>/mtt/charts.json python3 gen_mtt.py SEED OUTDIR [RUNNER] --k 4 --first-id N  K hands from one solve"""
import sys
from gen_common import cli
RUNNER = '/home/claude/ftt/solver/runner/target/release/runner'
if __name__ == '__main__':
    cli('mtt', RUNNER, sys.argv[1:])
