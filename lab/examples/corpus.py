"""Deterministic independent answers, no import from the compiler or its test code."""
import itertools
import random

SEED = 125033
I = 2147483647


def make(which):
    cases = []
    rng = random.Random(SEED)
    def add(fn, args, expected=None, *, refuse=False):
        cases.append({"id":f"{fn}-{len(cases):04}","fn":fn,"args":args,
                      "expect":{"refuse":"bounded-kernel"} if refuse else {"ok":expected}})
    if which == "valid":
        # Include zero, ties, reversed orders, negatives, unmatched lengths,
        # integer extreme *valid* results and the exact 4096 element upper bound.
        for n in range(5):
            for values in itertools.product((-1,0,1), repeat=n):
                for limit in (-1,0,1):
                    add("countShown", [list(values),limit],len([v for v in values if not v < limit]))
        for n in [0,1,4,31,4095,4096]:
            a = [rng.randrange(-5,5) for _ in range(n)]
            add("countShown",[a,0],n-sum(x<0 for x in a))
            b = [rng.randrange(-6,6) for _ in a]
            add("sumUnits",[a,b],sum(map(int.__mul__,a,b)))
        for _ in range(88):
            n = rng.randrange(0,32)
            a = [rng.randrange(-100,100) for _ in range(n)]
            b = [rng.randrange(-100,100) for _ in range(n+rng.randrange(0,2))]
            add("sumUnits",[a,b],sum(x*y for x,y in zip(a,b)) if len(a)==len(b) else -1)
            x,y,z = [rng.randrange(-10000,10001) for _ in range(3)]
            add("projectX",[{"x":x,"y":y},z],(x+z)-y)
        add("projectX",[{"x":-I-1,"y":0},0],-I-1)
        add("sumUnits",[[I],[1]],I)
    elif which == "bounded":
        add("countShown",[[0]*4097,0],refuse=True)
        for a,b in [([I],[2]),([-I-1],[-1]),([I,1],[1,1]),([-I-1,-1],[1,1]),([I,2,-2],[1,1,1])]:
            add("sumUnits",[a,b],refuse=True)
        for x,y,z in [(I,-1,0),(-I-1,1,0),(I,-1,-1),(I,0,1)]:
            add("projectX",[{"x":x,"y":y},z],refuse=True)
    elif which == "js_shape":
        for a,n in [(None,0),([True],0),(["0"],0),([0.5],0),([I+1],0),([],False)]:
            add("countShown",[a,n],refuse=True)
        for p in [{},{"x":0},{"x":0,"y":0,"z":0},[],{"x":0,"y":None}]:
            add("projectX",[p,0],refuse=True)
    else:
        raise ValueError("unknown corpus")
    return {"schema":"hajimu.fixture.v1","seed":SEED,"cases":cases}
