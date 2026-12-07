"""Translates egg-rise de Bruijn terms and patterns into the Dull encoding

  (app a b)  -> (App a b)
  (lam b)    -> (Lam b)
  %n         -> (Var S^n(Z))
  primitives -> capitalised leaf (map -> Map)
  ?x         -> x (patterns only)

Usage:
  python3 scripts/egg_rise_to_dull.py '(lam (app map "%0"))'
  python3 scripts/egg_rise_to_dull.py --pattern '(app transpose (app transpose ?x))'
"""

import re
import sys

PRIMITIVES = {
    "map", "transpose", "slide", "split", "join", "zip", "reduce",
    "add", "mul", "fst", "snd", "weights2d", "weightsH", "weightsV",
}


def tokenize(s: str):
    return re.findall(r'\(|\)|"[^"]*"|[^\s()"]+', s)


def parse(tokens):
    tok = tokens.pop(0)
    if tok == "(":
        lst = []
        while tokens[0] != ")":
            lst.append(parse(tokens))
        tokens.pop(0)
        return lst
    return tok.strip('"')


def peano(n: int) -> str:
    out = "Z"
    for _ in range(n):
        out = f"(S {out})"
    return out


def capitalise(sym: str) -> str:
    return sym[0].upper() + sym[1:]


def conv(t, pattern: bool) -> str:
    if isinstance(t, list):
        head, *args = t
        if head == "app":
            return f"(App {conv(args[0], pattern)} {conv(args[1], pattern)})"
        if head == "lam":
            assert len(args) == 1, f"named lambda in De Bruijn input: {t}"
            return f"(Lam {conv(args[0], pattern)})"
        raise ValueError(f"unexpected node {head}")
    if t.startswith("%"):
        return f"(Var {peano(int(t[1:]))})"
    if t.startswith("?"):
        if not pattern:
            raise ValueError(f"pattern variable {t} in a term")
        return t[1:]
    if t in PRIMITIVES:
        return capitalise(t)
    if t in ("Z", "S", "Var", "App", "Lam"):
        raise ValueError(f"free symbol {t} clashes with the Dull encoding")
    return t


def to_dull_syntax(sexpr: str) -> str:
    """S-expression to Dull syntax, e.g. App(a, Var(Z))"""
    def go(t):
        if isinstance(t, list):
            head, *args = t
            return f"{head}({', '.join(go(a) for a in args)})"
        return t
    return go(parse(tokenize(sexpr)))


def translate(term: str) -> str:
    return conv(parse(tokenize(term)), pattern=False)


def translate_pattern(pat: str) -> str:
    """Pattern in Dull s-expression form"""
    return conv(parse(tokenize(pat)), pattern=True)


def _self_test():
    assert translate('(app (lam "%0") a)') == "(App (Lam (Var Z)) a)"
    assert translate('(lam (app map "%2"))') == "(Lam (App Map (Var (S (S Z)))))"
    assert translate("(app (app slide 3) 1)") == "(App (App Slide 3) 1)"
    assert translate_pattern("(app transpose (app transpose ?x))") == "(App Transpose (App Transpose x))"


if __name__ == "__main__":
    _self_test()
    if len(sys.argv) == 3 and sys.argv[1] == "--pattern":
        print(translate_pattern(sys.argv[2]))
    elif len(sys.argv) == 3 and sys.argv[1] == "--dull-pattern":
        print(to_dull_syntax(translate_pattern(sys.argv[2])))
    elif len(sys.argv) == 2:
        print(translate(sys.argv[1]))
    else:
        print(__doc__)
