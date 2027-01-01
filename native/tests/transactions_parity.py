"""Run native and legacy qiming.tool/1 transactions on temporary workspaces only."""
import hashlib,json,os,sys,subprocess,tempfile
from pathlib import Path as P
native=[sys.argv[1]];legacy=[sys.executable,sys.argv[2]];count=0
def check(label,condition):
    global count
    if not condition:raise AssertionError(label)
    count+=1
def h(x):return hashlib.sha256(x).hexdigest()
def send(cmd,m,op,**args):
    request=dict(protocol='qiming.tool/1',request_id='test',op=op,workspace_manifest=str(m),args=args)
    p=subprocess.run(cmd+['--stdin'],input=json.dumps(request),capture_output=True,text=True,timeout=10)
    if not p.stdout:raise RuntimeError((op,p.returncode,p.stderr))
    v=json.loads(p.stdout);return v
def code(x):return x['diagnostics'][0]['code'] if x['diagnostics'] else ''
def ok(x):assert x['status']=='ok',x;return x['result']
def setup(path):
    base=path/'.qiming';base.mkdir(parents=True);m=base/'workspace.json'
    m.write_text(json.dumps(dict(protocol='qiming.workspace/1',workspace_id='test',state='ready',profile='profile.json',roots=dict(project=dict(location='..',access='read-write')))))
    pf=base/'profile.json';pf.write_text(json.dumps(dict(protocol='qiming.profile/1',collections={},mappings={})))
    return m,pf
def ref(path):return dict(kind='file',root='project',path=path)
def change(kind,name,old,stage,data):
    return dict(action=kind,target=ref(name),expected_sha256=h(old) if old is not None else None,content_ref=stage,desired_sha256=h(data) if data is not None else None,extensions={'test':'中文'})
def plan(cmd,m,ch):
    return send(cmd,m,'plan',changes=ch,expected_profile_sha256=h((m.parent/'profile.json').read_bytes()),intent_ref='目标')
def basic(root,m,pf,builder,executor,reader):
    a=root/'existing';a.write_bytes(b'old');a.chmod(0o640)
    r=root/'retired';r.write_bytes(b'remove me')
    b=bytes(range(256));c=b'new'
    (m.parent/'stage_a').write_bytes(c);(m.parent/'stage_b').write_bytes(b)
    changes=[change('replace','existing',b'old','stage_a',c),change('create','assets/sub/n.bin',None,'stage_b',b),change('remove','retired',b'remove me',None,None)]
    pl=ok(plan(builder,m,changes))
    check('pure plan',not (root/'assets').exists() and a.read_bytes()==b'old')
    check('keeps extension',pl['changes']==changes)
    check('parent list',pl['parents_to_create']==[str(root/'assets'),str(root/'assets/sub')])
    result=send(executor,m,'apply',plan=pl);jr=P(ok(result)['journal_ref'])
    check('real writes',a.read_bytes()==c and (root/'assets/sub/n.bin').read_bytes()==b and not r.exists())
    check('keeps permissions',a.stat().st_mode & 0o777 == 0o640)
    check('three receipts',len(result['changed'])==3)
    j=json.loads(jr.read_text());finger=h(json.dumps(j['plan'],ensure_ascii=False,sort_keys=True,separators=(',',':')).encode())
    check('legacy plan fingerprint',j['plan_fingerprint']==finger)
    check('backup contains original',P(j['backups'][0]).read_bytes()==b'old' and j['backups'][1] is None and P(j['backups'][2]).read_bytes()==b'remove me')
    check('idempotent',ok(send(executor,m,'apply',plan=pl))['already_completed'] is True)
    check('other inspector',ok(send(reader,m,'reconcile',journal_ref=str(jr),mode='inspect'))['targets']==['desired']*3)
    check('other rollback',ok(send(reader,m,'reconcile',journal_ref=str(jr),mode='rollback'))['state']=='rolled_back')
    check('rollback all bytes + empty directories',a.read_bytes()==b'old' and r.read_bytes()==b'remove me' and not (root/'assets').exists())
with tempfile.TemporaryDirectory() as d:
    for i,(builder,executor,reader) in enumerate([(native,native,legacy),(legacy,native,native),(native,legacy,native),(legacy,legacy,legacy)]):
        root=P(d)/str(i);m,pf=setup(root);basic(root,m,pf,builder,executor,reader)
    root=P(d)/'critical';m,pf=setup(root);a=root/'a';a.write_bytes(b'old');(root/'sealed').mkdir();b=root/'sealed/b';b.write_bytes(b'old')
    s=m.parent/'stage';s.write_bytes(b'new');changes=[change('replace','a',b'old','stage',b'new'),change('replace','sealed/b',b'old','stage',b'new')]
    for cmd in [native,legacy]:
        dup=plan(cmd,m,[changes[0],changes[0]])
        check('reject duplicate targets',code(dup)=='WRITE_CONFLICT')
        bad=send(cmd,m,'plan',changes=changes,expected_profile_sha256='outdated',intent_ref='t')
        check('reject stale profile',code(bad)=='WRITE_CONFLICT')
        stale=ok(plan(cmd,m,changes));s.write_bytes(b'edited');bad=send(cmd,m,'apply',plan=stale);check('stage fingerprint',code(bad)=='WRITE_CONFLICT' and a.read_bytes()==b'old');s.write_bytes(b'new')
        g=root/'source';g.write_bytes(b'source');pl=ok(plan(cmd,m,changes));pl['guards']=[dict(target=ref('source'),expected_sha256=h(b'source'))];g.write_bytes(b'updated');check('read guard',code(send(cmd,m,'apply',plan=pl))=='WRITE_CONFLICT' and a.read_bytes()==b'old')
    # Real failure on the second replacement, after the first has committed.
    pl=ok(plan(native,m,changes));(root/'sealed').chmod(0o555)
    try:
        partial=send(native,m,'apply',plan=pl);check('real mid-plan partial',partial['status']=='partial')
        jr=partial['result']['journal_ref'];check('changed first only',a.read_bytes()==b'new' and b.read_bytes()==b'old')
        check('other inspector sees mixed state',ok(send(legacy,m,'reconcile',mode='inspect',journal_ref=jr))['targets']==['desired','old'])
    finally:(root/'sealed').chmod(0o755)
    a.write_bytes(b'human edit');res=send(native,m,'reconcile',mode='rollback',journal_ref=jr)
    check('keep human edit',code(res)=='WRITE_CONFLICT' and a.read_bytes()==b'human edit' and b.read_bytes()==b'old')
    a.write_bytes(b'new');ok(send(native,m,'reconcile',mode='resume',journal_ref=jr));check('resume exactly pending step',b.read_bytes()==b'new')
    ok(send(native,m,'reconcile',mode='rollback',journal_ref=jr));check('rollback interrupted/resumed work',a.read_bytes()==b'old' and b.read_bytes()==b'old')
    # Legacy-to-native recovery of an actual interrupted migration.
    candidate=json.loads(pf.read_text());candidate['note']='updated';raw=json.dumps(candidate).encode();stage=m.parent/'profile.next';stage.write_bytes(raw);before=pf.read_bytes()
    ch=changes+[change('replace','.qiming/profile.json',before,'profile.next',raw)];pl=ok(plan(legacy,m,ch))
    pl['migration']=dict(old_profile_sha256=h(before),new_profile_sha256=h(raw),affected_collections=['work'])
    (root/'sealed').chmod(0o555)
    try:
        partial=send(legacy,m,'apply',plan=pl);check('legacy mid-migration interruption',partial['status']=='partial')
        jr=partial['result']['journal_ref'];check('marker present',(m.parent/'migration.json').is_file())
        probe=ok(plan(native,m,[changes[1]]));check('incomplete migration blocks writes',code(send(native,m,'apply',plan=probe))=='RECOVERY_REQUIRED')
    finally:(root/'sealed').chmod(0o755)
    ok(send(native,m,'reconcile',mode='resume',journal_ref=jr));check('native clears marker',not (m.parent/'migration.json').exists() and pf.read_bytes()==raw)
    ok(send(native,m,'reconcile',mode='rollback',journal_ref=jr));check('migration rollback preserves profile',pf.read_bytes()==before)
    print(f'{count} transaction checks passed (four native/reference combinations, three mutations, guards, recovery, migration).')

