"""Corrupt contracts deliberately: gates must go red, not retry or silently skip."""
import copy
import io
import json
import math
import os
import random
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"lab"))
import conformance as c
from paired import score
from inspect_ir import inspect
from examples.corpus import make
import measure

def plan():
    return {"schema":"hajimu.fixture.v1","seed":123,"cases":[
        {"id":"edge","fn":"myKernel","args":[[True,0]],"expect":{"ok":4}}]}

def obs(outcome=None,after=None):
    return c.canonical({"id":"edge","outcome":outcome or {"ok":4},"after":[[True,0]] if after is None else after})

class CaseTests(unittest.TestCase):
    def test_jsonl_unicode_separators(self):
        line=c.canonical({"ok":"a\u2028b\u2029c\u0085d"})
        argv=[sys.executable,"-c","import sys;sys.stdout.buffer.write(sys.stdin.buffer.read())"]
        self.assertEqual(c.run_backend(argv,ROOT,line+"\r\n"+line+"\n",10),[line,line])

    def test_exact_outcomes(self):
        a=c.check_corpus(plan())
        self.assertNotIn("expect",c.adapter_input(a))
        self.assertEqual(c.evaluate(a,[obs()])[0]["status"],"PASS")
        self.assertEqual(c.evaluate(a,[obs(after=[[1,0]])])[0]["reason"],"input mutation")
        self.assertEqual(c.evaluate(a,[obs({"ok":True})])[0]["status"],"FAIL")
        known={"edge":{"why":"upstream 12","outcome":{"ok":7}}}
        for observed,expected in [(obs(),"XPASS"),(obs({"ok":7}),"XFAIL"),(obs({"ok":6}),"FAIL"),
                                  (obs({"ok":7},[[True,3]]),"FAIL")]:
            self.assertEqual(c.evaluate(a,[observed],known)[0]["status"],expected)
        a[0]["expect"]={"refuse":"overflow"}
        self.assertEqual(c.evaluate(a,[obs({"refuse":"overflow"})])[0]["status"],"PASS")
        self.assertEqual(c.evaluate(a,[obs({"refuse":"wrong-type"})])[0]["status"],"FAIL")

    def test_missing_extra_and_json(self):
        for rows in [[],[obs(),obs()],['{"id":"another"}'],['{"v":1,"v":2}'],['NaN'],['Infinity']]:
            with self.subTest(rows=rows),self.assertRaises(ValueError):
                c.evaluate(c.check_corpus(plan()),rows)
        p=plan();p["cases"]*=2
        with self.assertRaises(ValueError): c.check_corpus(p)

    def test_cli_and_junit(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp); (d/"fixture.json").write_text(c.canonical(plan()))
            (d/"adapter.py").write_text('import sys\nsys.stdin.read()\nprint('+repr(obs())+')')
            spec={"schema":"hajimu.suite.v1","commit":"local-test","fixture":"fixture.json","lock":
                  {k:c.source_hash(d/k) for k in ["fixture.json","adapter.py"]},
                  "backends":{"native":{"argv":[sys.executable,"adapter.py"],"xfails":{}},"device":{"skip":"not attached"}}}
            def run(n):
                (d/"spec.json").write_text(c.canonical(spec))
                return subprocess.run([sys.executable,ROOT/"lab/conformance.py",d/"spec.json",d/f"{n}.json",
                    "--junit",d/f"{n}.xml"],capture_output=True)
            self.assertEqual(run(1).returncode,0)
            from compare import compare
            receipt=c.decode((d/"1.json").read_bytes())
            nested={"os":"other","arch":"test","node":"v1"}
            diff=compare(receipt,{**receipt,"environment":nested})
            self.assertEqual(diff["oldEnvironment"],{k:receipt[k] for k in ("os","osRelease","arch","python")})
            self.assertEqual(diff["newEnvironment"],nested)
            self.assertEqual(ET.parse(d/"1.xml").find("testsuite[@name='device']").attrib["skipped"],"1")
            spec["backends"]["native"]["xfails"]={"edge":{"why":"example","outcome":{"ok":42}}}
            self.assertEqual(run(2).returncode,1)
            self.assertEqual(ET.parse(d/"2.xml").find(".//failure").get("type"),"XPASS")
            (d/"adapter.py").write_text("print('not trusted')")
            self.assertNotEqual(run(3).returncode,0)
            self.assertFalse((d/"3.json").exists())

    def test_hashes_and_source_lock(self):
        with tempfile.TemporaryDirectory() as temp:
            d=Path(temp);(d/"module").write_bytes(b"ok")
            self.assertEqual(c.verify_artifacts(d,{"module":c.digest(b"ok")}),{"module":c.digest(b"ok")})
            for path in ["..","../module",str(d/"module")]:
                with self.assertRaises(ValueError):c.verify_artifacts(d,{path:c.digest(b"ok")})
            with self.assertRaises(ValueError):c.verify_artifacts(d,{"module":"forged"})

    def test_missing_adapter_and_all_skip(self):
        with tempfile.TemporaryDirectory() as t:
            r=c.execute(plan(),{"dead":{"argv":[str(Path(t)/"missing")],"xfails":{}}},Path(t))
            self.assertEqual(r["backends"]["dead"]["status"],"FAIL")
            with self.assertRaises(ValueError):c.execute(plan(),{"n":{"skip":"offline"}},Path(t))

    def test_corpus_is_reproducible(self):
        for mode in ["valid","bounded","js_shape"]:
            a=make(mode)
            self.assertEqual(a,make(mode))
            self.assertEqual(len(c.check_corpus(a)),len(a["cases"]))

class DiffTests(unittest.TestCase):
    def test_rollbacks_and_incompatible_seeds(self):
        from compare import compare
        r={"schema":"hajimu.receipt.v1","seed":3,"inputSha256":"i","fixtureSha256":"f","backends":
           {"source":{"status":"PASS","cases":[{"id":"A","status":"PASS"},{"id":"B","status":"XFAIL"}]}}}
        s=copy.deepcopy(r)
        s["backends"]["source"]["cases"][0]["status"]="FAIL"
        s["backends"]["source"]["cases"][1]["status"]="PASS"
        out=compare(r,s)
        self.assertEqual(out["status"],"REVIEW")
        self.assertEqual(len(out["outstandingFailures"]),1)
        self.assertEqual(compare(r,r)["changes"],[])
        self.assertEqual(compare(s,s)["outstandingFailures"],out["outstandingFailures"])
        self.assertEqual(compare(r,{**r,"backends":{}})["status"],"REVIEW")
        with self.assertRaises(ValueError):compare(r,{**r,"seed":7})


class IRTests(unittest.TestCase):
    def test_recursive_fuzz(self):
        """A hidden unknown opcode must fail regardless of the depth in the tree."""
        rng=random.Random(10391)
        for i in range(240):
            n={"op":"drop" if i%2 else "ret","args":[rng.randrange(-9,9)]}
            for _ in range(rng.randrange(1,12)): n={"op":"wrap","args":[n]}
            if i%2:
                with self.assertRaises(ValueError):c.check_ir([n],{"ret","wrap"})
            else:
                self.assertGreater(c.check_ir([n],{"ret","wrap"}),1)
        with self.assertRaises(ValueError):c.check_ir([{"op":"ok","args":[1]}],{"ok"},max_nodes=1)

    def test_compiler_ir_header(self):
        fn={"ast":["function","f",[],{"ast":["block",{"ast":["ret",{"ast":["int",4]}]}]}]}
        ir={"format":"hj-pure-ir/1","arithmetic":"checked-i32","ownership":"read-only","tree":{"ast":["program",fn]}}
        self.assertEqual(inspect(ir)["ret"],1)
        for key,bad in [("arithmetic","wrap"),("ownership","shared"),("format","v2")]:
            with self.assertRaises(ValueError):inspect({**ir,key:bad})
        for node in [{"ast":["new_call"]},{"ast":["bin","/",{},{}]},{"ast":["each","i",{},{}],"max_iterations":8192}]:
            altered=copy.deepcopy(ir);altered["tree"]["ast"][1]["ast"][-1]["ast"][1]=node
            with self.assertRaises(ValueError):inspect(altered)

class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.pol={"schema":"hajimu.perf-policy.v1","seed":513,"alpha":0.05,"resamples":4096,
                  "minClusters":8,"margins":{"warm":1.03,"cold":1.10}}
        self.data={"policySha256":c.digest(c.canonical(self.pol).encode()),"clusters":[
            {"id":str(i),"order":("AB","BA")[i%2],
             "base":{"warm":[10,20],"cold":[4]},"candidate":{"warm":[10.2,20.4],"cold":[4.04]}} for i in range(12)]}
    def test_known_constant_multipliers(self):
        result=score(self.pol,self.data)
        self.assertEqual(result["status"],"PASS")
        for k,v in [("cold",1.01),("warm",1.02)]:
            self.assertAlmostEqual(result["metrics"][k]["upper"],v)
        self.assertEqual(score(self.pol,self.data),result)
        for b in self.data["clusters"]: b["candidate"]["warm"]=[10.9,21.8]
        self.assertEqual(score(self.pol,self.data)["status"],"NONINFERIORITY_NOT_SHOWN")
    def test_clock_quantization(self):
        for b in self.data["clusters"]:
            b["base"]["warm"]=[0,10,20];b["candidate"]["warm"]=[0,10,20]
        self.assertEqual(score(self.pol,self.data)["status"],"PASS")
        self.data["clusters"][0]["base"]["warm"]=[0,0,20]
        self.assertEqual(score(self.pol,self.data)["status"],"INCONCLUSIVE")
    def test_rank_statistic_against_independent_brute_list(self):
        import statistics
        for i,b in enumerate(self.data["clusters"]):
            b["candidate"]["cold"]=[3+i/7]
        rng=random.Random(513); series=[]
        for _ in range(4096):
            idx=rng.choices(range(12),k=12)
            series.append(statistics.geometric_mean(self.data["clusters"][i]["candidate"]["cold"][0]/4 for i in idx))
        upper=sorted(series)[math.ceil(.975*4096)-1]
        self.assertAlmostEqual(score(self.pol,self.data)["metrics"]["cold"]["upper"],upper,places=12)
    def test_missing_or_invalid(self):
        for mut in [lambda d:d["clusters"][0]["candidate"].pop("cold"),lambda d:d.update(policySha256="changed"),
                    lambda d:d["clusters"][1].update(id="0"),lambda d:d["clusters"][0]["base"].update(warm=[True,1]),
                    lambda d:d["clusters"][0]["base"].update(warm=[float("nan"),1])]:
            d=copy.deepcopy(self.data);mut(d)
            with self.assertRaises(ValueError):score(self.pol,d)
        self.assertEqual(score(self.pol,{**self.data,"clusters":self.data["clusters"][:4]})["status"],"INCONCLUSIVE")
        for b in self.data["clusters"]:b["order"]="AB"
        self.assertEqual(score(self.pol,self.data)["status"],"INCONCLUSIVE")
    @unittest.skipUnless(hasattr(os,"wait4") and sys.platform in ("linux","darwin"),"wait4 sampler")
    def test_real_child_sampler(self):
        script='import hashlib,json,sys; v=sum(range(10000)); print(json.dumps({"check":hashlib.sha256(str(v).encode()).hexdigest(),"metrics":{"custom":[1]}}))'
        sample=measure.measure_process([sys.executable,"-c",script],{"seed":1},5)
        self.assertGreater(sample["metrics"]["process.cpuNs"][0],0)
        self.assertGreater(sample["metrics"]["process.peakRssBytes"][0],0)
        with self.assertRaises(ValueError):measure.measure_process([sys.executable,"-c","raise Exception()"],{},3)

if __name__=="__main__":
    unittest.main()
