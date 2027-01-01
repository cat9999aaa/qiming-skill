"""Native entry recognition versus Python startup_status on actual local files."""
import hashlib
import json
import pathlib
import subprocess
import sys
import tempfile

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"skills/qiming/scripts"))
from qiming_core.startup import START, END, _inputs, _state, _region, startup_status

def native(binary, text, expected, saved_hash):
    row={"text":text,"expected":expected,"saved_hash":saved_hash}
    p=subprocess.run([binary,"inspect-entry"], input=json.dumps(row,ensure_ascii=False),text=True,capture_output=True,timeout=10)
    return json.loads(p.stdout) if p.returncode==0 else None

def signature(status): return {k:status[k] for k in ("status","reason") if k in status}

def main(binary):
    candidate=pathlib.Path(__file__).resolve().parents[1]/"skills/qiming/scripts/qiming.py"
    failures=[]; n=0
    with tempfile.TemporaryDirectory() as tmp:
        root=pathlib.Path(tmp); 
        subprocess.run([sys.executable,str(candidate),"init","--root",str(root),"--goal","Test startup region","--entry","agents","--hosts","codex"],capture_output=True,check=True)
        manifest=root/".qiming/workspace.json"; src=manifest.parent/"startup.md"; state_path=manifest.parent/"project-entrypoints.json"; entry=root/"AGENTS.md"
        original_state=json.loads(state_path.read_text()); _,_,_,blocks,_=_inputs(manifest); expected=blocks["AGENTS.md"]
        old_hash=hashlib.sha256(expected.encode()).hexdigest()
        stale=expected.replace("关键上下文","不同上下文")
        assert stale!=expected
        stale_hash=hashlib.sha256(stale.encode()).hexdigest()
        cases=[
            ("missing file",None,None),("missing markers","普通指令",old_hash),
            ("valid",expected,old_hash),("valid unicode surrounding","🐰中文😀\n"+expected+"\n原文",old_hash),
            ("valid CRLF",expected.replace("\n","\r\n"),old_hash),
            ("edited",stale,old_hash),("stale",stale,stale_hash),
            ("untracked",expected,None),("wrong fingerprint",expected,"0"*64),
            ("start only",START+"\n",old_hash),("end only",END,old_hash),
            ("reversed",END+START,old_hash),("extra start",START+expected,old_hash),
            ("extra end",expected+END,old_hash),("embedded marker suffix",expected+"\n"+START,old_hash),
            ("empty region",START+END,None),("same markers different spacing",START+"\r"+END,None),
            ("empty file","",old_hash),("marker near match","<!-- qiming:entry:START -->",old_hash),
        ]
        for label,value,saved in cases:
            if value is None: entry.unlink(missing_ok=True)
            else: entry.write_bytes(value.encode())
            state=dict(original_state);state["blocks"]={} if saved is None else {"AGENTS.md":saved}
            state_path.write_text(json.dumps(state,ensure_ascii=False))
            expected_status=signature(startup_status(manifest,"codex","AGENTS.md"))
            actual=native(binary,value,expected,saved)
            n+=1
            if actual!=expected_status: failures.append((label,expected_status,actual))
    for raw in ('[]','null','{}','{"text":12,"expected":"x","saved_hash":null}',
                '{"text":null,"expected":null,"saved_hash":null}',
                '{"text":null,"expected":"x","saved_hash":123}',
                r'{"text":"\uD800","expected":"x","saved_hash":null}'):
        n+=1
        p=subprocess.run([binary,"inspect-entry"],input=raw,text=True,capture_output=True,timeout=10)
        if p.returncode==0: failures.append(("unsupported raw input","nonzero exit",p.stdout))
    print(f"Entry-region oracle: {n-len(failures)}/{n}")
    for f in failures[:6]:print(repr(f))
    return bool(failures)

if __name__=="__main__":raise SystemExit(main(sys.argv[1]))
