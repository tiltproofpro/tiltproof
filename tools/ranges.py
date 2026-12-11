import json
import os
CH=json.load(open(os.environ.get('FTT_CHARTS','/home/claude/ftt/charts.json')))
def act_index(chart, kind):
    names=chart['actions']
    for i,n in enumerate(names):
        if kind=='call' and n=='Call': return i
        if kind=='raise' and (n.startswith('Raise')): return i
        if kind=='allin' and n.startswith('Allin'): return i
    return None
def weights(stack,title,kind):
    c=CH[f'{stack}|{title}']; i=act_index(c,kind)
    if i is None: return {}
    return {h:f[i] for h,f in c['grid'].items() if f[i]>0}
def size(stack,title,kind='raise'):
    c=CH[f'{stack}|{title}']; i=act_index(c,kind)
    return float(c['actions'][i].split()[1].replace('bb','')) if i is not None else None
def mult(a,b): return {h:a[h]*b[h] for h in a if h in b and a[h]*b[h]>0}
def to_str(w): return ','.join(f'{h}:{min(1,round(x,3))}' for h,x in w.items() if x>=0.01)
