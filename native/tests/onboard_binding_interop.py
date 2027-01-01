"""Status is read-only and matches legacy host lifecycle; native subprocess PATH empty."""
import hashlib,json,os,shutil,subprocess,sys,tempfile
from pathlib import Path
repo=Path(__file__).resolve().parents[2];sys.path.insert(0,str(repo/'skills/qiming/scripts'))
from qiming_core.initialize import initialize
from qiming_core.host_binding import binding_preview,binding_status
bin=Path(sys.argv[1]).resolve()
checks=[]
def req(mp,op,**args):
    r=subprocess.run([str(bin),'--stdin'],input=json.dumps(dict(protocol='qiming.tool/1',request_id='test',workspace_manifest=str(mp),op=op,args=args)),text=True,capture_output=True,env={**os.environ,'PATH':''});return json.loads(r.stdout)
def snapshot(root):return {str(p.relative_to(root)):('link',os.readlink(p)) if p.is_symlink() else ('file',hashlib.sha256(p.read_bytes()).hexdigest()) if p.is_file() else ('dir',None) for p in root.rglob('*')}
def equal(root,mp,op,match=None,**args):
    prior=snapshot(root);rr=req(mp,op,**args);assert rr['changed']==[] and prior==snapshot(root),rr
    want=binding_preview(mp,args['host'],Path(args['host_root'])) if op=='binding_preview' else binding_status(mp,args['host'])
    assert rr['status']==(want['status'] if op=='binding_preview' else 'ok'),(rr,want)
    got=rr['result']
    if match:assert got['status']==want['status']==match,(got,want)
    for k in ('status','reason','host','workspace_manifest','instance_id','source_path','source_directory','binding_path','instruction_path','source_fingerprint','validation_diagnostics','method','instruction_bytes','context_coverage'):
      if k in want: assert got.get(k)==want[k],(k,got,want)
    checks.append((op,want['status']))
with tempfile.TemporaryDirectory() as d:
 root=Path(d)/'项目';root.mkdir();assert initialize(root,hosts='codex')['status']=='ok';mp=root/'.qiming/workspace.json';src=root/'.qiming/qiming-user';link=root/'.agents/skills/qiming-user'
 equal(root,mp,'binding_preview','ok',host='codex',host_root=str(root))
 equal(root,mp,'binding_preview','conflict',host='codex',host_root=str(root.parent))
 equal(root,mp,'binding_status','bound',host='codex')
 equal(root,mp,'binding_status','not-bound',host='opencode')
 (root/'AGENTS.override.md').write_text('shadowed');equal(root,mp,'binding_status','incomplete',host='codex');(root/'AGENTS.override.md').unlink()
 (root/'.qiming/startup.md').write_text('changed local context');equal(root,mp,'binding_status','stale-context',host='codex');assert req(mp,'refresh_context')['status']=='ok';equal(root,mp,'binding_status','bound',host='codex')
 link.unlink();shutil.copytree(src,link);equal(root,mp,'binding_status','bound-copy',host='codex')
 res=link/'references/manage.md';res.write_text('modified copy');equal(root,mp,'binding_status','stale-or-conflicting',host='codex');res.write_bytes((src/'references/manage.md').read_bytes())
 sr=src/'references/manage.md';original=sr.read_bytes();sr.write_text('modified source');equal(root,mp,'binding_preview','ok',host='codex',host_root=str(root));sr.write_bytes(original)
 original=(root/'AGENTS.md').read_bytes();(root/'AGENTS.md').write_bytes(original.replace('启明项目入口'.encode(),'改动标题'.encode()));equal(root,mp,'binding_status','incomplete',host='codex');(root/'AGENTS.md').write_bytes(original)
 md=json.loads(mp.read_text());md['extensions']['entry_policy']='none';mp.write_text(json.dumps(md));equal(root,mp,'binding_status','incomplete',host='codex');assert req(mp,'refresh_context')['status']=='ok';equal(root,mp,'binding_status','manual-entry',host='codex')
 md['state']='initializing';mp.write_text(json.dumps(md));equal(root,mp,'binding_preview','partial',host='codex',host_root=str(root));equal(root,mp,'binding_status','partial',host='codex')
print(f'{len(checks)} binding parity checks passed: {checks}')
