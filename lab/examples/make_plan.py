#!/usr/bin/env python3
"""Create a fresh hash-locked example plan before any timings are collected."""
import argparse
import shutil
import sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from conformance import write,source_hash

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("generated",type=Path);p.add_argument("output",type=Path)
    p.add_argument("--browser",action="store_true")
    a=p.parse_args();a.output.mkdir(exist_ok=False)
    names=["browser.html","browser-probe.cjs","reference.mjs"] if a.browser else ["probe.mjs"]
    for name in names:shutil.copyfile(HERE/name,a.output/name)
    shutil.copyfile(a.generated/"kernels.mjs",a.output/"kernels.mjs")
    if a.browser:
        metrics=["cold.inputToLayoutNs","cold.inputToNextRafNs","warm.inputToLayoutNs","warm.inputToNextRafNs",
                 "browser.cdpMatchedCpuNs","browser.sampleRssBytes"]
        base=["node","browser-probe.cjs","browser.html","reference.mjs"]
        candidate=base[:-1]+["kernels.mjs"]
    else:
        metrics=["countShown.batchNs","process.wallNs","process.cpuNs","process.peakRssBytes"]
        base=["node","probe.mjs","kernels.mjs"]
        candidate=base # A/A calibration, not a speedup test
    pol={"schema":"hajimu.perf-policy.v1","seed":720126 if a.browser else 20270102,"resamples":10000 if a.browser else 8000,
         "alpha":.05,"minClusters":24,"margins":{k:1.1 for k in metrics}}
    write(a.output/"plan.json",{"schema":"hajimu.collection.v1","policy":pol,"lock":{x.name:source_hash(x) for x in a.output.iterdir()},
        "baseline":base,"candidate":candidate,"blocks":24,"timeoutSeconds":30 if a.browser else 15})

if __name__=="__main__":
    main()
