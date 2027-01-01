#!/usr/bin/env python3
"""Compare Blood JSON protocol and existing implementation in disposable projects only."""
import json, pathlib, subprocess, sys, tempfile, hashlib, datetime
NATIVE = str(pathlib.Path(sys.argv[1]).resolve())
ORACLE = str(pathlib.Path(sys.argv[2]).resolve())
passed = 0
def run(cmd, cwd, stdin=None):
    p = subprocess.run(cmd, cwd=cwd, input=stdin, text=True, capture_output=True)
    assert p.stdout.strip(), (cmd, p.returncode, p.stderr)
    return p.returncode, json.loads(p.stdout)
def compare(args, cwd, stdin=None):
    global passed
    expect = run([sys.executable, ORACLE, *args],cwd,stdin)
    got = run([NATIVE, *args],cwd,stdin)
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
    for p in (t,a,child,b,nested):
        compare(['--stdin'],t,req('inspect',{'start_dir':str(p)}))
        compare(['--stdin'],t,req('scope_check',{'start_dir':str(p)},m))
    compare(['--request',str(reqfile)],t)
    for opts in ({'start_dir':str(child),'explicit_manifest':str(foreign)}, {'start_dir':str(child),'boundary':str(b)}, {'start_dir':str(child),'explicit_manifest':str(t/'missing')}):
        compare(['--stdin'],t,req('inspect',opts))
    compare(['--stdin'],t,req('version',{},m))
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
    assert before==fp(a)
    # Existing authored UTF-8 source lines must map to their original locations.
    for n in ('startup.md','conventions.md'): (m.parent/n).write_text("## 不算標題\n- 重複 文本\n" + chr(96)*3 + "sh\n重複 文本\n" + chr(96)*3 + "\n")
    compare(['--stdin'],t,req('audit_constraints',{'as_of':'2027-01-02'},m))

print(f'{passed} compatible native/Python protocol outcomes; existing workspace bytes unchanged')
