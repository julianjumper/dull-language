# propositional formulas: parser, equivalence check, cnf test and input families
# truth tables are bit vectors, one python int per variable

import random

VARS = "abcdefghijklmnopqrstuvwxyz"


def tokenize(text):
    return text.replace("(", " ( ").replace(")", " ) ").split()


def parse(text):
    tokens = tokenize(text)
    position = 0

    def term():
        nonlocal position
        token = tokens[position]
        position += 1
        if token != "(":
            return token
        op = tokens[position]
        position += 1
        children = []
        while tokens[position] != ")":
            children.append(term())
        position += 1
        return (op, *children)

    result = term()
    assert position == len(tokens), f"trailing tokens in {text}"
    return result


def show(term):
    if isinstance(term, str):
        return term
    return "(" + " ".join(show(t) for t in term) + ")"


def variables(term, found=None):
    found = set() if found is None else found
    if isinstance(term, str):
        if term not in ("True", "False"):
            found.add(term)
    else:
        for child in term[1:]:
            variables(child, found)
    return found


def size(term):
    return 1 if isinstance(term, str) else 1 + sum(size(t) for t in term[1:])


def truth_table(term, names):
    n = len(names)
    full = (1 << (1 << n)) - 1
    vectors = {}
    for i, name in enumerate(names):
        # bit j is the value of variable i in assignment j
        block = (1 << (1 << i)) - 1
        pattern = 0
        period = 1 << (i + 1)
        for start in range(1 << i, 1 << n, period):
            pattern |= block << start
        vectors[name] = pattern

    def evaluate(t):
        if isinstance(t, str):
            if t == "True":
                return full
            if t == "False":
                return 0
            return vectors[t]
        op, *children = t
        values = [evaluate(c) for c in children]
        if op == "Not":
            return full & ~values[0]
        if op == "And":
            return values[0] & values[1]
        if op == "Or":
            return values[0] | values[1]
        raise ValueError(f"unknown operator {op}")

    return evaluate(term)


def equivalent(a, b):
    names = sorted(variables(a) | variables(b))
    return truth_table(a, names) == truth_table(b, names)


def is_literal(t):
    return isinstance(t, str) or (t[0] == "Not" and isinstance(t[1], str))


def is_clause(t):
    return is_literal(t) or (t[0] == "Or" and all(is_clause(c) for c in t[1:]))


def is_cnf(t):
    return is_clause(t) or (t[0] == "And" and all(is_cnf(c) for c in t[1:]))


def check(start, extracted):
    """Returns ok, not_cnf or not_equiv"""
    a, b = parse(start), parse(extracted)
    if not equivalent(a, b):
        return "not_equiv"
    return "ok" if is_cnf(b) else "not_cnf"


def clause_set(t):
    """Clauses of a cnf as sets of literals"""
    if not isinstance(t, str) and t[0] == "And":
        return set().union(*(clause_set(c) for c in t[1:]))
    literals = []
    stack = [t]
    while stack:
        u = stack.pop()
        if not isinstance(u, str) and u[0] == "Or":
            stack.extend(u[1:])
        else:
            literals.append(u)
    return {frozenset(literals)}


def check_dist(n, extracted):
    """Like check(dist(n), extracted), compares against the known cnf of dist(n)
    From n = 11 on other cnfs are reported as unchecked
    """
    from itertools import product

    b = parse(extracted)
    expected = {frozenset(c) for c in product(*[(f"a{i}", f"b{i}") for i in range(1, n + 1)])}
    if is_cnf(b) and clause_set(b) == expected:
        return "ok"
    # truth table only up to 20 variables
    if n <= 10:
        return check(dist(n), extracted)
    return "not_cnf" if not is_cnf(b) else "unchecked"


def neg_depth(d):
    """d nested negations with alternating and/or"""
    term = "a0"
    for i in range(1, d + 1):
        op = "And" if i % 2 else "Or"
        term = f"(Not ({op} {term} a{i}))"
    return term


def dist(n):
    """(a1 and b1) or ... or (an and bn), cnf has 2^n clauses"""
    term = f"(And a{n} b{n})"
    for i in range(n - 1, 0, -1):
        term = f"(Or (And a{i} b{i}) {term})"
    return term


def random_formula(nodes, seed, num_vars=4):
    rng = random.Random(seed)

    def gen(budget):
        if budget <= 1:
            return VARS[rng.randrange(num_vars)]
        if rng.random() < 0.25:
            return f"(Not {gen(budget - 1)})"
        left = rng.randint(1, budget - 2) if budget > 2 else 1
        op = rng.choice(["And", "Or"])
        return f"({op} {gen(left)} {gen(budget - 1 - left)})"

    return gen(nodes)


# hand-written cases from benches/cases/cnf.rs, cnf_simple fixed
HAND = [
    ("cnf_simple", "(Not (And p (Or q r)))"),
    ("cnf_simple_double_negation", "(Not (Not (Not (Not a))))"),
    ("cnf_simple_demorgan", "(Not (And a b))"),
    ("cnf_simple_tautology", "(And (Or a (Not a)) (Or (Not b) b))"),
    ("cnf_simple_distribute", "(Or a (And b c))"),
    ("cnf_medium_normalization", "(Not (And a (Or (Not a) b)))"),
    ("cnf_medium_nested_demorgan", "(Not (And (Or a b) (Not (And c d))))"),
    ("cnf_medium_distribute_nested", "(Or (And a b) (And c d))"),
    ("cnf_hard_deep_tree", "(Not (Or (And (Not a) (Or b c)) (Not (And d (Not e)))))"),
    ("cnf_hard_3way_distribution", "(Or (And a b) (Or (And c d) (And e f)))"),
    ("cnf_hard_complex_4var", "(Not (And (Or (Not (And a b)) c) (Not (And (Or d a) (Not b)))))"),
]


if __name__ == "__main__":
    assert equivalent(parse("(Not (And a b))"), parse("(Or (Not a) (Not b))"))
    assert not equivalent(parse("(And a b)"), parse("(Or a b)"))
    assert is_cnf(parse("(And (Or a (Not b)) c)")) and not is_cnf(parse("(Or a (And b c))"))
    assert check(dist(2), "(And (And (Or a1 a2) (Or a1 b2)) (And (Or b1 a2) (Or b1 b2)))") == "ok"
    for n in range(1, 5):
        parse(dist(n)), parse(neg_depth(n)), parse(random_formula(20, n))
    print("selftest ok")
