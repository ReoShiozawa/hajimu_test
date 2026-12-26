"""はじむ v1.5.2 の公開 API を一時ディレクトリでテストする。"""
import pathlib
import subprocess
import sys
import textwrap
import tempfile
ROOT = pathlib.Path(__file__).resolve().parents[1]
RUNTIME = pathlib.Path(sys.argv[1]).resolve()
PLUGIN = pathlib.Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else ROOT / "hajimu_test.hjp"


def run(cwd, source, expected, *, env=None):
    program = cwd / "regression.jp"
    program.write_text(f'取り込む "{PLUGIN.as_posix()}" として P\n' + textwrap.dedent(source), encoding="utf-8")
    r = subprocess.run([RUNTIME, program], cwd=cwd, env=env,
                       capture_output=True, encoding="utf-8", timeout=60)
    assert not r.returncode and r.stdout.splitlines() == expected, (r.stdout, r.stderr, expected)


with tempfile.TemporaryDirectory() as tmp:
    d = pathlib.Path(tmp)
    import xml.etree.ElementTree as ET
    name = "A\tB\nC<&" + chr(0xfffe) + chr(0xffff) + "🙂"
    # Pass literal whitespace as Hajimu escapes; keep the two noncharacters in the source.
    literal = name.replace("\t", r"\t").replace("\n", r"\n")
    run(d, f'''
    P["equal"]("{literal}", 1, 2)
    print(P["junit"]("out.xml"))
    ''', ["真"])
    root = ET.parse(d / "out.xml").getroot()
    case = root.find("testcase")
    assert root.get("failures") == "1" and case is not None
    assert case.get("name") == name.replace(chr(0xfffe), "�").replace(chr(0xffff), "�"), repr(case.get("name"))
print("PASS public API regressions")
