#!/usr/bin/env python3
"""Compare Blood JSON protocol and existing implementation in disposable projects only."""
import json, pathlib, subprocess, sys, tempfile, hashlib, datetime
NATIVE = str(pathlib.Path(sys.argv[1]).resolve())
ORACLE = str(pathlib.Path(sys.argv[2]).resolve())
VERSION = (pathlib.Path(__file__).parents[1] / "VERSION").read_text().strip()
LEGACY = json.loads((pathlib.Path(ORACLE).parents[1] / "assets/contracts/version.json").read_bytes())
sys.path.insert(0, str(pathlib.Path(ORACLE).parent))
from qiming_core.updates import version_key
passed = 0
def run(cmd, cwd, stdin=None):
    p = subprocess.run(cmd, cwd=cwd, input=stdin, text=True, capture_output=True)
    assert p.stdout.strip(), (cmd, p.returncode, p.stderr)
    return p.returncode, json.loads(p.stdout)
def compare(args, cwd, stdin=None):
    global passed
    expect = run([sys.executable, ORACLE, *args],cwd,stdin)
    got = run([NATIVE, *args],cwd,stdin)
    if args[0] == "version" or (stdin and '"version"' in stdin and json.loads(stdin).get("op") == "version"):
        # The oracle reports its Python seed as its own package. Keep all
        # installed workspace fields and the envelope under exact comparison.
        data = expect[1]["result"]
        assert expect[0] == 0 and data["package"] == LEGACY
        installed = data["installed"]
        state = "not_selected"
        if installed is not None:
            assert installed["version"] == LEGACY["version"] and installed["commit"] == LEGACY["commit"]
            assert data["package_source_differs"] is False
            seed, current = version_key(installed["version"]), version_key(VERSION)
            state = ("workspace_older_than_binary" if seed < current else
                     "workspace_newer_than_binary" if seed > current else "matched")
        else:
            assert data["package_source_differs"] is None
        data.update(native_version=VERSION, workspace_status=state, package_source_differs=None,
                    package=dict(version=VERSION, commit=None, commit_kind="builtin-native",
                                 release=None, release_channel="preview" if "-" in VERSION.split("+")[0] else "stable"))
    if stdin and '"scan"' in stdin:
        # Native file locators use protocol separators. The Python adapter
        # returns OS separators. Keep the remainder of the path exact.
        if sys.platform == 'win32':
            for obs in (expect[1].get('result') or {}).get('observations', []):
                loc = obs['locator']
                if loc.get('kind') == 'file':
                    loc['path'] = pathlib.PureWindowsPath(loc['path']).as_posix()
        for obj in [expect[1], got[1]]:
            for obs in (obj.get('result') or {}).get('observations',[]):
                stamp=obs.pop('observed_at'); assert datetime.datetime.fromisoformat(stamp.replace('Z','+00:00')).tzinfo
    if stdin and '"restore_record"' in stdin:
        for obj in [expect[1],got[1]]:
            stamp=obj['result'].pop('observed_at')
            assert datetime.datetime.fromisoformat(stamp.replace('Z','+00:00')).tzinfo
    assert got == expect, (args, stdin, expect,got)
    passed += 1
def req(op, args, manifest=None):
    r={'protocol':'qiming.tool/1','request_id':'日誌 "✓"','op':op,'args':args}
    if manifest: r['workspace_manifest']=str(manifest)
    return json.dumps(r,ensure_ascii=False)
def fp(root):
    return {str(x.relative_to(root)):hashlib.sha256(x.read_bytes()).digest() for x in root.rglob('*') if x.is_file() and not x.is_symlink() and '__pycache__' not in x.parts}
with tempfile.TemporaryDirectory() as t:
    t=pathlib.Path(t); a=t/'全球-本地';a.mkdir(); b=t/'另外';b.mkdir()
    for p in [a,b]: assert run([sys.executable,ORACLE,'init','--root',str(p),'--entry','none','--hosts','codex','--goal','发布新版'],p)[0]==0
    m=a/'.qiming/workspace.json'; foreign=b/'.qiming/workspace.json'
    assert m.exists() and foreign.exists()
    nested=a/'nested';nested.mkdir();(nested/'.git').mkdir(); child=a/'src';child.mkdir()
    reqfile=t/'一次请求.json';reqfile.write_text(req('inspect',{'start_dir':str(child)}))
    before=fp(a)
    for c in (t,a,child,b,nested): compare(['version'],c)
    for mp in (m,foreign): compare(['version','--workspace-manifest',str(mp)],t)
    compare(['--stdin'],t,req('version',{},m))
    assert before==fp(a)
    print(f'{passed} version protocol comparisons passed', flush=True)
    # Fixtures under a registered root: directories, a Unicode pathname, regular file, symlink, hidden/excluded root.
    f=child/'札記.txt';f.write_text('測試✓')
    (child/'alias').symlink_to(f)
    (child/'forward').mkdir();(child/'forward'/'x').write_text("x")
    before=fp(a)
    for p in (t,a,child,b,nested):
        compare(['--stdin'],t,req('inspect',{'start_dir':str(p)}))
        compare(['--stdin'],t,req('scope_check',{'start_dir':str(p)},m))
    compare(['--request',str(reqfile)],t)
    for opts in ({'start_dir':str(child),'explicit_manifest':str(foreign)}, {'start_dir':str(child),'boundary':str(b)}, {'start_dir':str(child),'explicit_manifest':str(t/'missing')}):
        compare(['--stdin'],t,req('inspect',opts))
    for r in ['{}','{','[]',req('misspelled',{})]: compare(['--stdin'],t,r)
    for caps in ([], [{'name':'file_read','available':True},{'name':'file_write','available':False}],
                 [{'name':k,'available':True,'evidence_ref':'audit.log'} for k in ('file_read','file_write','controlled_write','format_recognition','tool_invocation','behavior')],
                 [{'name':'behavior','available':True,'evidence_ref':''},{'name':'behavior','available':False,'evidence_ref':'test-01'},{'name':'network','available':'yes','limitations':['offline']}]):
        compare(['--stdin'],t,req('capability_report',{'host':'Codex','model':'unlabelled','observed_at':'2027-01-01T00:00:00Z','observations':caps}))
    for value in ('pass','fail','inconclusive'):
        for missing in ([],['missing']):
            for evidence in ([], ['case01']):
                compare(['--stdin'],t,req('restore_record',{'result':{'target_root':str(a),'workspace_id':'w','missing':missing},'checks':[{'kind':'execution','result':value,'evidence_ref':evidence}]}))
    for date in ['2027-01-01','2027-W01-1','20270102']:
        for rules in [None,[],[{'id':'t','kind':'temporary','scope':'local','key':'x','value':1,'expires_at':'2026-12-31'},
                                {'id':'a','kind':'hard','scope':'local','key':'x','value':'ab'},
                                {'id':'b','kind':'hard','scope':'local','key':'x','value':'bc'}]]:
            opts={'as_of':date}
            if rules is not None: opts['rules']=rules
            compare(['--stdin'],t,req('audit_constraints',opts,m))
    for opts in ({}, {'roots':['project'],'relative_paths':['src']},{'roots':['project'],'relative_paths':['src'],'budget':{'depth':0}},
                 {'roots':['project'],'relative_paths':['src/札記.txt','src/alias']},{'roots':['project'],'relative_paths':['src/missing']},
                 {'roots':['project'],'relative_paths':['src/../src']},{'roots':['not-a-root']},
                 {'roots':['project'],'budget':{'entries':0}},{'roots':['project'],'budget':{'seconds':0}},
                 {'roots':['project'],'relative_paths':['src'],'budget':{'entries':2}},{'roots':['project'],'budget':{'depth':-1}}):
        compare(['--stdin'],t,req('scan',opts,m))
    bundle=t/'备份'
    members={'workspace/.qiming/workspace.json':json.dumps({'protocol':'qiming.workspace/1','workspace_id':'ws-a','roots':{'work':{'location':'..','access':'read-write'},'other':{'location':'../fixtures','access':'read-only'}},'extra':'保留✨'}).encode(), 'workspace/unicode.bin':bytes(range(256))}
    for name,data in members.items(): f=bundle/name; f.parent.mkdir(parents=True,exist_ok=True); f.write_bytes(data)
    descriptor={'protocol':'qiming.bundle/1','workspace_id':'ws-a','files':[{'bundle_path':n,'bytes':len(d),'sha256':hashlib.sha256(d).hexdigest()} for n,d in members.items()], 'omissions':[{'reason':'external-root-not-selected','root':'other'},{'reason':'instance-not-materialized'}]}
    descr=bundle/'bundle.json';descr.write_text(json.dumps(descriptor))
    compare(['--stdin'],t,req('inspect_bundle',{'bundle_root':str(bundle)}))
    for dest,bindings in ((t/'restore',{'work':str(t/'restore')}),(t/'restore',{'work':str(a)}),(t/'restore',{}),(a,{'work':str(a)}),(t/'foo',{'work':str(t/'foo'),'other':str(b)})):
        compare(['--stdin'],t,req('restore_preview',{'bundle_root':str(bundle),'target_root':str(dest),'root_bindings':bindings}))
        if dest not in (a,b): assert not dest.exists()
    for desc in ({**descriptor,'files':descriptor['files']*2},{**descriptor,'files':descriptor['files'][1:]},{**descriptor,'files':[{'bundle_path':'../outside'}]}, {**descriptor,'protocol':'bad'}):
        descr.write_text(json.dumps(desc));compare(['--stdin'],t,req('inspect_bundle',{'bundle_root':str(bundle)}))
    descr.write_text(json.dumps(descriptor));(bundle/'workspace/unicode.bin').write_bytes(b'edited')
    compare(['--stdin'],t,req('inspect_bundle',{'bundle_root':str(bundle)}))
    # Differential checks against a populated real-format project; never publish its records.
    assert before==fp(a)
    w=m.parent/'work'; w.mkdir(exist_ok=True)
    for i,(name,scope,life) in enumerate((('Straße','workspace','maintained'),('Σigma','workspace','maintained'),('Private','secret','maintained'),('Closed','workspace','archived'))):
        (w/f'case-{i}.json').write_text(json.dumps({'id':f'z{i}', 'name':name,'notes':'正文 ぺ °', 'scope':scope,'lifecycle':life,'type':'sku','category':'货盘','review_after':'2021-01-01' if i%2 else '2099-01-01T00:00:00Z'},ensure_ascii=False))
    before=fp(a)
    base={'collections':['work']}
    for opt in ({},{'query':'STRASSE'},{'query':'ςigMa'},{'query':'正文'},{'query':'missing'},{'query':'.qiming/work/case-1.json'},{'limit':1},{'scope_ids':['secret']},{'types':['sku'],'categories':['货盘']},{'categories':[]},{'include_history':True},{'ref':{'workspace_id':json.loads(m.read_text())['workspace_id'],'id':'z0'}},{'scope_ids':'bad'},{'limit':101},{'cursor':'garbage'},{'categories':[2]}, {'collections':['absent']}):
        compare(['--stdin'],t,req('search',{**base,**opt},m))
    first=run([sys.executable,ORACLE,'--stdin'],t,req('search',{**base,'limit':1},m))[1]
    cursor=first['result']['next_cursor']; assert cursor
    compare(['--stdin'],t,req('search',{**base,'limit':1,'cursor':cursor},m))
    compare(['--stdin'],t,req('search',{**base,'query':'different','cursor':cursor},m))
    assert before==fp(a)

    # Preserve plaintext Markdown as skipped; malformed/ambiguous YAML must not become authority.
    profile_path=m.parent/json.loads(m.read_text())['profile']; prof=json.loads(profile_path.read_text())
    for codec,ext in [('yaml','yaml'),('markdown-frontmatter','md')]:
        folder=a/codec;folder.mkdir()
        prof['collections'][codec]={'root':'project','directory':codec,'pattern':f'**/*.{ext}','codec':codec,'mapping':'record'}
        for idx,source in enumerate(['id: y1\nname: "海上"\nextra: [a, "b"]\nsummary: |\n  hello\n  world','id: y2\nname: A\nname: B','id: y3\nname: YES','id: y4\nname: 2026-01-01','id: y5\nname: &tag hi','id: y6\nname: !custom no','id: y7\nname: "2026-01-01"\nscope: workspace','id: y8\nname: ok\nother: {k: 1, q: 3}','id: y9\nname: "1"\nids: [false, null, 0,"07"]']):
            (folder/f'x{idx}.{ext}').write_text(('---\n'+source+'\n---\nmore 内容' if codec=='markdown-frontmatter' else source),encoding='utf8')
        if ext=='md': (folder/'plain.md').write_text('ordinary Markdown; no keys generated')
    profile_path.write_text(json.dumps(prof));before=fp(a)
    for cols in (['yaml'],['markdown-frontmatter'],['yaml','markdown-frontmatter']):
        for query in ('','主页','海上','world','2026','内容'):
            compare(['--stdin'],t,req('search',{'collections':cols,'query':query},m))
    assert before==fp(a)
    import sqlite3, stat
    py=[sys.executable,ORACLE]; bv=[NATIVE]
    def index_rows():
        con=sqlite3.connect(m.parent/'index.sqlite')
        try:
            assert con.execute('pragma integrity_check').fetchone()==('ok',)
            return con.execute('SELECT * FROM records ORDER BY collection_id,root,path').fetchall()
        finally: con.close()
    for cols in (['work'],['work','yaml'],['nonexistent']):
        request=req('reindex',{'collections':cols},m)
        old=run([*py,'--stdin'],t,request); expected=index_rows()
        native=run([*bv,'--stdin'],t,request)
        assert native==old and expected==index_rows(),(native,old)
        assert stat.S_IMODE((m.parent/'index.sqlite').stat().st_mode)==0o600
        passed+=1
    assert not list(m.parent.glob('.qiming-index-*'))
    # The index is disposable, not part of source authority.
    (m.parent/'index.sqlite').unlink();assert before==fp(a)
    guid=json.loads(m.read_text())['workspace_id']
    for opts in ({},{'include_references':True},{'targets':[{'root':'project','path':'.qiming/work/case-0.json','collection':'work'}]},{'targets':[{'root':'project','path':'src/alias'},{'root':'project','path':'not-found'},{'root':'nonesuch','path':'local'}]},{'targets':[{'root':'project','path':'yaml/x0.yaml','codec':'yaml','collection':'yaml'}]}):
        compare(['--stdin'],t,req('validate',opts,m))
    fp0=w/'case-0.json'; original=fp0.read_bytes();member=json.loads(original)
    member['relations']=[{'kind':'part_of','target':{'workspace_id':guid,'id':'z0'}},{'kind':'part_of','target':{'workspace_id':'external','id':'b'}}]
    fp0.write_text(json.dumps(member));compare(['--stdin'],t,req('validate',{'include_references':True},m))
    fp0.write_bytes(original)
    instpath=m.parent/json.loads(m.read_text())['instance']['manifest'];inst=json.loads(instpath.read_text())
    resource=next(x for x in inst['resources'] if x['required']);rp=instpath.parent/resource['path'];orig=rp.read_bytes()
    rp.write_bytes(orig+b'\ncustom');compare(['--stdin'],t,req('validate',{},m))
    rp.unlink();compare(['--stdin'],t,req('validate',{},m));rp.write_bytes(orig)
    assert before==fp(a)
    acct=w/'account.json'
    acct.write_text(json.dumps({'type':'account','id':'test-fixture','name':'fixture','credential_ref':{'provider':'vault','id':'opaque'},'example':{'password':'fictional-test-data'}}))
    compare(['--stdin'],t,req('validate',{'targets':[{'root':'project','path':'.qiming/work/account.json'}]},m));acct.unlink()
    assert before==fp(a)
    # Existing authored UTF-8 source lines must map to their original locations.
    for n in ('startup.md','conventions.md'): (m.parent/n).write_text("## 不算標題\n- 重複 文本\n" + chr(96)*3 + "sh\n重複 文本\n" + chr(96)*3 + "\n")
    compare(['--stdin'],t,req('audit_constraints',{'as_of':'2027-01-02'},m))

print(f'{passed} compatible native/Python protocol outcomes; existing workspace bytes unchanged')
