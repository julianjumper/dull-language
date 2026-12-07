#!/usr/bin/env python3
"""Correctness oracles for the tiling and matmul terms

Evaluates terms on concrete nested lists, a term is correct if it gives the same value as the start
term. Supports the point-free tiling encoding and the de Bruijn lambda encoding.

Usage:
  oracle.py selftest
  oracle.py tiling-cases [--k 32]
  oracle.py check-pointfree START OUT [--dim 4] [--tile 2]
  oracle.py check-lambda START OUT [--sizes N=2,M=2] [--arrays xss=4x4,a=4x3,b=3x8]
"""
import json
import re
import sys


# s-expressions

def parse(text):
    tokens = text.replace("(", " ( ").replace(")", " ) ").split()

    def term(i):
        if tokens[i] == "(":
            i += 1
            items = []
            while tokens[i] != ")":
                item, i = term(i)
                items.append(item)
            return items, i + 1
        return tokens[i], i + 1

    result, end = term(0)
    if end != len(tokens):
        raise ValueError("trailing tokens in " + text)
    return result


def show(term):
    return term if isinstance(term, str) else "(" + " ".join(show(t) for t in term) + ")"


class IllTyped(Exception):
    pass


def require(condition, message):
    if not condition:
        raise IllTyped(message)


def is_array(x):
    return isinstance(x, list)


def split(k, xs):
    require(is_array(xs), "split of a scalar")
    require(isinstance(k, int) and k > 0 and len(xs) % k == 0, f"split {k} of length {len(xs)}")
    return [xs[i:i + k] for i in range(0, len(xs), k)]


def join(xs):
    require(is_array(xs) and all(is_array(r) for r in xs), "join of a 1D array")
    return [y for r in xs for y in r]


def transpose(xs):
    require(is_array(xs) and xs and all(is_array(r) for r in xs), "transpose of a 1D array")
    require(len({len(r) for r in xs}) == 1, "transpose of a ragged array")
    return [list(c) for c in zip(*xs)]


def opaque_f(v):
    require(not is_array(v), "f applied to an array")
    return 3 * v + 1


def opaque_g(v):
    require(not is_array(v), "g applied to an array")
    return 2 * v + 5


def nested(dims, index=()):
    """Array with a distinct number per index"""
    if not dims:
        return sum(v * 10 ** k for k, v in enumerate(index))
    return [nested(dims[1:], index + (i,)) for i in range(dims[0])]


# point-free evaluator

def pointfree(term, tile):
    """Function of a point-free term, every split uses tile"""
    if term == "J":
        return join
    if term == "T":
        return transpose
    if term == "f":
        return opaque_f
    if term == "g":
        return opaque_g
    if term == "Id":
        return lambda xs: xs
    if isinstance(term, list) and term[0] in ("S", "Split") and len(term) == 2:
        return lambda xs: split(tile, xs)
    if isinstance(term, list) and term[0] in ("M", "Map") and len(term) in (2, 3):
        g = pointfree(term[-1], tile)

        def mapped(xs):
            require(is_array(xs), "map over a scalar")
            return [g(x) for x in xs]
        return mapped
    if isinstance(term, list) and term[0] == "O" and len(term) == 3:
        outer, inner = pointfree(term[1], tile), pointfree(term[2], tile)
        return lambda xs: outer(inner(xs))
    raise IllTyped("unknown point-free term " + show(term))


def strip_trigger(term):
    """Removes the TileND trigger"""
    if isinstance(term, list) and term[0] == "TileND":
        return term[2]
    return term


def map_depth(term):
    """Dimension of the input array"""
    if isinstance(term, list) and term[0] in ("M", "Map"):
        return 1 + map_depth(term[-1])
    if isinstance(term, list) and term[0] == "O":
        return max(map_depth(term[1]), map_depth(term[2]))
    return 0


def check_pointfree(start, out, dim=4, tile=2):
    start = strip_trigger(parse(start) if isinstance(start, str) else start)
    out = parse(out) if isinstance(out, str) else out
    x = nested([dim] * map_depth(start))
    expected = pointfree(start, tile)(x)
    try:
        got = pointfree(out, tile)(x)
    except (IllTyped, TypeError) as error:
        return "ILL-TYPED: " + str(error)
    return "EQUAL" if got == expected else "DIFFERENT"


# de bruijn lambda evaluator

def peano(term):
    n = 0
    while isinstance(term, list) and term[0] == "S":
        n, term = n + 1, term[1]
    require(term == "Z", "bad de Bruijn index")
    return n


class Closure:
    def __init__(self, body, env):
        self.body, self.env = body, env


def curried(op):
    return lambda x: lambda y: op(x, y)


BUILTINS = {
    "add": curried(lambda x, y: x + y),
    "mul": curried(lambda x, y: x * y),
    "f": opaque_f,
}


def apply(fun, arg, globals_):
    if isinstance(fun, Closure):
        return evaluate(fun.body, [arg] + fun.env, globals_)
    require(callable(fun), "application of a non-function")
    return fun(arg)


def size(term, globals_):
    if isinstance(term, list) and term[0] == "Tile":  # old size encoding
        term = term[1]
    if isinstance(term, str) and term.isdigit():
        return int(term)
    require(isinstance(term, str) and term in globals_, "unknown size " + show(term))
    return globals_[term]


def evaluate(term, env, globals_):
    if isinstance(term, str):
        if term.isdigit():
            return int(term)
        if term in BUILTINS:
            return BUILTINS[term]
        require(term in globals_, "unbound name " + term)
        return globals_[term]
    head, args = term[0], term[1:]
    ev = lambda t: evaluate(t, env, globals_)
    if head == "Var":
        index = peano(args[0])
        require(index < len(env), "free de Bruijn index")
        return env[index]
    if head == "Lam":
        return Closure(args[0], env)
    if head == "App":
        return apply(ev(args[0]), ev(args[1]), globals_)
    if head == "Map":
        fun, xs = ev(args[0]), ev(args[1])
        require(is_array(xs), "map over a scalar")
        return [apply(fun, x, globals_) for x in xs]
    if head == "Split":
        return split(size(args[0], globals_), ev(args[1]))
    if head == "Join":
        return join(ev(args[0]))
    if head == "Transpose":
        return transpose(ev(args[0]))
    if head == "Zip":
        xs, ys = ev(args[0]), ev(args[1])
        require(is_array(xs) and is_array(ys) and len(xs) == len(ys), "zip of mismatched arrays")
        return [(x, y) for x, y in zip(xs, ys)]
    if head in ("Fst", "Snd"):
        pair = ev(args[0])
        require(isinstance(pair, tuple), head + " of a non-pair")
        return pair[0] if head == "Fst" else pair[1]
    if head in ("Reduce", "ReduceSeq"):
        op, acc, xs = ev(args[0]), ev(args[1]), ev(args[2])
        require(is_array(xs), "reduce over a scalar")
        for x in xs:
            acc = apply(apply(op, acc, globals_), x, globals_)
        return acc
    raise IllTyped("unknown constructor " + head)


def check_lambda(start, out, globals_):
    expected = evaluate(parse(start), [], globals_)
    try:
        got = evaluate(parse(out), [], globals_)
    except (IllTyped, TypeError, IndexError) as error:
        return "ILL-TYPED: " + str(error)
    return "EQUAL" if got == expected else "DIFFERENT"


# elevate notation to point-free s-expression

def from_elevate(text, k):
    """Elevate notation to a right nested (O ...) chain"""
    tokens = re.findall(r"\*|!|\(|\)|\bo\b|[JTSf]", text)
    position = 0

    def peek():
        return tokens[position] if position < len(tokens) else None

    def take(expected=None):
        nonlocal position
        token = tokens[position]
        assert expected is None or token == expected, (token, expected, text)
        position += 1
        return token

    def composition():
        stages = [factor()]
        while peek() == "o":
            take("o")
            stages.append(factor())
        chain = stages[-1]
        for stage in reversed(stages[:-1]):
            chain = ["O", stage, chain]
        return chain

    def factor():
        if peek() == "*":
            take("*")
            if peek() == "!":
                take("!")
            return ["Map", factor()]
        if peek() == "(":
            take("(")
            inner = composition()
            take(")")
            return inner
        atom = take()
        return ["Split", k] if atom == "S" else atom

    result = composition()
    assert position == len(tokens), text
    return result


# tileND oracles from elevate tiling.scala: (d, input dims, gold)
ELEVATE_ORACLES = [
    (1, 1, "J o **(f) o S"),
    (1, 2, "J o ***(f) o S"),
    (1, 3, "J o ****(f) o S"),
    (1, 4, "J o *****(f) o S"),
    (2, 2, "J o **(J) o *(T) o ****(f) o *(T) o **(S) o S"),
    (2, 3, "J o **(J) o *(T) o *****(f) o *(T) o **(S) o S"),
    (2, 4, "J o **(J) o *(T) o ******(f) o *(T) o **(S) o S"),
    (3, 3, "J o **(J) o ****(J) o ***(T) o *(T) o **(T) o ******(f) o "
           "**(T) o *(T) o ***(T) o ****(S) o **(S) o S"),
    (3, 4, "J o **(J) o ****(J) o ***(T) o *(T) o **(T) o *(******(f)) o "
           "**(T) o *(T) o ***(T) o ****(S) o **(S) o S"),
    (4, 4, "J o **(J) o ****(J) o ******(J) o "
           "*****(T) o ***(T) o ****(T) o *(T) o **(T) o ***(T) o ****(****(f)) o "
           "***(T) o **(T) o *(T) o ****(T) o ***(T) o *****(T) o "
           "******(S) o ****(S) o **(S) o S"),
]


# reference tileND

def maps(n, term):
    for _ in range(n):
        term = ["Map", term]
    return term


def tile_reference(sizes, prog):
    """Returns (post, core, pre)"""
    if not sizes:
        return [], prog, []
    assert isinstance(prog, list) and prog[0] in ("M", "Map"), "tileND needs a map nest"
    post, core, pre = tile_reference(sizes[1:], prog[1])
    up = [maps(level, "T") for level in range(1, len(sizes))]
    return (["J"] + [maps(2, s) for s in post] + up,
            maps(2, core),
            up[::-1] + [maps(2, s) for s in pre] + [["Split", sizes[0]]])


def chain(stages):
    result = stages[-1]
    for stage in reversed(stages[:-1]):
        result = ["O", stage, result]
    return result


def cons_list(items):
    result = "Empty"
    for item in reversed(items):
        result = ["ListElem", item, result]
    return result


def tiling_case(d, dims, k):
    prog = maps(dims, "f")
    post, core, pre = tile_reference([k] * d, prog)
    return {"case": f"tile{d}d_on_{dims}d", "d": d, "dims": dims, "k": k,
            "start": show(["TileND", cons_list([k] * d), prog]),
            "goal": show(chain(post + [core] + pre))}


def tiling_cases(k):
    cases = []
    for d, dims, gold in ELEVATE_ORACLES:
        case = tiling_case(d, dims, k)
        assert parse(case["goal"]) == from_elevate(gold, k), f"recurrence != Elevate oracle: {case['case']}"
        case["source"] = "elevate-test-oracle"
        cases.append(case)
    return cases


# matmul terms

V0, V1 = "(Var Z)", "(Var (S Z))"
MUL_PAIR = f"(Lam (App (App mul (Fst {V0})) (Snd {V0})))"
# tvmGemm.mm: a |> map(ak => transpose(b) |> map(bk => zip(ak,bk) |> map(*) |> reduce(+, 0)))
MM_BODY = f"(Reduce add 0 (Map {MUL_PAIR} (Zip {V1} {V0})))"
# after the baseline flat rule: reduce(op, init) o map(f) => reduceSeq(acc y => op acc (f y))
MM_BODY_BASELINE = f"(ReduceSeq (Lam (Lam (App (App add {V1}) (App {MUL_PAIR} {V0})))) 0 (Zip {V1} {V0}))"


def mm(body):
    return f"(Map (Lam (Map (Lam {body}) (Transpose b))) a)"


def mm_tiled(body, tx, ty):
    """Loop order aBlk, bBlk, ak, bk"""
    return (f"(Join (Map (Lam (Map (Lam (Join {V0})) (Transpose (Map (Lam "
            f"(Map (Lam (Map (Lam {body}) {V1})) {V1})) (Split {ty} (Transpose b)))))) (Split {tx} a)))")


# outputs of elevate in this encoding
ELEVATE_OP = f"(Lam (Lam (App (App add {V1}) (App (App mul (Fst {V0})) (Snd {V0})))))"
# tvmGemm.baseline: map(ak => map(bk => reduceSeq(op, 0, zip ak bk)) (transpose b)) a
MM_BODY_ELEVATE_BASELINE = f"(ReduceSeq {ELEVATE_OP} 0 (Zip {V1} {V0}))"


def map_fun(g):
    return f"(Lam (Map {g} {V0}))"


def mm_elevate_partial1(tx, ty):
    """Output of tvmGemm.blockingPartial1"""
    zip_ak = f"(Lam (Map (Lam (Map (Lam (Zip (Var (S (S Z))) {V0})) {V0})) (Split {ty} (Transpose b))))"
    data = f"(Map {map_fun(zip_ak)} (Split {tx} a))"
    reduce = f"(Lam (ReduceSeq {ELEVATE_OP} 0 {V0}))"
    computed = f"(Map {map_fun(map_fun(map_fun(reduce)))} (Map (Lam (Transpose {V0})) {data}))"
    return f"(Join (Map {map_fun(f'(Lam (Join {V0}))')} (Map (Lam (Transpose {V0})) {computed})))"


def matrix(rows, cols, seed):
    return [[(seed * 7 + 3 * i + 5 * j * j + i * j) % 11 - 5 for j in range(cols)] for i in range(rows)]


def matmul_direct(a, b):
    return [[sum(a[i][t] * b[t][j] for t in range(len(b))) for j in range(len(b[0]))] for i in range(len(a))]


# self test

# outputs of an older tiling.dull
OLD_TILING_DULL = [
    ("2D TileND [N,M]", "(Map (Lam (Map f (Var Z))) xss)",
     "(Join (Map (Lam (Transpose (Join (Map (Lam (Transpose (Map f (Var Z)))) (Split (Tile M) (Var Z)))))) "
     "(Split (Tile N) xss)))", {"N": 2, "M": 2}, [4, 4]),
    ("3D TileND [a,b,c]", "(Map (Lam (Map (Lam (Map f (Var Z))) (Var Z))) xss)",
     "(Join (Map (Lam (Transpose (Join (Map (Lam (Transpose (Transpose (Join (Map (Lam (Transpose "
     "(Map f (Var Z)))) (Split c (Var Z))))))) (Split b (Var Z)))))) (Split a xss)))",
     {"a": 2, "b": 2, "c": 2}, [4, 4, 4]),
    ("1D TileND [N] (overlapping arms)", "(Map (Lam (Map f (Var Z))) xss)",
     "(Join (Map (Lam (Transpose (Map f (Var Z)))) (Split N xss)))", {"N": 2}, [4, 4]),
]
OLD_TILE_2D = ("(Join (Map (Lam (Transpose (Join (Map (Lam (Transpose (Map (Lam (Map f (Var Z))) (Var Z)))) "
               "(Split (Tile M) (Var Z)))))) (Split (Tile N) xss)))")
OLD_EGG_GOALS = [  # benches/cases/tiling.rs, sized encoding (M n g)
    ("egg 2D goal", "(M n (M n f))",
     "(O (O (O (O (M (Mul n1 N32) J) J) (M n1 T)) (O (M n1 (M n2 (M N32 (M N32 f)))) (M n1 T))) "
     "(O (M n1 (M N32 (S N32))) (S N32)))", "EQUAL"),
    ("egg 3D goal", "(M n (M n (M n f)))",
     "(O (O (O (O (O (M (Mul n1 N32) (M (Mul n2 N32) J)) J) (M n1 (M n2 T))) (O (M n1 (M n2 (M n3 (M N32 "
     "(M N32 (M N32 f)))))) (M n1 (M n2 T)))) (O (M n1 (M n2 (M N32 (M N32 (S N32))))) (S N32))) (S N32))",
     "DIFFERENT"),
]


def selftest():
    failures = 0

    def expect(label, verdict, wanted):
        nonlocal failures
        ok = verdict.startswith(wanted)
        failures += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {label}: {verdict}")

    print("-- tileND: reference recurrence vs Elevate test oracles (syntactic) and semantics")
    for case in tiling_cases("4"):  # asserts syntactic equality with every oracle
        expect(f"{case['case']} == Elevate oracle; semantics", check_pointfree(case["start"], case["goal"]), "EQUAL")
    for d in range(1, 5):
        case = tiling_case(d, d + 1, "4")
        expect(f"{case['case']} (no oracle) semantics", check_pointfree(case["start"], case["goal"]), "EQUAL")

    print("-- old tiling.dull outputs must be rejected")
    for label, start, out, sizes, dims in OLD_TILING_DULL:
        globals_ = dict(sizes, xss=nested(dims))
        expect(label, check_lambda(start, out, globals_), "ILL-TYPED")
    start2d = "(Map (Lam (Map f (Var Z))) xss)"
    expect("old tile_2d tx=ty=2 (accidentally right)",
           check_lambda(start2d, OLD_TILE_2D, {"N": 2, "M": 2, "xss": nested([4, 4])}), "EQUAL")
    expect("old tile_2d tx=4 ty=2", check_lambda(start2d, OLD_TILE_2D, {"N": 4, "M": 2, "xss": nested([8, 8])}),
           "DIFFERENT")
    expect("old tile_2d tx=2 ty=4", check_lambda(start2d, OLD_TILE_2D, {"N": 2, "M": 4, "xss": nested([8, 8])}),
           "ILL-TYPED")
    for label, start, goal, wanted in OLD_EGG_GOALS:
        expect(label, check_pointfree(start, goal.replace("(S N32)", "(S 2)"), dim=8, tile=2), wanted)

    print("-- matmul")
    a, b = matrix(4, 3, 1), matrix(3, 8, 2)
    globals_ = {"a": a, "b": b}
    reference = matmul_direct(a, b)
    expect("evaluator(mm) == direct matmul",
           "EQUAL" if evaluate(parse(mm(MM_BODY)), [], globals_) == reference else "DIFFERENT", "EQUAL")
    expect("baseline (reduce-map fusion)", check_lambda(mm(MM_BODY), mm(MM_BODY_BASELINE), globals_), "EQUAL")
    for tx, ty in [(2, 2), (2, 4), (4, 2), (1, 8)]:
        for name, body in [("mm", MM_BODY), ("baseline", MM_BODY_BASELINE)]:
            expect(f"tiled {name} tx={tx} ty={ty}", check_lambda(mm(MM_BODY), mm_tiled(body, tx, ty), globals_),
                   "EQUAL")
    expect("Elevate baseline output", check_lambda(mm(MM_BODY), mm(MM_BODY_ELEVATE_BASELINE), globals_), "EQUAL")
    for tx, ty in [(2, 2), (2, 4), (4, 2), (1, 8)]:
        expect(f"Elevate blockingPartial1 output tx={tx} ty={ty}",
               check_lambda(mm(MM_BODY), mm_elevate_partial1(tx, ty), globals_), "EQUAL")
    swapped = mm_tiled(MM_BODY, 2, 4).replace(f"(Split 4 (Transpose b))", "(Split 4 (Transpose a))")
    expect("mutant: tiles the wrong matrix", check_lambda(mm(MM_BODY), swapped, globals_), "ILL-TYPED")
    def drop_transpose_over_map(term):  # keeps transpose b
        if isinstance(term, str):
            return term
        if term[0] == "Transpose" and isinstance(term[1], list) and term[1][0] == "Map":
            return drop_transpose_over_map(term[1])
        return [drop_transpose_over_map(t) for t in term]
    no_transpose = show(drop_transpose_over_map(parse(mm_tiled(MM_BODY, 2, 2))))
    assert no_transpose.count("Transpose") == 1
    expect("mutant: missing interchange transpose", check_lambda(mm(MM_BODY), no_transpose, globals_), "DIFFERENT")

    print(f"\n{failures} failure(s)")
    return failures == 0


# command line

def option(name, default):
    if name in sys.argv:
        return sys.argv[sys.argv.index(name) + 1]
    return default


def parse_assignments(text, value):
    return {key: value(v) for key, v in (item.split("=") for item in text.split(",") if item)}


def main():
    command = sys.argv[1] if len(sys.argv) > 1 else "selftest"
    if command == "selftest":
        sys.exit(0 if selftest() else 1)
    if command == "tiling-cases":
        for case in tiling_cases(option("--k", "32")):
            print(json.dumps(case))
        return
    if command == "check-pointfree":
        verdict = check_pointfree(sys.argv[2], sys.argv[3], int(option("--dim", "4")), int(option("--tile", "2")))
    elif command == "check-lambda":
        globals_ = parse_assignments(option("--sizes", ""), int)
        dims = parse_assignments(option("--arrays", ""), lambda v: [int(x) for x in v.split("x")])
        for seed, (name, shape) in enumerate(dims.items()):
            globals_[name] = matrix(*shape, seed) if len(shape) == 2 and name in ("a", "b") else nested(shape)
        verdict = check_lambda(sys.argv[2], sys.argv[3], globals_)
    else:
        sys.exit(__doc__)
    print(verdict)
    sys.exit(0 if verdict == "EQUAL" else 1)


if __name__ == "__main__":
    main()
