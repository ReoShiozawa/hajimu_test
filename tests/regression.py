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
    P["検証位置"]("a&b.jp", 12)
    P["equal"]("{literal}", 1, 2)
    print(P["junit"]("out.xml"))
    ''', ["真"])
    root = ET.parse(d / "out.xml").getroot()
    case = root.find("testcase")
    assert case.get("file") == "a&b.jp" and case.get("line") == "12"
    assert case.findtext("failure").startswith("a&b.jp:12 ")
    assert root.get("failures") == "1" and case is not None
    assert case.get("name") == name.replace(chr(0xfffe), "�").replace(chr(0xffff), "�"), repr(case.get("name"))
    run(d, '''
    print(P["一致"]("順序", {"a":[1,無],"b":真}, {"b":真,"a":[1,無]}))
    print(P["不一致"]("型", {"a":"1"}, {"a":1}))
    print(P["not_equal"]("キー", {"a":無}, {"b":無}))
    print(P["close"]("相対", 1000001, 1000000, 0, 0.000002))
    print(P["相対近似"]("絶対", 0, 0.01, 0.01, 0))
    print(P["equal"]("差分", {"a":[1,2]}, {"a":[1,3]}))
    print(P["失敗詳細"]()[0][1])
    print(P["not_equal"]("同じ", {"a":無}, {"a":無}))
    print(P["close"]("範囲外", 0, 0, 0, 1))
    print(P["report"]())
    P["reset"]()
    print(P["failures"]())
    ''', ["真"]*5 + ["偽", '$["a"][1] 実測: 2 期待: 3', "偽", "偽",
                   "[8, 3, [差分, 同じ, 範囲外]]", "[]"])
print("PASS public API regressions")
