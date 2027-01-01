"""Native lifecycle operations compared against legacy on synthetic workspaces only."""
import hashlib,json,os,subprocess,sys,tempfile
from pathlib import Path
native=[sys.argv[1]]
legacy=[sys.executable,sys.argv[2]]
count=0
def ck(name,truth):
    global count
    if not truth: raise AssertionError(name)
    count+=1
def send(driver,m,op,**args):
    p=subprocess.run(driver+['--stdin'],input=json.dumps(dict(protocol='qiming.tool/1',request_id='test',op=op,workspace_manifest=str(m),args=args)),text=True,capture_output=True,timeout=25)
    if not p.stdout: raise AssertionError((op,p.returncode,p.stderr[:1000]))
    return json.loads(p.stdout)
def ok(v):
    assert v['status']=='ok',v
    return v['result']
def code(v):return v['diagnostics'][0]['code'] if v['diagnostics'] else ''
def h(data):return hashlib.sha256(data).hexdigest()
def read(p):return json.loads(p.read_text())
def write(p,v):p.write_text(json.dumps(v,ensure_ascii=False),encoding='utf8')
def setup(root,caller=False):
    c=root/'.qiming';c.mkdir(parents=True)
    m=c/'workspace.json';write(m,dict(protocol='qiming.workspace/1',workspace_id='ws',state='ready',profile='profile.json',roots=dict(work=dict(location='..',access='read-write'))))
    pf=dict(protocol='qiming.profile/1',collections={'assets':dict(purpose='members',root='work',directory='assets',pattern='*.json',codec='json',mapping='m')},mappings={'m':{'id':{'source':'/id'},'name':{'source':'/name'},'lifecycle':{'source':'/status','values':{'维护中':'maintained'}},'scope':{'source':'/scope'}}},retrieval={'index_path':'index.sqlite'},scope_rules={'known_exports':['exports/a.json'],'known_backups':['offsite-backup']})
    write(c/'profile.json',pf)
    for n in ['assets','exports']:(root/n).mkdir()
    record={'id':'rec_a','name':'中文 A','status':'维护中','scope':'public','locators':[{'kind':'file','root':'work','path':'script.py'}],'notes':'synthetic-only'}
    write(root/'assets/a.json',record);write(root/'exports/a.json',record)
    other={'id':'rec_b','name':'B','status':'维护中','scope':'public'}
    if caller:other['relations']=[{'kind':'depends_on','target':ref('rec_a')}]
    write(root/'assets/b.json',other)
    (root/'script.py').write_bytes(b'original business file\n')
    return m
def ref(i):return dict(workspace_id='ws',id=i)
def loc(p):return dict(kind='file',root='work',path=p)
def prep(m,changes,driver=native):
    return ok(send(driver,m,'plan',changes=changes,intent_ref='synthetic',expected_profile_sha256=h((m.parent/'profile.json').read_bytes())))
def replace(m,path,newfile,driver=native):
    target=m.parent.parent/path;old=target.read_bytes();(m.parent/'replacement.stage').write_bytes(newfile)
    return prep(m,[dict(action='replace',target=loc(path),expected_sha256=h(old),desired_sha256=h(newfile),content_ref='replacement.stage')],driver)
def no_bytes_in_history(base,needle):
    return all(needle not in p.read_bytes() for p in base.rglob('*') if p.is_file() and p.name!='profile.json')
with tempfile.TemporaryDirectory() as d:
    r=Path(d)
    for i,(builder,executor,reader) in enumerate([(native,native,legacy),(native,legacy,native),(legacy,native,legacy)]):
        root=r/f'm{i}';m=setup(root);base=m.parent
        old=(base/'profile.json').read_bytes();candidate=read(base/'profile.json');candidate['mappings']['m']['name']['source']='/display_name';write(base/'new-profile.json',candidate)
        original=(root/'assets/a.json').read_bytes();plan=ok(send(builder,m,'plan_migration',new_profile_ref=str(base/'new-profile.json'),affected_collections=['assets'],intent_ref='rename name'))
        ck('profile and authority untouched in plan',(base/'profile.json').read_bytes()==old and (root/'assets/a.json').read_bytes()==original)
        ck('profile last',plan['changes'][-1]['target']['path']=='.qiming/profile.json')
        ck('affected IDs',set(plan['migration']['affected_ids'])=={'rec_a','rec_b'})
        out=ok(send(executor,m,'apply',plan=plan));ck('profile switched',read(base/'profile.json')==candidate)
        a=read(root/'assets/a.json');ck('old fields and aliases preserved',a['display_name']=='中文 A' and a['name']=='中文 A' and a['id']=='rec_a' and a['aliases']==['中文 A'])
        ck('marker cleared',not (base/'migration.json').exists())
        ck('legacy reconciliation',ok(send(reader,m,'reconcile',journal_ref=out['journal_ref'],mode='inspect'))['state']=='completed')
        ok(send(reader,m,'reconcile',journal_ref=out['journal_ref'],mode='rollback'));ck('rollback restores original bytes',(root/'assets/a.json').read_bytes()==original and (base/'profile.json').read_bytes()==old)
        candidate['mappings']['m']['lifecycle']['values']={'active':'maintained'};write(base/'new-profile.json',candidate)
        ck('ambiguous lifecycle rejected',code(send(builder,m,'plan_migration',new_profile_ref=str(base/'new-profile.json'),affected_collections=['assets'],intent_ref='x'))=='SCHEMA_INVALID')
        ck('no business side effect',(root/'assets/a.json').read_bytes()==original)
    root=r/'guard';m=setup(root);c=m.parent;candidate=read(c/'profile.json');candidate['note']='new';write(c/'next',candidate)
    plan=ok(send(native,m,'plan_migration',new_profile_ref=str(c/'next'),affected_collections=['assets'],intent_ref='change profile metadata'))
    (root/'assets/a.json').write_text('later edit')
    ck('unchanged authority read guard',code(send(native,m,'apply',plan=plan))=='WRITE_CONFLICT' and (root/'assets/a.json').read_text()=='later edit')
    # Both preview producer variants; apply synthetic deletion and check real index + old backups.
    for i,builder in enumerate([native,legacy]):
        root=r/f'del{i}';m=setup(root,caller=True);base=m.parent
        data=read(root/'assets/a.json');data['notes']='old-content-sentinel';write(root/'assets/a.json',data)
        new=dict(data,notes='new-content-sentinel');b=json.dumps(new,ensure_ascii=False).encode()
        p=replace(m,'assets/a.json',b,legacy);j=ok(send(legacy,m,'apply',plan=p))['journal_ref']
        ok(send(legacy,m,'reindex',collections=['assets']))
        scope={'authority':True,'known_exports':True,'derived_index':True}
        d0=ok(send(builder,m,'deletion_preview',member_ref=ref('rec_a'),requested_scope=scope))
        ck('preview retains exact targets and limitations',len(d0['targets'])==3 and len(d0['historical_copies'])==2 and len(d0['callers'])==1 and any(x['kind']=='known-backup' for x in d0['limitations']))
        ck('preview no deletion', (root/'assets/a.json').exists())
        copy=json.loads(json.dumps(d0));copy['targets'].append({'scope':'authority','path':'script.py'})
        ck('tampering blocked',code(send(native,m,'delete_member',preview=copy,plan_id=copy['plan_id']))=='WRITE_CONFLICT')
        res=send(native,m,'delete_member',preview=d0,plan_id=d0['plan_id']);rec=ok(res)
        ck('selected authority plus export removed',not (root/'assets/a.json').exists() and not (root/'exports/a.json').exists())
        ck('other originals preserved',(root/'script.py').read_bytes()==b'original business file\n' and (root/'assets/b.json').exists())
        ck('known historical bytes cleansed', no_bytes_in_history(base,b'old-content-sentinel') and no_bytes_in_history(base,b'new-content-sentinel'))
        ck('old journal marked redacted',read(Path(j))['redacted_after_deletion'] and read(Path(j))['backups']==[None])
        ck('new journal redacted',read(Path(rec['journal_ref']))['redacted_after_deletion'])
        ck('tombstone with old ref',any(read(p)['ref']==ref('rec_a') for p in (base/'tombstones').glob('*.json')))
        import sqlite3
        with sqlite3.connect(base/'index.sqlite') as db:
            ck('real SQLite rebuilt',[row[0] for row in db.execute('select id from records')]==['rec_b'])
        ck('deletion not silently undone',send(native,m,'reconcile',mode='rollback',journal_ref=rec['journal_ref'])['status']!='ok' and not (root/'assets/a.json').exists())
        ck('redacted rollback keeps tombstone',any(read(p)['ref']==ref('rec_a') for p in (base/'tombstones').glob('*.json')))
    root=r/'stale';m=setup(root)
    d0=ok(send(native,m,'deletion_preview',member_ref=ref('rec_a'),requested_scope={'authority':True}))
    (root/'assets/a.json').write_text(json.dumps({'id':'rec_a','name':'edited'}))
    out=send(native,m,'delete_member',preview=d0,plan_id=d0['plan_id'])
    ck('stale authoritative bytes retained',code(out)=='STALE_SOURCE' and (root/'assets/a.json').exists())
    ck('scope must include authority',code(send(native,m,'deletion_preview',member_ref=ref('rec_a'),requested_scope={}))=='SCOPE_DENIED')
    root=r/'redirect';m=setup(root);reg=m.parent/'redirects.json'
    ck('redirect mutation',send(native,m,'record_redirect',old_ref=ref('rec_a'),new_ref=ref('rec_b'))['status']=='ok')
    ck('redirect registry',read(reg)=={'ws:rec_a':ref('rec_b')})
    before=reg.read_bytes()
    ck('redirect cycle rejected',send(native,m,'record_redirect',old_ref=ref('rec_b'),new_ref=ref('rec_a'))['status']!='ok' and reg.read_bytes()==before)
    ck('foreign redirect rejected',send(native,m,'record_redirect',old_ref=ref('rec_b'),new_ref={'workspace_id':'foreign','id':'rec_a'})['status']!='ok')
    ck('missing redirect rejected',send(native,m,'record_redirect',old_ref=ref('rec_b'),new_ref=ref('nonexistent'))['status']!='ok')
    # Pending old transaction blocks preview; deletion must not interfere with recovery.
    root=r/'pending';m=setup(root);orig=(root/'assets/a.json').read_bytes()
    p=replace(m,'assets/a.json',b'{"id":"rec_a","name":"changed"}')
    (root/'assets').chmod(0o555)
    try:out=send(native,m,'apply',plan=p);ck('real interrupted write',out['status']=='partial')
    finally:(root/'assets').chmod(0o755)
    ck('related incomplete operation blocks delete',code(send(native,m,'deletion_preview',member_ref=ref('rec_a'),requested_scope={'authority':True}))=='RECOVERY_REQUIRED')
    ck('source still intact',(root/'assets/a.json').read_bytes()==orig)
    # Preserve bytes after YAML/frontmatter parse, while rejecting credential-bearing content.
    root=r/'yaml';m=setup(root);profile=read(m.parent/'profile.json');profile['collections']['assets']['codec']='yaml';profile['collections']['assets']['pattern']='*.yaml';write(m.parent/'profile.json',profile)
    target=root/'assets/example.yaml';target.write_bytes(b'id: example\nname: before\n')
    good=b'id: example\n# original comment\nname: after\n'
    plan=replace(m,'assets/example.yaml',good);ok(send(native,m,'apply',plan=plan));ck('yaml actual original bytes',target.read_bytes()==good)
    bad=b'id: example\npassword: synthetic-test-credential\n'
    (m.parent/'bad.stage').write_bytes(bad);out=send(native,m,'plan',expected_profile_sha256=h((m.parent/'profile.json').read_bytes()),intent_ref='bad',changes=[dict(action='replace',target=loc('assets/example.yaml'),expected_sha256=h(good),desired_sha256=h(bad),content_ref='bad.stage')])
    ck('yaml credential rejected',code(out)=='SECRET_VALUE_FORBIDDEN' and target.read_bytes()==good)
    root=r/'frontmatter';m=setup(root);profile=read(m.parent/'profile.json');profile['collections']['assets']['codec']='markdown-frontmatter';profile['collections']['assets']['pattern']='*.md';write(m.parent/'profile.json',profile)
    target=root/'assets/example.md';target.write_bytes(b'---\nid: example\nname: before\n---\n# text\n')
    good=b'---\nid: example\nname: after\n---\n# original body\n'
    plan=replace(m,'assets/example.md',good);ok(send(native,m,'apply',plan=plan));ck('markdown actual original bytes',target.read_bytes()==good)
    bad=good+b'sk-'+b'X'*24
    (m.parent/'bad.stage').write_bytes(bad);out=send(native,m,'plan',expected_profile_sha256=h((m.parent/'profile.json').read_bytes()),intent_ref='bad',changes=[dict(action='replace',target=loc('assets/example.md'),expected_sha256=h(good),desired_sha256=h(bad),content_ref='bad.stage')])
    ck('frontmatter body credential rejected',code(out)=='SECRET_VALUE_FORBIDDEN' and target.read_bytes()==good)
    root=r/'unicode';m=setup(root,caller=True);record=read(root/'assets/a.json');record['id']='角色😀';write(root/'assets/a.json',record)
    caller=read(root/'assets/b.json');caller['relations'][0]['target']=ref('角色😀');write(root/'assets/b.json',caller)
    preview=ok(send(legacy,m,'deletion_preview',member_ref=ref('角色😀'),requested_scope={'authority':True}))
    ok(send(native,m,'delete_member',preview=preview,plan_id=preview['plan_id']))
    filename=h(json.dumps(ref('角色😀'),sort_keys=True).encode())+'.json'
    ck('legacy unicode tombstone filename',(m.parent/'tombstones'/filename).exists())
    print(f'{count} actual lifecycle assertions passed.')
