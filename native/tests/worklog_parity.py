"""Cross-check the native qiming log/log_event against the compatibility reference.
Usage: python3 worklog_parity.py /path/to/qiming /path/to/old/qiming.py
All workspaces and subprocesses stay in the temporary test directory.
"""
import hashlib, json, os, pathlib, subprocess, sys, tempfile
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor
P=pathlib.Path
binary,old=sys.argv[1:3]
sys.path.insert(0,str(P(old).resolve().parent))
from qiming_core.transactions import reconcile
from qiming_core.journal import plan_fingerprint
checks=[]
def check(n,v):
    assert v,n
    checks.append(n)
def workspace(root):
    ctl=root/'.qiming';ctl.mkdir(parents=True);m=ctl/'workspace.json'
    m.write_text(json.dumps({'protocol':'qiming.workspace/1','workspace_id':'ws_test','state':'ready','profile':'profile.json','roots':{'project':{'location':'..','access':'read-write'}}}))
    (ctl/'profile.json').write_text(json.dumps({'protocol':'qiming.profile/1','collections':{'work':{'root':'project','directory':'work','codec':'json','pattern':'**/*.json','exclude':['private/**']}},'mappings':{}}))
    t=root/'work'/'record.json';t.parent.mkdir();t.write_text(json.dumps({'id':'rec1','type':'work','label':'项目一','meta':[{'a':2}]}));t.chmod(0o640)
    return m,t
def req(m, eid='evt-1', summary='checked 好'):
    return {'protocol':'qiming.tool/1','workspace_manifest':str(m),'request_id':'note1','op':'log_event','args':{'intent_ref':None,'work_ref':{'kind':'file','root':'project','path':'work/record.json'},'event':{'id':eid,'kind':'action','summary':summary,'observed_at':'2026-10-01T10:00:00Z'}}}
def call(cmd,r):
    proc=subprocess.run(cmd+['--stdin'],input=json.dumps(r),capture_output=True,text=True,timeout=10)
    assert proc.stdout,(proc.returncode,proc.stderr)
    return proc.returncode,json.loads(proc.stdout)
def diag(output):return (output[0],output[1]['status'],[x['code'] for x in output[1]['diagnostics']])
def sha(b):return hashlib.sha256(b).hexdigest()
with tempfile.TemporaryDirectory() as d:
    r=P(d); ma,ta=workspace(r/'native');mb,tb=workspace(r/'python')
    cmds=[[binary],[sys.executable,old]]
    def pair(make):
        rs=[]
        for cmd,m in zip(cmds,[ma,mb]):rs.append(call(cmd,make(m)))
        return rs
    orig=ta.read_bytes()
    a,b=pair(req);check('first status matches',diag(a)==diag(b)==(0,'ok',[]))
    check('unknown fields and byte parity',ta.read_bytes()==tb.read_bytes())
    check('mode preserved',ta.stat().st_mode&0o777==0o640)
    check('actual SHA changed',a[1]['changed']==[{'path':str(ta),'before_sha256':sha(orig),'after_sha256':sha(ta.read_bytes())}])
    jf=P(a[1]['result']['journal_ref']);j=json.loads(jf.read_text())
    check('legacy journal fingerprint',j['plan_fingerprint']==plan_fingerprint(j['plan']))
    check('byte backup',P(j['backups'][0]).read_bytes()==orig)
    check('legacy inspector',reconcile(ma,jf,'inspect')['result']['targets']==['desired'])
    def retry(m):
        z=req(m);z['args']['expected_sha256']=sha(orig);z['args']['event']['observed_at']='2026-10-01T10:01:00Z';return z
    a,b=pair(retry);check('retry before expected SHA check',a[1]['result']==b[1]['result']=={'event_id':'evt-1','already_recorded':True})
    def scenario(n,change):
        def mk(m):
            z=req(m,'evt-2');change(z['args']);return z
        previous=ta.read_bytes();a,b=pair(mk);check(n,diag(a)==diag(b) and diag(a)[0]!=0 and ta.read_bytes()==previous)
    scenario('stale writer',lambda x:x.update(expected_sha256=sha(orig)))
    scenario('literal bad fingerprint',lambda x:x.update(expected_sha256='~'))
    scenario('duplicate id with different content',lambda x:x['event'].update(id='evt-1',summary='other'))
    scenario('excluded subtree',lambda x:x['work_ref'].update(path='work/private/note.json'))
    scenario('parent escape',lambda x:x['work_ref'].update(path='../outside.json'))
    scenario('unrelated collection',lambda x:x['work_ref'].update(path='notes/n.json'))
    scenario('secret never written',lambda x:x['event'].update(summary='key sk-'+'a1B2'*12))
    scenario('timezone missing',lambda x:x['event'].update(observed_at='2026-10-01T10:00:00'))
    scenario('kind invalid',lambda x:x['event'].update(kind='alien'))
    scenario('extra event fields',lambda x:x['event'].update(extra=1))
    scenario('newline',lambda x:x['event'].update(summary='line\ntwo'))
    scenario('event id invalid',lambda x:x['event'].update(id='a/b'))
    scenario('work missing',lambda x:x['work_ref'].update(path='work/missing.json'))
    nc=ma.parent;pc=mb.parent
    for c in [nc,pc]:(c/'migration.json').write_text('{}')
    scenario('migration marker',lambda x:None)
    for c in [nc,pc]:(c/'migration.json').unlink()
    for c in [nc,pc]:(c/'operations/.lock').write_text('{"host":"other-host","pid":123,"run_id":"another"}')
    scenario('foreign operation lock',lambda x:None)
    for c in [nc,pc]:(c/'operations/.lock').unlink()
    check('legacy rollback of native write',reconcile(ma,jf,'rollback')['status']=='ok' and ta.read_bytes()==orig)
    with ThreadPoolExecutor(max_workers=5) as pool:
        results=list(pool.map(lambda _:call([binary],req(ma,'race','once')),range(10)))
    check('concurrent duplicate event appended once',len(json.loads(ta.read_bytes())['events'])==1 and any(rc==0 for rc,_ in results))
    s=subprocess.run([binary,'log','work/record.json','from CLI','--workspace-manifest',str(ma),'--event-id','cli-1'],capture_output=True,text=True)
    check('CLI shortcut including default intent',s.returncode==0 and json.loads(s.stdout)['result']['event_id']=='cli-1')
    check('lock released',not (nc/'operations/.lock').exists())
    # With the target's parent read-only the native writer can stage and journal,
    # but cannot replace the target. Use the legacy public wire contract to recover.
    oldbytes=ta.read_bytes(); ta.parent.chmod(0o555)
    try:
        fail=call([binary],req(ma,'after-interruption'))
        check('real failed replacement returns partial',diag(fail)==(4,'partial',['RECOVERY_REQUIRED']))
        broken=P(fail[1]['result']['journal_ref'])
        check('failed write preserved original',ta.read_bytes()==oldbytes)
        check('interrupted stage and journal preserved',reconcile(ma,broken,'inspect')['result']['targets']==['old'])
    finally:
        ta.parent.chmod(0o755)
    check('legacy resumes native interruption',reconcile(ma,broken,'resume')['status']=='ok' and json.loads(ta.read_bytes())['events'][-1]['id']=='after-interruption')
    check('rollback after resume restores exact bytes',reconcile(ma,broken,'rollback')['status']=='ok' and ta.read_bytes()==oldbytes)
    for manifest,tgt,cmd in [(ma,ta,[binary]),(mb,tb,[sys.executable,old])]:
        pf=manifest.parent/'profile.json';profile=json.loads(pf.read_text());profile['collections']['work']['pattern']='**/[a-z]*.json';pf.write_text(json.dumps(profile))
        out=call(cmd,req(manifest,'charclass'))
        check('bracket range '+('native' if manifest==ma else 'reference'),diag(out)==(0,'ok',[]))
    print(f'{len(checks)} checks passed: '+', '.join(checks))

