"""Black-box native raw lifecycle checks with the actual Python audit as oracle."""
import json, pathlib, random, subprocess, sys, tempfile
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'skills/qiming/scripts'))
from qiming_core.constraint_audit import audit_constraints
from datetime import date

def row(i, **overrides):
    return dict(dict(id=str(i), kind='preference', scope='s', key='k', value=None), **overrides)

def main(binary):
    cases=[[], [row(0)], [row(0,kind='temporary',expires_at='2026-12-30'),row(1,kind='hard',expires_at='2026-12-30'),row(2,kind='hypothesis',expires_at='2026-12-31')]]
    for status in ['active','inactive',None,False,[],{},1]:
      for kind in ['hard','temporary','preference','hypothesis']:
        for expiry in [None,'2026-12-30','2026-12-31','2027-01-01','invalid','20261230','2026-W53-3','2026W533','2026-W53','2026W53']:
          cases.append([row(0,status=status,kind=kind,expires_at=expiry)])
    for ev in [False,True,None,0,-0.0,1,-1,1e-100,0.0,'',' ',[],[None],{}, {'x':None},10**100]:
        cases.append([row(1,evidence_ref=ev),row(2,kind='hard',evidence_ref=ev)])
    cases += [[row(0),row(0,status='inactive')],[row(0,id='\u00a0')],[row(0,kind='bogus')],[row(0,scope=3)], [row(0,key=None)], [row(0,expires_at=True)],[row(0,expires_at='2026-02-30')],[row(0,expires_at='0000-01-01')],[row(0,expires_at='9999-W52-7')], [row(0,expires_at='2025-W53-1')], [row(0,expires_at='2026-W01-1')], [row(0,expires_at='2026-W53-8')], [row(0,expires_at='2026-W00')], [dict(id='a',kind='hard',scope='s',key='k',status='inactive')], {}, [None], [row(0),False]]
    # Date spellings include ISO week/year boundaries, leap days, and compact dates.
    for yr in [1,4,99,400,1900,2000,2025,2026,2027,9999]:
        for wk in [0,1,52,53,54]:
            for weekday in [0,1,7,8]:
                for form in (f'{yr:04d}-W{wk:02d}-{weekday}',f'{yr:04d}W{wk:02d}{weekday}'):
                    cases.append([row(0,kind='temporary',expires_at=form)])
        for m,d in [(2,29),(12,31),(1,1),(0,1),(1,0),(13,2)]:
            for form in (f'{yr:04d}-{m:02d}-{d:02d}',f'{yr:04d}{m:02d}{d:02d}'):
                cases.append([row(0,kind='temporary',expires_at=form)])
    rng=random.Random(20270101)
    for i in range(25):
        cases.append([row(j, kind=rng.choice(['hard','temporary','preference','hypothesis']),status=rng.choice(['active','active','inactive']),expires_at=rng.choice([None,'2026-12-29','2026-12-31','2027-01-05']),evidence_ref=rng.choice([None,'x',[],{}])) for j in range(rng.randrange(1,50))])
    raw_cases = [
        '[{"id":"a","id":"b","kind":"preference","scope":"s","key":"k","value":null}]',
        '[{"id":"a","kind":"preference","scope":"s","key":"k","value":0,"evidence_ref":1e-999}]',
        '[{"id":"a","kind":"preference","scope":"s","key":"k","value":0,"evidence_ref":1e999}]',
        '[{"id":"a","kind":"preference","scope":"s","key":"k","value":0,"evidence_ref":false,"evidence_ref":"yes"}]',
    ]
    failures=[]
    with tempfile.TemporaryDirectory() as d:
        m=pathlib.Path(d)/'manifest.json';m.write_text(json.dumps({'protocol':'qiming.workspace/1','state':'ready'}))
        payloads = [json.dumps(r, ensure_ascii=False) for r in cases] + raw_cases
        for i,payload in enumerate(payloads):
            records=json.loads(payload)
            try:
                a=audit_constraints(m,records,'2026-12-31')['result'];want={k:a[k] for k in ('expired_temporary','review_hard','missing_evidence')};want['included_ids']=[r['id'] for r in records if r.get('status','active')=='active' and r['id'] not in a['expired_temporary']]
            except (ValueError,TypeError): want=None
            p=subprocess.run([binary,'audit-lifecycle','2026-12-31'],input=payload,capture_output=True,text=True)
            try: got=json.loads(p.stdout) if p.returncode==0 else None
            except ValueError: got='not-json'
            if got!=want or (want is None and p.returncode==0): failures.append((i,want,got,p.returncode,records[:1] if isinstance(records,list) else records))
    malformed=['{','[','[{}]','[null]','[1]','[] trailing']
    for bad in malformed:
        p=subprocess.run([binary,'audit-lifecycle','2026-12-31'],input=bad,capture_output=True,text=True)
        if p.returncode==0: failures.append(('malformed',bad,p.stdout))
    total=len(cases)+len(raw_cases)+len(malformed)
    if failures:
        for f in failures[:8]: print(f)
        print(f'{len(failures)} failures / {total}');return 1
    print(f'{total}/{total} raw lifecycle cases passed');return 0
if __name__=='__main__':raise SystemExit(main(sys.argv[1]))
