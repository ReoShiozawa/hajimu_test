#!/usr/bin/env python3
"""Opt-in black-box mutation checks against the actual compiler CLI in a trusted checkout."""
import argparse
import copy
import json
import random
import subprocess
import sys
import tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from conformance import canonical, digest, source_hash, write


def check(driver,target):
    rng=random.Random(201136)
    src=(HERE/"kernels.jp").read_text(); manifest=json.loads((HERE/"kernels.json").read_text())
    variants=[]
    for expression in ["return point[\"absent\"]","return unknownLocal + offset",
                       "return length(offset)","return point[\"x\"] / offset",
                       "return \"notAnInteger\"","return point[\"x\"] and offset"]:
        variants.append(("source",src.replace('return point["x"] - point["y"] + offset',expression),manifest))
    for n in [-1,4097,0.5,True,"256"]:
        m=copy.deepcopy(manifest);m["functions"]["countShown"]["params"]["rows"]["max"]=n
        variants.append(("schema-bound",src,m))
    for key in ["unknown","missing","duplicate"]:
        m=copy.deepcopy(manifest)
        if key=="unknown":m["functions"]["countShown"]["returns"]="i99"
        elif key=="missing":m["functions"].pop("projectX")
        else:m["functions"]["notPresent"]=m["functions"]["projectX"]
        variants.append(("schema-signature",src,m))
    rng.shuffle(variants)
    with tempfile.TemporaryDirectory() as td:
        d=Path(td);jp=d/"example.jp";js=d/"schema.json";out=d/"out"
        rows=[]
        def invoke(*extras):
            return subprocess.run([sys.executable,driver,jp,js,out,*extras],text=True,capture_output=True,timeout=40)
        for i,(kind,code,schema) in enumerate(variants):
            jp.write_text(code);js.write_text(canonical(schema))
            result=invoke()
            # No corrupt artifacts should escape an unsuccessful build.
            if result.returncode==0 or out.exists():
                raise ValueError(f"compiler accepted invalid fixture {i} ({kind})")
            rows.append({"i":i,"kind":kind,"sourceSha256":source_hash(jp),"schemaSha256":source_hash(js),
                         "diagnosticClass":result.stderr.strip().split(":")[0],"exit":result.returncode})
        jp.write_text(src);js.write_text(canonical(manifest))
        if invoke().returncode!=0 or invoke("--verify").returncode!=0:
            raise ValueError("valid compiler control failed")
        for file in ["kernels.c","kernels.h","kernels.ir.json","kernels.mjs","receipt.json"]:
            p=out/file;b=p.read_bytes()
            try:
                p.write_bytes(b+b" ")
                if invoke("--verify").returncode==0:raise ValueError("stale artifact accepted")
                rows.append({"kind":"changed-artifact","file":file,"result":"refused"})
            finally:p.write_bytes(b)
    write(target,{"schema":"hajimu.compiler-contract.v1","seed":201136,"compilerDriverSha256":source_hash(driver),
                  "cases":rows,"status":"PASS"})

if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("compiler",type=Path);ap.add_argument("receipt",type=Path)
    a=ap.parse_args();check(a.compiler.resolve(),a.receipt)
