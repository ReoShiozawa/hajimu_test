#!/usr/bin/env python3
"""Exercise the public generic compiler's actual artifacts with independent oracles."""
import argparse
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from conformance import canonical, decode, digest, execute, source_hash, verify_artifacts, write, write_junit
from inspect_ir import inspect
from examples.corpus import make

HERE = Path(__file__).resolve().parent
DEMO = HERE / "examples"
ADAPTER = HERE / "adapters"


def version(argv):
    run = subprocess.run(argv, capture_output=True, check=True, text=True)
    return (run.stdout or run.stderr).splitlines()[0]


def checked_run(args, cwd):
    return subprocess.run(args, cwd=cwd, check=True, capture_output=True, timeout=90)


def example(runtime, emitted, out, compiler_sha="", wasmcc=None):
    out.mkdir(exist_ok=False)
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        runtime = runtime.resolve(strict=True)
        py = sys.executable
        info = {"runtimeSha256":source_hash(runtime),"runtimeVersion":version([runtime,"--version"]),
                "python":platform.python_version(),"os":platform.system(),"osRelease":platform.release(),
                "arch":platform.machine(),"sourceSha256":source_hash(DEMO/"kernels.jp"),
                "schemaSha256":source_hash(DEMO/"kernels.json"),"compilerRevision":compiler_sha or "not supplied",
                "compilerReceiptSha256":None,"drivers":{p.name:source_hash(p) for p in ADAPTER.iterdir() if p.is_file()}}
        native = [py,str(ADAPTER/"native.py"),str(runtime),str(DEMO/"kernels.jp")]
        def backend(argv):
            return {"argv":argv,"xfails":{}}
        active = {"source":backend(native+["source"]),"bytecode":backend(native+["bytecode"])}
        if emitted:
            emitted=emitted.resolve(strict=True)
            att=decode((emitted/"receipt.json").read_text())
            if (att.get("format")!="hj-pure-receipt/1" or att.get("input") != info["sourceSha256"]
                or att.get("schema") != info["schemaSha256"] or set(att.get("files",{})) !=
                    {"kernels.c","kernels.h","kernels.ir.json","kernels.mjs"}):
                raise ValueError("receipt did not bind the exact public source, schema and artifact set")
            locked=verify_artifacts(emitted,att["files"])
            for name in locked:
                shutil.copyfile(emitted/name,cwd/name)
            info.update(compilerReceiptSha256=source_hash(emitted/"receipt.json"),generated=verify_artifacts(cwd,locked),
                        opCounts=inspect(decode((cwd/"kernels.ir.json").read_text())))
            node=shutil.which("node")
            cc=os.environ.get("CC","cc")
            info.update(node=version([node,"--version"]),cc=version([cc,"--version"]))
            active["esm"]=backend([node,str(ADAPTER/"module.mjs"),str(cwd/"kernels.mjs")])
            if os.name == "nt":
                active["c"]={"skip":"this example has no Windows shared-library build recipe"}
            else:
                lib=cwd/"kernel.so"
                checked_run([cc,"-std=c11","-O2","-fPIC","-shared",str(cwd/"kernels.c"),"-o",str(lib)],cwd)
                active["c"]=backend([py,str(ADAPTER/"ffi.py"),str(lib)])
                info["sharedLibrarySha256"]=source_hash(lib)
            if wasmcc:
                header=(cwd/"kernels.h").read_text()
                rec=re.search(r'hj_result hj_projectX\((hj_rec_[a-f0-9]+) ',header)
                if not rec:
                    raise ValueError("unknown projectX ABI")
                compiler=shutil.which(wasmcc) or str(Path(wasmcc).resolve())
                info["wasmCC"]=version([compiler,"--version"])
                # Freestanding fixture: no libc/sysroot/package download required.
                command=[compiler,"--target=wasm32","-ffreestanding","-nostdlib","-O2","-I",str(cwd),
                         "-DHJ_POINT="+rec[1],str(ADAPTER/"wasm.c"),str(cwd/"kernels.c"),"-Wl,--no-entry",
                         "-Wl,--export-memory","-Wl,--export=buffer","-Wl,--export=code","-Wl,--export=count",
                         "-Wl,--export=units","-Wl,--export=projection","-o",str(cwd/"kernel.wasm")]
                if os.environ.get("WASM_LD"):
                    command.insert(1,"-fuse-ld="+os.environ["WASM_LD"])
                checked_run(command,cwd)
                info["wasmSha256"]=source_hash(cwd/"kernel.wasm")
                active["wasm"]=backend([node,str(ADAPTER/"wasm.mjs"),str(cwd/"kernel.wasm")])
            else:
                active["wasm"]={"skip":"no freestanding wasm32 toolchain requested"}
        else:
            for key in ["esm","c","wasm"]:
                active[key]={"skip":"no direct compiler artifacts provided"}
        suites={"valid":active}
        if emitted:
            suites["bounded"]={k:(a if k not in ("source","bytecode") else
                {"skip":"official untyped numeric runtime has no checked-i32 contract"}) for k,a in active.items()}
            suites["js_shape"]={k:(a if k=="esm" else {"skip":"JavaScript object-shape boundary only"}) for k,a in active.items()}
        failed=False
        for kind,backends in suites.items():
            fixture=make(kind)
            write(out/(kind+".fixture.json"),fixture)
            rec=execute(fixture,backends,cwd,timeout=90)
            rec["environment"]=info
            write(out/(kind+".json"),rec)
            with (out/(kind+".xml")).open("xb") as stream:
                write_junit(rec,stream)
            for name,report in rec["backends"].items():
                print(f"{kind} {name}: {report['status']} ({len(report.get('cases',[]))})",report.get("reason",""))
            failed |= any(r["status"]=="FAIL" for r in rec["backends"].values())
        return int(failed)


if __name__=="__main__":
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument("--runtime",type=Path,required=True)
    args.add_argument("--emitted",type=Path)
    args.add_argument("--compiler-revision",default="")
    args.add_argument("--wasm-cc")
    args.add_argument("--out",type=Path,required=True)
    a=args.parse_args()
    sys.exit(example(a.runtime,a.emitted,a.out,a.compiler_revision,a.wasm_cc))
