"""Drive the public source or its compiled HJPB using the same corpus."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path


def main(runtime, src, mode):
    if mode not in ("source", "bytecode"):
        raise ValueError("unknown mode")
    cases = [json.loads(line) for line in sys.stdin]
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        # Native and bytecode differ only in entry point. Keep program+driver in
        # the same compilation unit; an import of .jp would not prove a HJPB run.
        entry = root / "program.jp"
        entry.write_text(Path(src).read_text(encoding="utf-8") + """
var cases = JSON解析(読み込む("./cases.json"))
for row in cases:
    var a = row["args"]
    var label = row["fn"]
    var answer = 0
    if label == "countShown" then
        answer = countShown(a[0], a[1])
    else
        if label == "sumUnits" then
            answer = sumUnits(a[0], a[1])
        else
            if label != "projectX" then
                throw "unknown case"
            end
            answer = projectX(a[0], a[1])
        end
    end
    表示(JSON化({"id":row["id"],"outcome":{"ok":answer},"after":a}))
end
""", encoding="utf-8")
        if mode == "bytecode":
            output = entry.with_suffix(".hjp")
            subprocess.run([runtime, "構築", str(entry), str(output)], cwd=root, check=True, capture_output=True)
            if output.read_bytes()[:4] != b"HJPB":
                raise RuntimeError("not official HJPB")
            entry = output
        # Isolate each batch to avoid the interpreter's total heap limit.
        for i in range(0, len(cases), 24):
            (root/"cases.json").write_text(json.dumps(cases[i:i+24]), encoding="utf-8")
            run = subprocess.run([runtime, entry], cwd=root, check=True, capture_output=True)
            sys.stdout.buffer.write(run.stdout)


if __name__ == "__main__":
    main(*sys.argv[1:])
