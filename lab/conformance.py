#!/usr/bin/env python3
"""Reproducible differential checks for local, trusted backend adapters (stdlib only)."""
import argparse
import hashlib
import json
import platform
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

MAX_CASES = 25000
MAX_OUTPUT = 32 * 1024 * 1024


def canonical(value):
    """Preserve bool vs number, reject NaN/Infinity; normalize key order only."""
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True,
                      separators=(",", ":"))


def decode(raw):
    def object_pairs(pairs):
        mapping = dict(pairs)
        if len(mapping) != len(pairs):
            raise ValueError("duplicate JSON key")
        return mapping
    def prohibited(value):
        raise ValueError("non-finite number: " + value)
    return json.loads(raw, object_pairs_hook=object_pairs, parse_constant=prohibited)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def source_hash(path):
    with path.open("rb") as stream:
        h = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            h.update(chunk)
        return h.hexdigest()


def exact_keys(obj, keys):
    return type(obj) is dict and set(obj) == set(keys)


def verify_artifacts(root, lock):
    """Lock files by SHA-256, not by filename or a self-reported backend version."""
    if not isinstance(lock, dict) or not lock:
        raise ValueError("empty artifact lock")
    root = root.resolve(strict=True)
    result = {}
    for name, expected in lock.items():
        candidate = root / name
        if not name or Path(name).is_absolute() or ".." in Path(name).parts:
            raise ValueError("nonlocal artifact path")
        resolved = candidate.resolve(strict=True)
        if not resolved.is_relative_to(root) or not resolved.is_file():
            raise ValueError("artifact outside root")
        actual = source_hash(resolved)
        if actual != expected:
            raise ValueError(f"artifact has changed: {name}")
        result[name] = actual
    return result


def check_ir(instructions, allowed_ops, *, max_nodes=100000, max_depth=128):
    """Validate the opcode allowlist in an instruction forest, recursively.
    The compiler owns typing/semantics. Unknown objects are never executable.
    Every instruction is {op, args}, where args mix JSON literals and child ops.
    """
    if not isinstance(instructions, list) or not instructions or not allowed_ops:
        raise ValueError("empty IR or empty policy")
    stack = [(item, 0, True) for item in instructions]
    nodes = 0
    while stack:
        item, depth, instruction = stack.pop()
        nodes += 1
        if nodes > max_nodes or depth > max_depth:
            raise ValueError("IR budget exceeded")
        if isinstance(item, dict):
            if not exact_keys(item, ["op", "args"]) or item["op"] not in allowed_ops or type(item["args"]) is not list:
                raise ValueError("unsupported instruction or opcode")
            stack.extend((arg, depth + 1, False) for arg in item["args"])
        elif instruction or type(item) not in (str, int, bool, type(None)):
            raise ValueError("unsupported IR literal")
    return nodes


def check_corpus(plan):
    if not exact_keys(plan, ("schema", "seed", "cases")) or plan["schema"] != "hajimu.fixture.v1":
        raise ValueError("invalid fixture schema")
    cases = plan["cases"]
    if type(plan["seed"]) is not int or type(cases) is not list or not 1 <= len(cases) <= MAX_CASES:
        raise ValueError("invalid seed or corpus length")
    ids = set()
    for case in cases:
        if not exact_keys(case, ("id", "fn", "args", "expect")):
            raise ValueError("invalid test case")
        cid, fn, args, exp = (case[k] for k in ("id", "fn", "args", "expect"))
        if not (type(cid) is str and cid and cid not in ids and type(fn) is str and fn and type(args) is list):
            raise ValueError("invalid/duplicate case id or arguments")
        ids.add(cid)
        if not (exact_keys(exp, ["ok"]) or (exact_keys(exp, ["refuse"]) and type(exp["refuse"]) is str and exp["refuse"])):
            raise ValueError("expected ok value or refusal class")
        canonical(case)
    return cases


def adapter_input(cases):
    # Do not leak the independent oracle/expectation to the system under test.
    return "".join(canonical({key: c[key] for key in ("id", "fn", "args")}) + "\n" for c in cases)


def evaluate(cases, lines, xfails=None):
    """Missing, reordered, duplicate, extra, or malformed output is always fatal."""
    xfails = {} if xfails is None else xfails
    if len(lines) != len(cases):
        raise ValueError(f"backend returned {len(lines)} rows; expected {len(cases)}")
    if set(xfails) - {c["id"] for c in cases}:
        raise ValueError("unknown expected-failure ID")
    results = []
    for case, line in zip(cases, lines):
        observed = decode(line)
        if not exact_keys(observed, ("id", "outcome", "after")) or observed["id"] != case["id"]:
            raise ValueError("missing/reordered case or missing post-call input")
        same_inputs = canonical(observed["after"]) == canonical(case["args"])
        same_result = canonical(observed["outcome"]) == canonical(case["expect"])
        status = "PASS" if same_result and same_inputs else "FAIL"
        reason = "" if same_inputs else "input mutation"
        if same_inputs and not same_result:
            reason = "oracle mismatch"
        if case["id"] in xfails:
            known = xfails[case["id"]]
            if not exact_keys(known, ("why", "outcome")) or type(known["why"]) is not str or not known["why"]:
                raise ValueError("an expected failure requires a reason and exact known wrong result")
            if status == "PASS":
                status, reason = "XPASS", known["why"]
            elif same_inputs and canonical(observed["outcome"]) == canonical(known["outcome"]):
                status, reason = "XFAIL", known["why"]
        row = {"id": case["id"], "status": status}
        if status != "PASS":
            row.update(reason=reason, case=case, observed=observed)
        results.append(row)
    return results


def run_backend(argv, cwd, payload, timeout):
    """Use only explicitly supplied trusted local adapters; no shell interpolation."""
    if not argv or any(type(token) is not str or not token for token in argv):
        raise ValueError("invalid adapter command")
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        run = subprocess.run(argv, input=payload.encode(), stdout=out, stderr=err,
                             cwd=cwd, timeout=timeout, check=False)
        if run.returncode or out.tell() > MAX_OUTPUT or err.tell() > MAX_OUTPUT:
            # Backtraces may contain user paths/credentials. Do not log stderr by default.
            raise ValueError(f"adapter exit={run.returncode}, stdoutBytes={out.tell()}, stderrBytes={err.tell()}")
        out.seek(0)
        # Unicode separators such as U+2028 are valid inside JSON strings.
        return [line.decode() for line in out.read().splitlines()]


def execute(plan, backends, cwd, timeout=30):
    cases = check_corpus(plan)
    payload = adapter_input(cases)
    reports = {}
    non_skipped = 0
    for name, spec in backends.items():
        if exact_keys(spec, ["skip"]) and type(spec["skip"]) is str and spec["skip"]:
            reports[name] = {"status": "SKIP", "reason": spec["skip"]}
            continue
        if not exact_keys(spec, ["argv", "xfails"]):
            raise ValueError("invalid backend specification")
        non_skipped += 1
        try:
            lines = run_backend(spec["argv"], cwd, payload, timeout)
            rows = evaluate(cases, lines, spec["xfails"])
            bad = any(row["status"] in ("FAIL", "XPASS") for row in rows)
            reports[name] = {"status": "FAIL" if bad else "PASS", "cases": rows}
        except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
            reports[name] = {"status": "FAIL", "reason": str(exc)}
    if not non_skipped:
        raise ValueError("all backends skipped")
    return {"schema": "hajimu.receipt.v1", "seed": plan["seed"],
            "fixtureSha256": digest(canonical(plan).encode()),
            "inputSha256": digest(payload.encode()), "backends": reports}


def write_junit(receipt, target):
    root = ET.Element("testsuites")
    for backend, rep in receipt["backends"].items():
        suite = ET.SubElement(root, "testsuite", name=backend)
        counts = dict(tests=0, failures=0, skipped=0)
        for row in rep.get("cases", [dict(id=backend, status=rep["status"], reason=rep.get("reason", ""))]):
            counts["tests"] += 1
            node = ET.SubElement(suite, "testcase", name=row["id"])
            if row["status"] in ("FAIL", "XPASS"):
                counts["failures"] += 1
                ET.SubElement(node, "failure", type=row["status"]).text = canonical(row)
            if row["status"] in ("XFAIL", "SKIP"):
                counts["skipped"] += 1
                ET.SubElement(node, "skipped", type=row["status"]).text = row["reason"]
        suite.attrib.update({k: str(v) for k, v in counts.items()})
    ET.ElementTree(root).write(target, encoding="utf-8", xml_declaration=True)


def write(path, obj):
    # Avoid replacing previous receipts/inputs on an accidental rerun.
    with Path(path).open("x", encoding="utf-8") as out:
        out.write(canonical(obj) + "\n")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("spec", type=Path)
    p.add_argument("receipt", type=Path)
    p.add_argument("--junit", type=Path)
    args = p.parse_args()
    cwd = args.spec.resolve().parent
    spec = decode(args.spec.read_text())
    if not exact_keys(spec, ["schema", "commit", "lock", "fixture", "backends"]) or spec["schema"] != "hajimu.suite.v1":
        raise ValueError("invalid suite spec")
    before = verify_artifacts(cwd, spec["lock"])
    if spec["fixture"] not in before:
        raise ValueError("fixture must be hash locked")
    plan = decode((cwd / spec["fixture"]).read_text())
    receipt = execute(plan, spec["backends"], cwd)
    receipt.update(artifacts=verify_artifacts(cwd, before), commit=spec["commit"],
                   suiteSha256=source_hash(args.spec), os=platform.system(), osRelease=platform.release(),
                   arch=platform.machine(), python=platform.python_version())
    write(args.receipt, receipt)
    if args.junit:
        with args.junit.open("xb") as target:
            write_junit(receipt, target)
    return int(any(b["status"] == "FAIL" for b in receipt["backends"].values()))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, KeyError) as err:
        sys.exit("conformance: " + str(err))
