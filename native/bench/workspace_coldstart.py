"""Compare fresh processes on a previously initialized project; output contains no paths or project data."""
import argparse, datetime, hashlib, json, os, pathlib, platform, statistics, subprocess, sys, time

p=argparse.ArgumentParser()
p.add_argument("native",type=pathlib.Path)
p.add_argument("reference",type=pathlib.Path)
p.add_argument("project",type=pathlib.Path)
p.add_argument("--pairs",type=int,default=11)
opts=p.parse_args()
exe=opts.native.resolve(); reference=opts.reference.resolve(); project=opts.project.resolve()
manifest=project/".qiming"/"workspace.json"
if not manifest.is_file() or not 2<=opts.pairs<=1000: raise SystemExit("Expected initialized workspace and 2..1000 pairs")
output={"schema":"qiming.native.coldstart/1","utc":datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
 "claim":"fresh CLI process elapsed time including spawn and JSON IO; OS cache not flushed; not development or whole-project speed",
 "platform":platform.system()+" "+platform.machine(),"python":platform.python_version(),
 "native_binary_sha256":hashlib.sha256(exe.read_bytes()).hexdigest(),"reference_cli_sha256":hashlib.sha256(reference.read_bytes()).hexdigest(),
 "pairs_per_operation":opts.pairs,"alternation":"reference first for pair 1 and every odd pair; native first for even pairs","operations":{}}
for op in ("inspect","scope_check"):
    times={"reference":[],"native":[]}
    for i in range(opts.pairs):
        observations=[]
        for side in (("reference","native") if i%2==0 else ("native","reference")):
            data=json.dumps(dict(protocol="qiming.tool/1",request_id="benchmark",op=op,args={"start_dir":str(project)},workspace_manifest=str(manifest)))
            cmd=([sys.executable,str(reference)] if side=="reference" else [str(exe)])+["--stdin"]
            env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1")
            t=time.perf_counter_ns()
            res=subprocess.run(cmd,cwd=project,input=data,capture_output=True,text=True,timeout=30,env=env)
            times[side].append(time.perf_counter_ns()-t)
            if res.returncode: raise SystemExit(f"{op}: {side} failed")
            result=json.loads(res.stdout)
            if result["status"]!="ok": raise SystemExit(f"{op}: unexpected task status")
            observations.append(result)
        if observations[0]!=observations[1]: raise SystemExit(f"{op}: results differ")
    med={k:statistics.median(v)/1e6 for k,v in times.items()}
    output["operations"][op]={"exact_parity":opts.pairs,"elapsed_ns":times,"median_ms":med,"ratio":med["reference"]/med["native"]}
print(json.dumps(output,ensure_ascii=False,indent=2))
