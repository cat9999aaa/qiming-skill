"""Legacy/native cooperation on disposable lockfiles. No running process is signalled to terminate."""
import fcntl, hashlib, json, os, socket, subprocess, sys, tempfile
from pathlib import Path as P
n=0
def ck(name,v):
    global n
    assert v,name
    n+=1
def ask(cmd,m,op,**args):
    r=dict(protocol='qiming.tool/1',op=op,request_id='s',workspace_manifest=str(m),args=args)
    z=subprocess.run(cmd+['--stdin'],input=json.dumps(r),text=True,capture_output=True,timeout=5)
    assert z.stdout,(z.returncode,z.stderr)
    return json.loads(z.stdout)
for cmd in [[sys.argv[1]],[sys.executable,sys.argv[2]]]:
    with tempfile.TemporaryDirectory() as d:
        ctl=P(d);m=ctl/'workspace.json';ops=ctl/'operations';ops.mkdir()
        lock=ops/'.lock';gate=ops/'.lock-break';other=ctl/'saved';other.write_bytes(b'my saved record')
        def status():return ask(cmd,m,'lock_status')['result']
        ck('unlocked',status()['state']=='unlocked')
        def fixture(pid,host=socket.gethostname(),run='run-1'):
            data=dict(host=host,pid=pid,run_id=run,created_at='1999-01-01T00:00:00Z')
            lock.write_text(json.dumps(data));return hashlib.sha256(lock.read_bytes()).hexdigest()
        def clear(checksum,run='run-1'):return ask(cmd,m,'lock_break',run_id=run,expected_sha256=checksum)
        h=fixture(os.getpid());ck('alive ignores age',status()['state']=='alive')
        ck('live retained',clear(h)['status']=='conflict' and lock.exists())
        h=fixture(os.getpid(),'not-the-local-host');ck('foreign unknown',status()['state']=='unknown')
        ck('foreign retained',clear(h)['status']=='conflict' and lock.exists())
        lock.write_bytes(b'not a JSON object');ck('unparseable unknown',status()['state']=='unknown')
        lock.unlink();lock.symlink_to(other);ck('nonregular unknown',status()['state']=='unknown' and status()['reason']=='not-regular-file');lock.unlink()
        child=subprocess.Popen([sys.executable,'-c','pass']);child.wait();h=fixture(child.pid)
        ck('confirmed stale',status()['state']=='stale' and status()['sha256']==h)
        ck('wrong id retained',clear(h,'different')['status']=='conflict' and lock.exists())
        ck('wrong thumbprint retained',clear('0'*64)['status']=='conflict' and lock.exists())
        with gate.open('a+') as gf:
            fcntl.flock(gf,fcntl.LOCK_EX)
            ck('other breaker respected',clear(h)['status']=='conflict' and lock.exists())
        rs=clear(h);ck('stale removed once',rs['status']=='ok' and not lock.exists() and rs['result']['removed_lock']['state']=='stale')
        ck('break leaves unrelated files',other.read_bytes()==b'my saved record' and gate.is_file())
        ck('unlocked after break',status()['state']=='unlocked')
print(f'{n} native/reference lock checks passed')

