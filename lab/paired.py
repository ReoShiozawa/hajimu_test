#!/usr/bin/env python3
"""Paired block bootstrap of the geometric mean of within-block latency ratios."""
import argparse
import math
import random
import statistics
import sys
from pathlib import Path
from conformance import canonical, decode, digest, exact_keys, write


def valid_num(x):
    return type(x) in (float, int) and math.isfinite(x) and x > 0


def score(policy, data):
    """Each unique block is one independent paired run, not one interaction/frame.
    For each metric, first aggregate repeats within block using its median. Paired
    log-ratios are then cluster-resampled with replacement. For simultaneous
    claims across K metrics, use a Bonferroni-adjusted one-sided bound.
    """
    if not exact_keys(policy, ["schema", "seed", "resamples", "alpha", "minClusters", "margins"]):
        raise ValueError("invalid policy fields")
    if policy["schema"] != "hajimu.perf-policy.v1" or type(policy["seed"]) is not int:
        raise ValueError("invalid policy identity")
    n, draws, alpha = policy["minClusters"], policy["resamples"], policy["alpha"]
    if type(n) is not int or not 8 <= n <= 10000 or type(draws) is not int or not 1000 <= draws <= 100000:
        raise ValueError("insufficient policy budget")
    margins = policy["margins"]
    if not valid_num(alpha) or alpha > 0.10 or type(margins) is not dict or not 1 <= len(margins) <= 24:
        raise ValueError("invalid error budget or metrics")
    if any(not valid_num(x) or not 1 <= x <= 2 for x in margins.values()):
        raise ValueError("margin is a ratio between 1 and 2")
    if draws * alpha / len(margins) < 10:
        raise ValueError("too few bootstrap draws for adjusted tail")
    if not exact_keys(data, ["policySha256", "clusters"]) or data["policySha256"] != digest(canonical(policy).encode()):
        raise ValueError("policy mismatch; do not retune after measurement")
    blocks = data["clusters"]
    if type(blocks) is not list or len(blocks) > 10000:
        raise ValueError("bad cluster count")
    ids, ratios = set(), {key: [] for key in margins}
    for block in blocks:
        if not exact_keys(block, ["id", "order", "base", "candidate"]):
            raise ValueError("invalid block")
        if not isinstance(block["id"], str) or not block["id"] or block["id"] in ids or block["order"] not in ["AB", "BA"]:
            raise ValueError("invalid or duplicate block ID/order")
        ids.add(block["id"])
        for side in ["base", "candidate"]:
            if not exact_keys(block[side], margins):
                raise ValueError("missing required measurement")
        for metric in margins:
            a, b = block["base"][metric], block["candidate"][metric]
            if type(a) is not list or type(b) is not list or not a or len(a) != len(b) or not all(type(x) in (int,float) and math.isfinite(x) and x>=0 for x in a+b):
                raise ValueError("missing/negative/unpaired repeats")
            # A coarse clock may legitimately report 0 for one short event.
            # Never substitute a floor or drop it. The paired log-ratio needs
            # a strictly positive block *median*, not every individual sample.
            if min(statistics.median(a),statistics.median(b)) <= 0:
                return {"status":"INCONCLUSIVE","clusters":len(blocks),"reason":"zero block median (clock resolution)"}
            ratios[metric].append(math.log(statistics.median(b)) - math.log(statistics.median(a)))
    if len(blocks) < n or abs(sum(b["order"] == "AB" for b in blocks) - sum(b["order"] == "BA" for b in blocks)) > 1:
        return {"status": "INCONCLUSIVE", "clusters": len(blocks), "reason": "too few balanced independent blocks"}
    out = {}
    for metric, values in sorted(ratios.items()):
        rng = random.Random(policy["seed"])
        simulated = sorted(sum(rng.choices(values, k=len(values))) / len(values) for _ in range(draws))
        index = math.ceil((1-alpha/len(margins))*draws)-1
        upper = math.exp(simulated[index])
        out[metric] = dict(estimate=math.exp(statistics.fmean(values)), upper=upper,
                           margin=margins[metric], passes=upper <= margins[metric])
    return {"status": "PASS" if all(x["passes"] for x in out.values()) else "NONINFERIORITY_NOT_SHOWN",
            "clusters": len(blocks), "metrics": out, "policySha256": data["policySha256"],
            "inputSha256": digest(canonical(data).encode())}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ["policy", "data", "receipt"]:
        p.add_argument(name, type=Path)
    args = p.parse_args()
    try:
        result = score(decode(args.policy.read_text()), decode(args.data.read_text()))
        write(args.receipt, result)
        sys.exit(int(result["status"] != "PASS"))
    except (ValueError, OSError) as exc:
        sys.exit("paired: " + str(exc))
