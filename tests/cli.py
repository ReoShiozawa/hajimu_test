"""hajimu test の終了コード・後処理・失敗後の継続を検証する。"""
import pathlib
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

root = pathlib.Path(__file__).resolve().parents[1]
runtime = pathlib.Path(sys.argv[1]).resolve()
source = (root / "examples/test_suite.jp").read_text(encoding="utf-8").replace(
    '"hajimu_test"', f'"{root.as_posix()}/hajimu_test.hjp"')

for prefix, failures in [("", 0), ('if 状態["入力"] == 3 then\n        throw "停止"\n    end\n    ', 1)]:
    with tempfile.TemporaryDirectory() as temp:
        script = pathlib.Path(temp) / "test_suite.jp"
        script.write_text(source.replace('return 状態["入力"]', prefix + 'return 状態["入力"]'), encoding="utf-8")
        result = subprocess.run([runtime, "test", script.name], cwd=temp, capture_output=True, timeout=20)
        assert result.returncode == failures, result
        suite = ET.parse(script.with_name("result.xml")).getroot()
        assert suite.attrib["failures"] == str(failures)
        cases = suite.findall("testcase")
        assert len(cases) == 5 and cases[3].attrib["name"] == "二乗 2"
        assert cases[4].find("failure") is None
        if failures:
            assert "停止" in cases[2].attrib["name"]
print("PASS CLI status, exceptions, parameterized tests and cleanup")
