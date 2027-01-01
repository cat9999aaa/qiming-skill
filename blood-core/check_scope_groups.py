"""Compare native normalized registry grouping and ID checks to the Python audit.
The adapter canonicalizes original JSON and determines group eligibility; the
Blood command performs scope/key grouping itself, retaining original ID order.
"""
import json
import pathlib
import random
import subprocess
import sys
import tempfile
from datetime import date

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'skills/qiming/scripts'))
from qiming_core.constraint_audit import audit_constraints


def rule(rid, scope, key, value, **kw):
    return dict(id=rid, scope=scope, key=key, value=value, kind='preference', **kw)


def normalize(records):
    return [dict(id=r['id'], scope=r['scope'], key=r['key'], value=json.dumps(r['value'], ensure_ascii=False, sort_keys=True),
                 included=r.get('status', 'active') == 'active' and not (r.get('kind') == 'temporary' and r.get('expires_at') is not None and date.fromisoformat(r['expires_at']) < date(2026, 12, 31))) for r in records]


def main(binary):
    valid = [[], [rule('a','s','k',1)],
             [rule('a','scope','k',1),rule('b','other','k',2),rule('c','scope','k',1),rule('d','other','k',True)],
             [rule('f','a:b','c',1),rule('g','a','b:c',2),rule('h','a:b','c',2)],
             [rule('i','中文🔴','a\n\t', {'b':2,'a':1}),rule('j','中文🔴','a\n\t', {'a':1,'b':2})],
             [rule('a','s','k',1,status='inactive'),rule('b','s','k',2),rule('c','s','k',2)],
             [dict(rule('a','s','k',1),kind='temporary',expires_at='2026-12-30'),rule('b','s','k',2)],
             [rule('a','s','k',1),rule('b','s','k',True),rule('c','s','k',1),rule('d','s','other',1),rule('e','s','other',2)],
             [rule(' id ',' scope ','k',1),rule('id','scope','k',2)],
             [rule('s1','0','1',1),rule('s2','0','1',1.0),rule('s3','0','1',1)]]
    rng=random.Random(20270101)
    keys=[('scope1','key1'),('scope1','key2'),('s:k','x'),('s','k:x'),('中文','\nkey')]
    vals=[0,False,1,1.0,'甲',None,[],{'a':2,'b':1}]
    for i in range(30):
        valid.append([rule(str(j),*rng.choice(keys),rng.choice(vals),status=rng.choice(['active','active','inactive'])) for j in range(rng.randrange(0,40))])
    invalid = [[rule('a','s','k',1),rule('a','s','k',2,status='inactive')], [rule('','s','k',1)], [rule('a',' ','k',1)], [rule('a','s','\t\n',1)], [rule('a','\u00a0','k',1)], [rule('a','s','\u3000',1)], [rule('a','s','k',1),rule('a','other','key',2)]]
    # Python treats these codepoints as whitespace (including 0x1c..0x1f).
    whites = [cp for cp in range(0x110000) if chr(cp).isspace()]
    invalid.extend([rule('id', chr(cp), 'key', 1)] for cp in whites)
    valid.extend([rule('id', chr(cp)+'x'+chr(cp), 'key', 1)] for cp in whites)
    valid.extend([[rule('id', '\u200b', 'key', 1)], [rule('id','\ufeff','key',1)]])
    valid.append([rule(str(i),'scope-'+str(i%113),'key-'+str(i%17),i%5) for i in range(2000)])
    failures=[]
    with tempfile.TemporaryDirectory() as d:
        m=pathlib.Path(d)/'manifest.json';m.write_text(json.dumps({'protocol':'qiming.workspace/1','state':'ready'}))
        for i,records in enumerate(valid+invalid):
            try:
                out=audit_constraints(m,records,'2026-12-31')['result']; want={k:out[k] for k in ('conflicting_keys','redundant_keys')}
            except ValueError:
                want=None
            payload=json.dumps(normalize(records),ensure_ascii=False)
            argv=[binary,'audit-groups',payload] if i % 2 and len(payload.encode()) < 100000 else [binary,'audit-groups']
            p=subprocess.run(argv,input=None if len(argv)==3 else payload,capture_output=True,text=True)
            try: got=json.loads(p.stdout) if p.returncode==0 else None
            except ValueError: got='not-json'
            if want!=got or (want is None and p.returncode==0): failures.append((i,want,got,p.returncode))
    bad_normalized = ['{', '{}', '[null]', '[{"id":"a","scope":"s","key":"k","value":"1"}]',
                      '[{"id":0,"scope":"s","key":"k","value":"1","included":true}]',
                      '[{"id":"a","scope":"s","key":"k","value":"1","included":"true"}]']
    for i,payload in enumerate(bad_normalized):
        p=subprocess.run([binary,'audit-groups'],input=payload,capture_output=True,text=True)
        if p.returncode==0: failures.append(('malformed normalized',i,p.stdout))
    total=len(valid)+len(invalid)+len(bad_normalized)
    if failures:
        for f in failures[:6]:print(f)
        print(f'{len(failures)} failures / {total}');return 1
    print(f'{total}/{total} normalized group and ID cases passed');return 0


if __name__=='__main__':raise SystemExit(main(sys.argv[1]))
