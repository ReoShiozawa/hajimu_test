"""公開APIを実はじむから起動し、独立オラクルで確かめる。"""
import json
import pathlib
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

root = pathlib.Path(__file__).resolve().parents[1]
runtime = pathlib.Path(sys.argv[1]).resolve()
plugin = root / "hajimu_test.hjp"

def splitmix(seed, lo, hi, count):
    """unsigned 64-bit wrap と rejection sampling の参照実装。"""
    mask = 2**64 - 1
    width = hi - lo + 1
    threshold = (2**64 - width) % width
    values = []
    while len(values) < count:
        seed = (seed + 0x9e3779b97f4a7c15) & mask
        z = ((seed ^ (seed >> 30)) * 0xbf58476d1ce4e5b9) & mask
        z = ((z ^ (z >> 27)) * 0x94d049bb133111eb) & mask
        z ^= z >> 31
        if z >= threshold:
            values.append(lo + z % width)
    return values

with tempfile.TemporaryDirectory() as temp:
    d = pathlib.Path(temp)
    golden = d / "golden.txt"
    golden.write_bytes("測定値\n".encode())
    huge = d / "huge.txt"
    with huge.open("wb") as f:
        f.truncate(8 * 1024 * 1024 + 1)
    src = d / "contract.haj"
    cases = [(0, -5, 5, 50), (123456, -2147483648, 2147483647, 32), (4294967295, 4, 4, 5)]
    out = [f'import "{plugin.as_posix()}" as P']
    # v1.5.2 JSON prints large numbers with limited decimal precision. Transport
    # each signed 32-bit integer as exact 16-bit limbs, never weaken the oracle.
    out += ["""function exact_limbs(values):
    var pairs = []
    for v in values:
        var hi = floor(v / 65536)
        push(pairs, [hi, v - hi * 65536])
    end
    return pairs
end"""]
    out += [f'print(json_encode(exact_limbs(P.seeded_integers({s},{lo},{hi},{n}))))' for s,lo,hi,n in cases]
    out += [
        'print(json_encode(exact_limbs(P["種付き整数"](0,-5,5,50))))',
        'print(json_encode(P.seeded_integers(-1,0,1,1)))',
        'print(json_encode(P.seeded_integers(1,0,1,100001)))',
        'print(json_encode(P.property("性質",[true,true],123)))',
        'print(json_encode(P.property("失敗",[true,false,true],123)))',
        'print(json_encode(P.expected_failure("XFAIL",false)))',
        'print(json_encode(P.expected_failure("XPASS",true)))',
        'print(json_encode(P.snapshot("一致","golden.txt","測定値\\n")))',
        'print(json_encode(P.snapshot("snapshot差分","golden.txt","測定X\\n")))',
        'print(json_encode(P.snapshot("未作成","absent.txt","x")))',
        'print(json_encode(P.snapshot("大きすぎる","huge.txt",""))) ',
        'print(json_encode(P.differential("近似",{"x":[1000001,1e-8]},{"x":[1000000,0]},1e-8,0.000002)))',
        'print(json_encode(P.differential("数値差分",{"x":[1,3]},{"x":[1,4]},0,0)))',
        'var start=P.monotonic_ms()',
        'print(json_encode(P.time_budget("時間",P.monotonic_ms()-start,5000)))',
        'print(json_encode(P.time_budget("超過",11,10)))',
        'print(json_encode(P.junit("result.xml")))',
        'print(json_encode(P.report()))',
        'print(json_encode(P.failures()))',
    ]
    src.write_text("\n".join(out)+"\n", encoding="utf-8")
    run = subprocess.run([runtime, src], cwd=d, capture_output=True, text=True,encoding="utf-8",timeout=30)
    assert run.returncode == 0, (run.stdout,run.stderr)
    data = list(map(json.loads, run.stdout.splitlines()))
    for limb_array in data[:4]:
        assert all(type(pair) is list and len(pair)==2 and type(pair[0]) is int
                   and -32768<=pair[0]<=32767 and type(pair[1]) is int and 0<=pair[1]<=65535
                   for pair in limb_array), limb_array
    for i, case in enumerate(cases):
        restored=[hi*65536+lo for hi,lo in data[i]]
        assert restored == splitmix(*case), (i,data[i])
    assert data[3] == data[0]
    assert data[4:6] == [None,None]
    assert data[6:-2] == [True,False,True,False,True,False,False,False,True,False,True,False,True], data
    assert data[-2][0:2] == [12,7], data[-2]
    by_name=dict(data[-1])
    assert "seed=123 case=1" in by_name["失敗"]
    assert "XPASS" in by_name["XPASS"]
    assert "byte=6" in by_name["snapshot差分"]
    assert '$["x"][1]' in by_name["数値差分"]
    xml=ET.parse(d/"result.xml").getroot()
    assert xml.get("tests")=="12" and xml.get("failures")=="7"
    assert not (d/"absent.txt").exists()
    assert golden.read_bytes()=="測定値\n".encode()
print("PASS seed oracle, property/expected failure, snapshot, differential, timing and JUnit")
