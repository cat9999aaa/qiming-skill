#!/usr/bin/env python3
"""Existing export/restore oracle plus native initialized workspace; temporary synthetic files only."""
import hashlib,json,subprocess,sys,tempfile,copy,pathlib
P=pathlib.Path
NATIVE=str(P(sys.argv[1]).resolve())
sys.path.insert(0,str(P(__file__).resolve().parents[2]/'skills/qiming/scripts'))
from qiming_core.bundle import bundle
from qiming_core.restore import restore_preview, apply_restore
from qiming_core.initialize import initialize
def call(op,args,manifest=None,ok=(0,4)):
    request={'protocol':'qiming.tool/1','request_id':'portability','op':op,'args':args}
    if manifest: request['workspace_manifest']=str(manifest)
    p=subprocess.run([NATIVE,'--stdin'],input=json.dumps(request),text=True,capture_output=True)
    try: r=json.loads(p.stdout)
    except: raise AssertionError((p.returncode,p.stdout,p.stderr))
    assert p.returncode in ok,(op,p.returncode,r,p.stderr)
    return r
def put(p,d):
    p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(d),encoding='utf8')
def hash(p):return hashlib.sha256(p.read_bytes()).hexdigest()
with tempfile.TemporaryDirectory(prefix='qiming-portability-fixture') as tmp:
    t=P(tmp);root=t/'old';m=root/'.qiming/workspace.json';external=t/'other';external.mkdir();(external/'photo.bin').write_bytes(b'not copied')
    put(m,{'protocol':'qiming.workspace/1','workspace_id':'ws-permanent','state':'initializing','profile':'profile.json','roots':{'work':{'location':'..','access':'read-write'},'external':{'location':str(external),'access':'read-only'}}})
    put(m.parent/'profile.json',{'protocol':'qiming.profile/1','collections':{'assets':{'root':'work','directory':'assets','pattern':'*.json','codec':'json','mapping':'m'}},'mappings':{'m':{k:{'source':'/'+k} for k in ('id','name','scope','type','lifecycle')}}})
    for name,scope,extra in [('public','public',{}),('private','private',{}),('retired','public',{'lifecycle':'retired'}),('account','public',{'password':'synthetic-do-not-copy'})]:put(root/'assets'/f'{name}.json',{'id':name,'name':name,'scope':scope,**extra})
    (root/'商品.bin').write_bytes(bytes(range(256)))
    sel={'scope_ids':['public'],'collections':['assets'],'business_paths':[{'root':'external','path':'photo.bin'},{'root':'work','path':'商品.bin'}]}
    old=t/'python-export';assert bundle(m,sel,old,False)['status']=='partial'
    new=t/'blood-export';reply=call('bundle',{'selection':sel,'destination':str(new)},m)
    assert reply['status']=='partial',reply
    a=json.loads((old/'bundle.json').read_text());b=json.loads((new/'bundle.json').read_text())
    for k in ('workspace_id','protocol','root_aliases','credential_recovery','coverage'): assert a[k]==b[k],(k,a[k],b[k])
    assert sorted(a['files'],key=lambda f:f['bundle_path'])==sorted(b['files'],key=lambda f:f['bundle_path']),(a['files'],b['files'])
    assert sorted(a['omissions'],key=lambda f:json.dumps(f,sort_keys=True))==sorted(b['omissions'],key=lambda f:json.dumps(f,sort_keys=True)),(a['omissions'],b['omissions'])
    for f in b['files']:assert hash(new/f['bundle_path'])==f['sha256']
    assert not (new/'workspace/assets/private.json').exists() and not (new/'workspace/assets/account.json').exists() and not (new/'workspace/assets/retired.json').exists()
    print('PASS bundle parity: scope/history/credentials/external omissions and exact hashes')
    blocked=call('bundle',{'selection':{},'destination':str(root/'nested')},m,ok=(3,));assert not (root/'nested').exists()
    blocked=call('bundle',{'selection':{},'destination':str(new)},m,ok=(3,))
    tamper=copy.deepcopy(sel);tamper['business_paths'].append({'root':'work','path':'assets/private.json'})
    guarded=t/'guarded';call('bundle',{'selection':tamper,'destination':str(guarded)},m)
    assert not (guarded/'workspace/assets/private.json').exists()
    print('PASS nested/existing destination rejection and selected business does not bypass scoped records')
    target=t/'new-machine'/'restored';bindings={'work':str(target),'external':str(t/'remote')}
    pre=call('restore_preview',{'bundle_root':str(new),'target_root':str(target),'root_bindings':bindings})['result']
    expected=restore_preview(new,target,bindings)['result'];assert expected==pre,(expected,pre)
    x=copy.deepcopy(pre);x['restored_manifest']['workspace_id']='another'
    call('restore',{'preview':x},ok=(3,));assert not target.exists()
    x=copy.deepcopy(pre);x['files'].pop()
    call('restore',{'preview':x},ok=(3,));assert not target.exists()
    src=new/'workspace/assets/public.json';good=src.read_bytes();src.write_bytes(b'changed')
    call('restore',{'preview':pre},ok=(3,));assert not target.exists();src.write_bytes(good)
    r=call('restore',{'preview':pre});assert r['status']=='partial',r
    assert hash(target/'assets/public.json')==hash(root/'assets/public.json')
    assert hash(target/'商品.bin')==hash(root/'商品.bin')
    assert json.loads((target/'.qiming/workspace.json').read_text())['workspace_id']=='ws-permanent'
    assert len(r['result']['journals'])==2
    for journal in r['result']['journals']:
        j=json.loads(P(journal).read_text());assert j['protocol']=='qiming.journal/1' and j['state']=='completed'
        observed=call('reconcile',{'journal_ref':journal,'mode':'inspect'},target/'.qiming/workspace.json')
        assert set(observed['result']['targets'])=={'desired'},observed
    assert r['result']['verification']=='structural-only'
    assert any(k['kind']=='credential-provider' for k in r['result']['missing'])
    call('restore',{'preview':pre},ok=(3,))
    print('PASS preview, byte tamper, modified preview, actual plan journals, unchanged IDs, no overwrite')
    # Standard real project initializer's project alias is supported by native
    # restore as well as older fixtures using work.
    ready=t/'ready';ready.mkdir()
    assert initialize(ready,goal='continue')['status']=='ok'
    dest=t/'ready-bundle';call('bundle',{'selection':{},'destination':str(dest)},ready/'.qiming/workspace.json')
    for name in ['.qiming/startup.md','.qiming/project-entrypoints.json','AGENTS.md']:assert (dest/'workspace'/name).is_file(),name
    rr=t/'ready-restored'
    pr=call('restore_preview',{'bundle_root':str(dest),'target_root':str(rr),'root_bindings':{'project':str(rr)}})['result']
    result=call('restore',{'preview':pr});assert result['status']=='partial',result
    assert json.loads((rr/'.qiming/workspace.json').read_text())['workspace_id']==json.loads((ready/'.qiming/workspace.json').read_text())['workspace_id']
    assert (rr/'AGENTS.md').read_bytes()==(ready/'AGENTS.md').read_bytes()
    print('PASS default project alias, instance and startup restore')
