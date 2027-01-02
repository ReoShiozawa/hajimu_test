"""Independent structural and opcode inspection of the emitted hj-pure-ir/1 format."""
from conformance import exact_keys


OPS = frozenset("program function block let const set each if ret name int bool string bin un at field call".split())
BINARY = frozenset("== != <= >= < > + - * and or".split())


def inspect(ir):
    if not exact_keys(ir, ["format","arithmetic","ownership","tree"]) or (ir["format"],ir["arithmetic"],ir["ownership"]) != (
            "hj-pure-ir/1","checked-i32","read-only"):
        raise ValueError("unsupported header")
    stack = [(ir["tree"],0)]
    counts = {}
    while stack:
        node, depth = stack.pop()
        if depth>96 or sum(counts.values()) > 50000:
            raise ValueError("IR size/depth limit")
        if not isinstance(node,dict) or "ast" not in node or set(node) - {"ast","line","column","type","limit","key","max_iterations"}:
            raise ValueError("unrecognized IR shape")
        ast = node["ast"]
        if type(ast) is not list or not ast or type(ast[0]) is not str or ast[0] not in OPS:
            raise ValueError("unknown opcode")
        op = ast[0]
        counts[op] = counts.get(op,0)+1
        if op == "bin" and (len(ast)!=4 or ast[1] not in BINARY):
            raise ValueError("unknown binary operator")
        if op == "un" and (len(ast)!=3 or ast[1] not in ("-","not")):
            raise ValueError("unknown unary operator")
        if op == "each" and not (type(node.get("max_iterations")) is int and 0<=node["max_iterations"]<=4096):
            raise ValueError("unbounded loop")
        for item in ast[1:]:
            if type(item) is dict:
                stack.append((item,depth+1))
            elif type(item) is list and (op != "function" or not all(type(x) is str for x in item)):
                raise ValueError("unexpected nested IR item")
            elif type(item) not in (dict,list,bool,int,str):
                raise ValueError("unexpected IR literal")
    if ir["tree"]["ast"][0] != "program" or "function" not in counts:
        raise ValueError("incomplete IR")
    return counts
