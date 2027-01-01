"""Legacy preview/apply equivalence and native embedded package migration (PATH='')."""
import hashlib,json,os,shutil,subprocess,sys,tempfile
from pathlib import Path
repo=Path(__file__).resolve().parents[2];sys.path.insert(0,str(repo/'skills/qiming/scripts'))
from qiming_core.initialize import initialize
from qiming_core.upgrade import upgrade_preview as old_preview
from qiming_core.validate import validate
bin=Path(sys.argv[1]).resolve()
checks=[]
def check(n,cond):assert cond,n;checks.append(n)
def req(mp,op,**args):
    r=subprocess.run([str(bin),'--stdin'],input=json.dumps(dict(protocol='qiming.tool/1',request_id='test',workspace_manifest=str(mp),op=op,args=args)),text=True,capture_output=True,env={**os.environ,'PATH':''});return json.loads(r.stdout)
def tree(root):return {str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob('*') if p.is_file() and not p.is_symlink()}
with tempfile.TemporaryDirectory() as td:
 t=Path(td);p=t/'project';p.mkdir();assert initialize(p,entry='agents',goal='save me')['status']=='ok';mp=p/'.qiming/workspace.json';base=mp.parent/'qiming-user';dst=p/'.agents/skills/qiming-user';dst.unlink();shutil.copytree(base,dst)
 seed=t/'seed';shutil.copytree(repo/'skills/qiming',seed,ignore=shutil.ignore_patterns('__pycache__'));(seed/'references/recover.md').write_text('new release\n');(seed/'references/domains.md').unlink();(base/'references/manage.md').write_text('user-owned\n');(seed/'scripts/local_extra.py').write_text('# incoming');(dst/'scripts/local_extra.py').write_text('# local binding')
 before=tree(p);r=req(mp,'upgrade_preview',seed_dir=str(seed));assert r['status']=='ok',r;pv=r['result'];actual=old_preview(mp,seed)['result'];assert pv==actual,[(x,pv.get(x),actual.get(x)) for x in actual if actual.get(x)!=pv.get(x)][:2];check('legacy exact preview parity, readonly',tree(p)==before)
 r=req(mp,'upgrade',preview=pv,plan_id='wrong');check('wrong plan ID refuses without writes',r['status']=='conflict' and tree(p)==before)
 (seed/'references/recover.md').write_text('another change');r=req(mp,'upgrade',preview=pv,plan_id=pv['plan_id']);check('late seed change refuses',r['status']=='conflict' and tree(p)==before)
 pv=req(mp,'upgrade_preview',seed_dir=str(seed))['result'];r=req(mp,'upgrade',preview=pv,plan_id=pv['plan_id']);assert r['status']=='ok_with_warnings',r
 check('legacy editable content kept', (base/'references/manage.md').read_text()=='user-owned\n');check('copied conflicting binding untouched','codex' in r['result']['binding_conflicts'] and (dst/'scripts/local_extra.py').read_text()=='# local binding');check('new upstream content and removed resources',(base/'references/recover.md').read_text()=='another change' and not (base/'references/domains.md').exists());check('original project work/profile unchanged',before['.qiming/profile.json']==tree(p)['.qiming/profile.json'] and before['.qiming/work/w-0001.json']==tree(p)['.qiming/work/w-0001.json'])
 # Fresh authoritative symlink/clean copy; native bundled upgrade should not reinstall the legacy Python runtime.
 p=t/'native-upgrade';p.mkdir();assert initialize(p,entry='none',goal='keep')['status']=='ok';mp=p/'.qiming/workspace.json';base=mp.parent/'qiming-user';pv=req(mp,'upgrade_preview',seed_dir='builtin')['result'];assert pv,r
 r=req(mp,'upgrade',preview=pv,plan_id=pv['plan_id']);assert r['status']=='ok',r
 check('bundled native migration removes unchanged legacy runtime',not (base/'scripts/qiming.py').exists() and 'qiming --stdin' in (base/'SKILL.md').read_text());check('entry policy and user goal preserved',not (p/'AGENTS.md').exists() and json.loads((mp.parent/'work/w-0001.json').read_text())['name']=='keep');check('new instance validates and native migration repeats',validate(mp,[],False)['status']=='ok')
 pv=req(mp,'upgrade_preview',seed_dir='builtin')['result'];r=req(mp,'upgrade',preview=pv,plan_id=pv['plan_id']);check('bundled repeat idempotent',r['status']=='ok' and r['changed']==[])
 p=t/'clean-copy';p.mkdir();assert initialize(p,hosts='codex')['status']=='ok';mp=p/'.qiming/workspace.json';base=mp.parent/'qiming-user';dst=p/'.agents/skills/qiming-user';dst.unlink();shutil.copytree(base,dst)
 seed=t/'seed-clean';shutil.copytree(repo/'skills/qiming',seed,ignore=shutil.ignore_patterns('__pycache__'));(seed/'references/recover.md').write_text('new backup guide');(seed/'references/domains.md').unlink()
 pv=req(mp,'upgrade_preview',seed_dir=str(seed))['result'];r=req(mp,'upgrade',preview=pv,plan_id=pv['plan_id']);assert r['status']=='ok',r
 check('nonconflicting copy binding upgraded atomically', (dst/'references/recover.md').read_text()=='new backup guide' and not (dst/'references/domains.md').exists() and (dst/'instance.json').read_bytes()==(base/'instance.json').read_bytes())
 p=t/'windows-layout';p.mkdir();assert initialize(p,entry='none')['status']=='ok';mp=p/'.qiming/workspace.json';ip=mp.parent/'qiming-user/instance.json';data=json.loads(ip.read_text());data['resources']=[{**r,'path':r['path'].replace('/',chr(92))} for r in data['resources']];ip.write_text(json.dumps(data));seed=repo/'skills/qiming';pv=req(mp,'upgrade_preview',seed_dir=str(seed))['result'];check('legacy Windows separators in preview',all(r['state']=='unchanged' for r in pv['resources']));r=req(mp,'upgrade',preview=pv,plan_id=pv['plan_id']);assert r['status']=='ok',r
 check('legacy Windows resource names normalized',all(chr(92) not in v['path'] for v in json.loads(ip.read_text())['resources']))
 p=t/'missing-local';p.mkdir();assert initialize(p,hosts='codex')['status']=='ok';mp=p/'.qiming/workspace.json';base=mp.parent/'qiming-user';dst=p/'.agents/skills/qiming-user';dst.unlink();shutil.copytree(base,dst);(base/'references/manage.md').unlink();seed=t/'missing-seed';shutil.copytree(repo/'skills/qiming',seed,ignore=shutil.ignore_patterns('__pycache__'));(seed/'references/recover.md').write_text('new upstream')
 old=tree(dst);pv=req(mp,'upgrade_preview',seed_dir=str(seed))['result'];r=req(mp,'upgrade',preview=pv,plan_id=pv['plan_id']);assert r['status']=='partial',r
 check('copy with missing preserved authority remains byte-identical',tree(dst)==old and 'codex' in r['result']['binding_conflicts'])
print(f'{len(checks)} upgrade interoperability checks passed: {checks}')
