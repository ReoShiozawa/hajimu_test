#!/usr/bin/env python3
"""Preregister and collect AB/BA paired measurements from trusted local adapters.
Child must print exactly one JSON record: {check,metrics}. check is the SHA-256
of actual workload results, not elapsed time or an input-only checksum.
"""
import argparse
import os
import platform
import random
import re
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from conformance import canonical, decode, digest, exact_keys, source_hash, write
from paired import score

HOST_METRICS = {"process.wallNs","process.cpuNs","process.peakRssBytes"}


def measure_process(args, input_data, timeout):
    if not hasattr(os, "wait4"):
        raise RuntimeError("this local process sampler needs POSIX wait4")
    if not args or not all(isinstance(x,str) and x for x in args):
        raise ValueError("bad benchmark command")
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err, tempfile.TemporaryFile() as inp:
        inp.write(canonical(input_data).encode()); inp.seek(0)
        start=time.perf_counter_ns()
        proc=subprocess.Popen(args,stdin=inp,stdout=out,stderr=err,start_new_session=True)
        try:
            while True:
                pid,status,usage=os.wait4(proc.pid,os.WNOHANG)
                if pid:
                    proc.returncode=os.waitstatus_to_exitcode(status)
                    break
                if time.perf_counter_ns()-start > timeout*1e9:
                    raise TimeoutError("benchmark child timed out")
                time.sleep(0.001)
        finally:
            if proc.returncode is None:
                try: os.killpg(proc.pid,signal.SIGKILL)
                except ProcessLookupError: pass
                proc.wait()
        wall=time.perf_counter_ns()-start
        if proc.returncode != 0 or out.tell()>2**20 or err.tell()>2**20:
            raise ValueError("benchmark child failed or emitted excessive output")
        out.seek(0)
        sample=decode(out.read().decode())
    if not exact_keys(sample,["check","metrics"]) or not re.fullmatch(r"[a-f0-9]{64}",sample["check"]):
        raise ValueError("missing output checksum")
    metrics=sample["metrics"]
    if not isinstance(metrics,dict) or set(metrics)&HOST_METRICS:
        raise ValueError("invalid or reserved metric")
    # Darwin reports bytes; Linux reports KiB. Do not guess for another OS.
    if platform.system() not in ("Darwin","Linux"):
        raise ValueError("unknown peak RSS unit on this OS")
    metrics.update({"process.wallNs":[wall],"process.cpuNs":[(usage.ru_utime+usage.ru_stime)*1e9],
                    "process.peakRssBytes":[usage.ru_maxrss*(1 if platform.system()=="Darwin" else 1024)]})
    return sample


def collect(plan, output, cwd):
    if not exact_keys(plan,["schema","policy","lock","baseline","candidate","blocks","timeoutSeconds"]) or plan["schema"]!="hajimu.collection.v1":
        raise ValueError("invalid preregistration")
    from conformance import verify_artifacts
    fingerprints=verify_artifacts(cwd,plan["lock"])
    block_count=plan["blocks"];timeout=plan["timeoutSeconds"];policy=plan["policy"]
    if type(block_count) is not int or not 8<=block_count<=10000 or type(timeout) is not int or not 1<=timeout<=600:
        raise ValueError("unbounded benchmark settings")
    policy_sha=digest(canonical(policy).encode())
    score(policy,{"policySha256":policy_sha,"clusters":[]}) # reject malformed policy before starting
    output.mkdir(exist_ok=False)
    write(output/"preregistered.json",plan)
    order=["AB" if i%2==0 else "BA" for i in range(block_count)]
    rng=random.Random(policy["seed"])
    rng.shuffle(order)
    clusters=[]
    for i,seq in enumerate(order):
        challenge={"cluster":i,"seed":rng.randrange(2**31)}
        samples={}
        for label in seq:
            samples[label]=measure_process(plan["baseline" if label=="A" else "candidate"],challenge,timeout)
        if samples["A"]["check"]!=samples["B"]["check"]:
            raise ValueError("unequal workload results: block "+str(i))
        def metrics(side):
            r=samples[side]["metrics"]
            return {k:r[k] for k in policy["margins"]}
        clusters.append({"id":str(i),"order":seq,"base":metrics("A"),"candidate":metrics("B")})
        write(output/f"block-{i:04}.json",{"challenge":challenge,"order":seq,"measurements":samples})
    verify_artifacts(cwd,fingerprints)
    data={"policySha256":policy_sha,"clusters":clusters}
    write(output/"pairs.json",data)
    result=score(policy,data)
    result["environment"]={"arch":platform.machine(),"os":platform.system(),"osRelease":platform.release(),
                           "python":platform.python_version(),"planSha256":digest(canonical(plan).encode()),
                           "samplerSha256":source_hash(Path(__file__))}
    write(output/"result.json",result)
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("plan",type=Path);p.add_argument("out",type=Path)
    a=p.parse_args()
    try:
        plan=a.plan.resolve(); output=a.out.resolve()
        os.chdir(plan.parent)
        result=collect(decode(plan.read_text()),output,plan.parent)
        print(canonical(result));sys.exit(int(result["status"]!="PASS"))
    except (ValueError,OSError,RuntimeError,KeyError,TypeError) as e:
        sys.exit("measure: "+str(e))
