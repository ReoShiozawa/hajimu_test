"""Use an isolated receipt location, never overwrite the caller's evidence."""
import pathlib
import subprocess
import sys
import tempfile

root=pathlib.Path(__file__).resolve().parents[2]
with tempfile.TemporaryDirectory() as d:
    subprocess.run([sys.executable,root/"lab/run_example.py","--runtime",
        pathlib.Path(sys.argv[1]).resolve(),"--out",pathlib.Path(d)/"out"],check=True)
