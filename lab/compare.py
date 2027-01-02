#!/usr/bin/env python3
"""Compare real-device/backend receipts; do not compare different fixtures silently."""
import argparse
import sys
from pathlib import Path
from conformance import canonical, decode, write


def rows(receipt):
    if receipt.get("schema") != "hajimu.receipt.v1":
        raise ValueError("unsupported receipt schema")
    indexed={}
    for backend,report in receipt["backends"].items():
        cases=report.get("cases",[])
        if not cases:
            indexed[(backend,"@backend")]=report["status"]
        for row in cases:
            key=(backend,row["id"])
            if key in indexed: raise ValueError("duplicate receipt case")
            indexed[key]=row["status"]
    return indexed


def environment(receipt):
    if "environment" in receipt:
        return receipt["environment"]
    # The standalone conformance CLI stores host fields at the top level.
    return {k:receipt[k] for k in ("os","osRelease","arch","python") if k in receipt}


def compare(old,new):
    for key in ["seed","inputSha256","fixtureSha256"]:
        if key not in old or key not in new or old[key]!=new[key]:
            raise ValueError(f"unmatched fixtures: {key}")
    a,b=rows(old),rows(new)
    changed=[]
    for k in sorted(set(a)|set(b)):
        was,now=a.get(k,"ABSENT"),b.get(k,"ABSENT")
        if was!=now:changed.append({"backend":k[0],"id":k[1],"before":was,"after":now})
    def serious(change):
        return change["after"] in ("FAIL","XPASS") or (change["before"]=="PASS" and change["after"] in ("XFAIL","SKIP","ABSENT"))
    return {"schema":"hajimu.receipt-diff.v1","status":"REVIEW" if any(map(serious,changed)) else "OK",
            "changes":changed,"oldEnvironment":environment(old),"newEnvironment":environment(new),
            "outstandingFailures":[{"backend":k[0],"id":k[1],"status":v} for k,v in sorted(b.items()) if v in ("FAIL","XPASS")]}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ["baseline","candidate","report"]:p.add_argument(k,type=Path)
    a=p.parse_args()
    try:
        r=compare(decode(a.baseline.read_text()),decode(a.candidate.read_text()))
        write(a.report,r)
        sys.exit(int(r["status"]!="OK" or bool(r["outstandingFailures"])))
    except (KeyError,ValueError,OSError) as err:sys.exit("compare: "+str(err))
