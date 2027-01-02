"""Synthetic interoperability tests; Python is the legacy oracle, not a runtime dependency."""
from pathlib import Path
import json, os, subprocess, sys, tempfile, hashlib, shutil
from contextlib import contextmanager
from copy import deepcopy
bin=Path(sys.argv[1]).resolve()
repo=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(repo/'skills/qiming/scripts'))
from qiming_core.initialize import initialize as old_init
from qiming_core.validate import validate as old_validate
from qiming_core.host_binding import binding_status as old_binding
from qiming_core.bootstrap import _bytes
checks=[]
def ck(name,cond):
    assert cond,name
    checks.append(name)
def run(*args,stdin=None):
    c=subprocess.run([str(bin),*args],input=stdin,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,env={**os.environ,'PATH':''})
    try: r=json.loads(c.stdout)
    except Exception: raise AssertionError((c.returncode,c.stdout,c.stderr))
    return r
def req(op,args,manifest=''):
    return run('--stdin',stdin=json.dumps(dict(protocol='qiming.tool/1',request_id='test',workspace_manifest=str(manifest),op=op,args=args)))
def filetree(path):
    return {str(p.relative_to(path)):hashlib.sha256(p.read_bytes()).hexdigest() for p in path.rglob('*') if p.is_file() and not p.is_symlink()}
def get(p):return json.loads(p.read_text())
with tempfile.TemporaryDirectory() as td:
    top=Path(td);a=top/'项目 A';a.mkdir(); m=a/'.qiming/workspace.json'
    r=run('init','--root',str(a),'--dry-run','--preset','dev')
    ck('preview without writes',r['status']=='ok' and list(a.iterdir())==[] and 'incidents' in r['result']['collections'])
    (a/'AGENTS.md').write_bytes(b'untouched\r\n')
    r=run('init','--root',str(a),'--goal','交付第一章','--hosts','codex,claude')
    ck('fresh init and 2 host bindings',r['status']=='ok' and len(r['result']['bound_hosts'])==2)
    ck('real preserved user CRLF',(a/'AGENTS.md').read_bytes().startswith(b'untouched\r\n'))
    ck('real generated goal',get(a/'.qiming/work/w-0001.json')['name']=='交付第一章')
    ck('native workspace validates in old tool',old_validate(m,[],False)['status']=='ok')
    binding=old_binding(m,'codex')
    expected=('bound-copy','copy') if os.name=='nt' else ('bound','symlink')
    ck('old tool recognizes native Codex binding',(binding['status'],binding.get('method'))==expected)
    b=filetree(a);r=run('init','--root',str(a),'--hosts','codex,claude')
    ck('byte-idempotence',r['status']=='ok' and r['changed']==[] and b==filetree(a))
    data=get(m);data['extensions']['entry_policy']='agents';m.write_text(json.dumps(data));u=a/'CLAUDE.md';u.write_bytes(b'prefix\r\n'+u.read_bytes()+b'\r\nsuffix')
    r=run('init','--root',str(a)); ck('policy removes only owned region',r['status']=='ok' and b'prefix\r\n' in u.read_bytes() and b'suffix' in u.read_bytes() and b'qiming:entry' not in u.read_bytes())
    b=top/'旧项目';b.mkdir();rr=old_init(b,goal='Preserve me',hosts='codex')
    assert rr['status']=='ok',rr
    (b/'.qiming/qiming-user/references/adapt.md').write_text('owned user bytes\n')
    prior=filetree(b);r=run('init','--root',str(b),'--goal','replace?')
    ck('existing legacy workspace retains edited resources and manifest',r['status']=='ok' and r['changed']==[] and prior==filetree(b))
    c=top/'bootstrap';c.mkdir();control=c/'nested/control';mp=control/'workspace.json'
    man=dict(protocol='qiming.workspace/1',workspace_id='ws1',state='initializing',profile='p/profile.json',init_journal='journal/init.json',roots={'project':{'location':'../..','access':'read-write'}},extensions={'entry_policy':'none','preserve':{'v':123}})
    pr={'protocol':'qiming.profile/1','collections':{},'mappings':{},'custom':'keep'}
    arg={'root':str(c),'control_dir':str(control),'manifest':man,'profile':pr,'initialization_id':'initX'}
    r=req('bootstrap',arg);ck('custom nested bootstrap',r['status']=='ok' and len(r['changed'])==3)
    ck('bootstrap repeats with unchanged bytes',req('bootstrap',arg)['changed']==[])
    mo={'initialization_id':'unexpected','instance_manifest':{'instance_id':'ins-target'}}
    r=req('materialize',mo,mp);ck('wrong marker refuses materialization',r['status']=='conflict' and not (control/'qiming-user').exists())
    mo['initialization_id']='initX';mo['resource_plan']=[{'source':'references/adapt.md','path':'custom.md','sha256':'0'*64}]
    r=req('materialize',mo,mp);ck('mismatched source refuses resource writes',r['status']=='conflict' and not (control/'qiming-user').exists())
    mo['resource_plan'][0]['sha256']=hashlib.sha256((repo/'skills/qiming/references/adapt.md').read_text(encoding='utf8').encode()).hexdigest()
    r=req('materialize',mo,mp);ck('custom resource and explicit instance ID',r['status']=='ok' and (control/'qiming-user/custom.md').is_file() and get(mp)['instance']['id']=='ins-target')
    prior=filetree(c);r=req('materialize',mo,mp);ck('materialize retry side-effect free',r['status']=='ok' and prior==filetree(c) and r['changed']==[])
    d=top/'legacy-resume';d.mkdir();control=d/'.qiming';control.mkdir();mp=control/'workspace.json'
    orig=deepcopy(man);orig['profile']='profile.json';orig['init_journal']='init.json';orig['roots']['project']['location']='..';mp.write_bytes(_bytes(orig));before=mp.read_bytes()
    r=req('bootstrap',{**arg,'root':str(d),'control_dir':str(control),'manifest':orig})
    ck('old canonical bytes not normalized on resume',r['status']=='ok' and before==mp.read_bytes())
    e=top/'partial';e.mkdir();control=e/'.qiming';mp=control/'workspace.json'
    r=req('bootstrap',{**arg,'root':str(e),'control_dir':str(control),'manifest':orig});mp.unlink();r=run('init','--root',str(e),'--dry-run')
    ck('journal-only dry run',r['status']=='ok' and not mp.exists())
    r=run('init','--root',str(e));ck('journal-only resume',r['status']=='ok' and get(mp)['state']=='ready')
    outside=top/'outside';outside.mkdir();foreign=top/'foreign';foreign.mkdir();(foreign/'.qiming').symlink_to(outside)
    r=run('init','--root',str(foreign));ck('never follow control symlinks',r['status']=='conflict' and not list(outside.iterdir()))
    f=top/'unknown';f.mkdir();(f/'.qiming').mkdir();(f/'.qiming/x').write_text('original')
    prior=filetree(f);r=run('init','--root',str(f));ck('unrecognized control left byte-identical',r['status']!='ok' and filetree(f)==prior)
    g=top/'bad';g.mkdir();bad=deepcopy(pr);bad['collections']={'work':{'root':'x','mapping':'x'}};r=req('bootstrap',{**arg,'root':str(g),'control_dir':str(g/'.qiming'),'profile':bad});ck('invalid profile => zero disk mutation',r['status']=='error' and not list(g.iterdir()))
    g=top/'manual';g.mkdir();r=run('init','--root',str(g),'--entry','none');ck('manual only',r['status']=='ok' and not (g/'AGENTS.md').exists() and not (g/'.agents').exists())
    # Exercise the public protocol directly and roll back new output with the old transaction engine.
    h=top/'refresh';h.mkdir();old_init(h,goal='ready',hosts='codex');mp=h/'.qiming/workspace.json'
    members=['AGENTS.md','CLAUDE.md','GEMINI.md','.qiming/project-entrypoints.json']
    before={x:(h/x).read_bytes() for x in members}
    (h/'.qiming/startup.md').write_text('真正的本地改动。\n')
    r=req('refresh_context',{},mp);ck('refresh updates native context with hashes',r['status']=='ok' and r['changed'] and all('before_sha256' in x and 'after_sha256' in x for x in r['changed']) and '真正的本地改动。' in (h/'AGENTS.md').read_text())
    from qiming_core.transactions import reconcile
    from qiming_core.journal import plan_fingerprint
    journal=Path(r['result']['journal_ref']);j=get(journal);ck('old journal fingerprint compatible',j['plan_fingerprint']==plan_fingerprint(j['plan']) and j['state']=='completed')
    rr=reconcile(mp,journal,'rollback');ck('old reconcile rolls back all generated file bytes',rr['status']=='ok' and before=={x:(h/x).read_bytes() for x in members})
    r=req('bind',{'host':'opencode'},mp);ck('bind explicit OpenCode',r['status']=='ok' and r['result']['host']=='opencode' and (h/'.opencode/skills/qiming-user/SKILL.md').exists())
    r=req('bind',{'host':'opencode'},mp);ck('bind repeat does not rewrite',r['status']=='ok' and not r['changed'])
    allbefore={x:(h/x).read_bytes() for x in members};(h/'GEMINI.md').write_text('<!-- qiming:entry:start -->modified by user<!-- qiming:entry:end -->');(h/'.qiming/startup.md').write_text('Next source to refresh\n')
    r=req('refresh_context',{},mp);ck('an edited region refuses before changing other entries',r['status']=='conflict' and r['changed']==[] and allbefore['AGENTS.md']==(h/'AGENTS.md').read_bytes())
    r=req('init',{});ck('wire init without root refuses',r['status']=='error')
    r=run('init','--root',str(top),'--goal','sk-'+('A'*24),'--dry-run');ck('credential-like goal is rejected',r['status']=='conflict')
    r=run('init','--root',str(top),'--goal','https://example.invalid/?api_key=synthetic','--dry-run');ck('credential-bearing URL not persisted',r['status']=='conflict')
    r=run('init','--root',str(top),'--goal','build task-flow; a five word example with task-id','--dry-run');ck('normal engineering text accepted',r['status']=='ok')
    for filename in ('.qiming/START.md','.qiming/startup.md','AGENTS.md','.qiming/qiming-user/SKILL.md'):
        body=(a/filename).read_text();assert 'qiming' in body and not 'qiming.py' in body,(filename,body)
    for file in ('quickstart.md','quickstart.en.md','quickstart.ja.md','quickstart.zh-TW.md'):
        body=(a/'.qiming/qiming-user/references'/file).read_text();assert 'qiming init --root .' in body and 'qiming.py' not in body and 'python3 ' not in body,file
    ck('all first-use material points to native binary in four locales',True)
print(f'{len(checks)} onboarding integration checks passed')
for s in checks:print('  '+s)

