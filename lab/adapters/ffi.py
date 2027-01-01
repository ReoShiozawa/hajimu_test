"""Exercise the actual compiled native C ABI and inspect pointees after the call."""
import ctypes as c
import json
import sys

I32 = c.c_int32
class Vec(c.Structure):
    _fields_ = [("data", c.POINTER(I32)), ("n", c.c_size_t)]
class Rec(c.Structure):
    _fields_ = [("x", I32), ("y", I32)]
class Result(c.Structure):
    _fields_ = [("code", c.c_int), ("value", I32)]


def run(library, rows):
    lib = c.CDLL(library)
    signatures = {"sumUnits": (Vec, Vec), "countShown": (Vec, I32), "projectX": (Rec, I32)}
    for line in rows:
        row = json.loads(line)
        name, args = row["fn"], row["args"]
        f = getattr(lib, "hj_" + name)
        f.argtypes = list(signatures[name])
        f.restype = Result
        stored = []
        passed = []
        for shape, value in zip(f.argtypes, args, strict=True):
            if shape is Vec:
                arr = (I32 * len(value))(*value)
                stored.append(arr)
                passed.append(Vec(arr, len(value)))
            elif shape is Rec:
                v = Rec(value["x"], value["y"])
                stored.append(v)
                passed.append(v)
            else:
                passed.append(value)
                stored.append(value)
        result = f(*passed)
        if result.code not in (0, 1) or (result.code and result.value != 0):
            raise ValueError("invalid status/result sentinel")
        after = [list(v) if isinstance(v, c.Array) else {"x":v.x,"y":v.y} if isinstance(v, Rec) else v for v in stored]
        print(json.dumps({"id":row["id"],"after":after,"outcome":
              {"refuse":"bounded-kernel"} if result.code else {"ok":result.value}}))


if __name__ == "__main__":
    run(sys.argv[1], sys.stdin)
