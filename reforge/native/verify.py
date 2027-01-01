#!/usr/bin/env python3
"""Independent external oracle; the observed receipt input stays on this device."""
import json
import random
import statistics
import subprocess
import sys
from pathlib import Path

binary = Path(sys.argv[1]).resolve()
receipt = Path(sys.argv[2]) if len(sys.argv) > 2 else None
MAX = (1 << 64) - 1

def pair(model, old, new, total=5, case='fixture', old_cost=100, new_cost=90):
    return dict(model=model, baseline=dict(cases=case, passed=old, total=total, elapsed_ns=old_cost),
                candidate=dict(cases=case, passed=new, total=total, elapsed_ns=new_cost))

def oracle(rows):
    if not rows or len({r['model'] for r in rows}) != len(rows):
        return None
    for r in rows:
        a, b = r['baseline'], r['candidate']
        if not r['model'] or not a['cases'] or a['cases'] != b['cases'] or not a['total'] or a['total'] != b['total'] or not 0 <= a['passed'] <= a['total'] or not 0 <= b['passed'] <= b['total']:
            return None
    equal = [r for r in rows if r['baseline']['passed'] == r['candidate']['passed'] > 0]
    elapsed = [sum(r[key]['elapsed_ns'] for r in equal) for key in ('baseline', 'candidate')]
    if any(n > MAX for n in elapsed):
        return None
    if any(r['candidate']['passed'] < r['baseline']['passed'] for r in rows):
        return 'baseline'
    if any(r['candidate']['passed'] > r['baseline']['passed'] for r in rows) or elapsed[1] < elapsed[0]:
        return 'candidate'
    return 'baseline'

def check(rows):
    expected = oracle(rows)
    p = subprocess.run([binary, 'compare'], input=json.dumps(rows), capture_output=True, text=True)
    got = p.stdout.strip() if p.returncode == 0 else None
    assert got == expected, (rows, expected, p.returncode, p.stdout, p.stderr)
    return got

fixtures = [[], [pair('x',0,0)], [pair('x',1,0)], [pair('x',0,1)], [pair('x',1,1)],
            [pair('a',2,1),pair('b',1,5)], [pair('a',0,0,old_cost=100000),pair('b',1,1,old_cost=10,new_cost=11)],
            [pair('a',1,1,old_cost=MAX),pair('b',1,1)], [pair('x',1,1),pair('x',2,3)],
            [pair('x',6,5)], [pair('',1,2)]]
for mutation in ('cases','total'):
    p = pair('x',1,1)
    p['candidate'][mutation] = 'different' if mutation == 'cases' else 6
    fixtures.append([p])
for f in fixtures:
    check(f)
rng = random.Random(20270102)
for _ in range(64):
    rows = []
    for i in range(rng.randrange(1,5)):
        total = rng.randrange(1,21)
        rows.append(pair(str(i),rng.randrange(total+1),rng.randrange(total+1),total=total,
                         old_cost=rng.randrange(1000),new_cost=rng.randrange(1000)))
    check(rows)
print(f'synthetic independent oracle: {len(fixtures)+64}/{len(fixtures)+64}')
if receipt:
    raw = json.loads(receipt.read_text())
    rows = []
    # Real recorded same-workload bound status and timed samples, not a new experiment.
    n = len(raw['old'])
    assert n == len(raw['new']) and n > 0
    old, new = raw['old'], raw['new']
    total_passed = [sum(x['status']=='bound' for x in group) for group in (old,new)]
    ns = [round(statistics.median(x['ms'] for x in group)*1e6) for group in (old,new)]
    rows.append(pair('observed-host-check',*total_passed,total=n,case='same-workload-receipt',old_cost=ns[0],new_cost=ns[1]))
    result = check(rows)
    print(json.dumps(dict(observed_receipt=dict(baseline_passed=total_passed[0],candidate_passed=total_passed[1],total=n,baseline_median_ns=ns[0],candidate_median_ns=ns[1],decision=result),note='Historical local measurements; neither a blinded holdout nor causal whole-project speed evidence.')))
