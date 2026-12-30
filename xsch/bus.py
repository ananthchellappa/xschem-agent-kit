"""Bus notation, expanded the way xschem-claude expands it (`xschem expandlabel`).

  T[7:0]        T[7] T[6] ... T[0]          the colon form keeps the brackets
  A[6:0:2]      A[6] A[4] A[2] A[0]         a third number is the step
  nb[57..55]    nb57 nb56 nb55              the two-dot form drops them
  5*LO          LO LO LO LO LO              a count repeats what follows
  2*(A,B)       A B A B                     a group in parentheses
  A,B[1:0]      A B[1] B[0]                 a comma joins

An instance name, a pin name and a net label are all read this way: `R[3:0]` is four
elements, `D[7:0]` an eight-bit pin, `5*VSS` a five-bit bundle of one net. Anything that does not
parse is one bit of that name. `compress` is the way back, for reports.
"""
from __future__ import annotations

import re

_COUNT = re.compile(r"(\d+)\*")
_RANGE = re.compile(r"(.*?)\[(-?\d+)(:|\.\.)(-?\d+)(?::(\d+))?\](.*)\Z", re.S)
_INDEX = re.compile(r"(.*)\[(-?\d+)\]([^\[\]]*)\Z", re.S)


class _Bad(Exception):
    pass


def expand(label: str) -> list[str]:
    """The bits of a label, an instance name or a pin name, first bit first."""
    try:
        out, i = _list(label, 0)
    except _Bad:
        return [label]
    return out if i == len(label) and out else [label]


def width(label: str) -> int:
    return len(expand(label))


def _list(s: str, i: int) -> tuple[list[str], int]:
    out: list[str] = []
    while True:
        item, i = _item(s, i)
        out += item
        if i < len(s) and s[i] == ",":
            i += 1
            continue
        return out, i


def _item(s: str, i: int) -> tuple[list[str], int]:
    n = 1
    m = _COUNT.match(s, i)
    if m:
        n, i = int(m.group(1)), m.end()
    if i < len(s) and s[i] == "(":
        inner, i = _list(s, i + 1)
        if i >= len(s) or s[i] != ")":
            raise _Bad
        return inner * n, i + 1
    j = i
    while j < len(s) and s[j] not in ",()":
        j += 1
    if j == i:
        raise _Bad
    return _name(s[i:j]) * n, j


def _name(name: str) -> list[str]:
    m = _RANGE.match(name)
    if not m:
        return [name]
    pre, a, sep, b, step, suf = m.group(1), int(m.group(2)), m.group(3), int(m.group(4)), int(m.group(5) or 1), m.group(6)
    if step < 1:
        raise _Bad
    idx = range(a, b - 1, -step) if a >= b else range(a, b + 1, step)
    return [f"{pre}[{k}]{suf}" if sep == ":" else f"{pre}{k}{suf}" for k in idx]


def base(label: str) -> str:
    """The name a bus tap appends its slice to: the label up to its first bracket."""
    return label.split("[", 1)[0]


def compress(names: list[str]) -> str:
    """A list of bits as short bus notation: T[7] T[6] T[5] -> T[7:5]; LO LO LO -> 3*LO."""
    out: list[str] = []
    run: list | None = None      # [pre, suf, first, last, step] of an indexed run, or [name, count]

    def flush() -> None:
        if run is None:
            return
        if len(run) == 2:
            out.append(run[0] if run[1] == 1 else f"{run[1]}*{run[0]}")
        else:
            pre, suf, first, last, _ = run
            out.append(f"{pre}[{first}]{suf}" if first == last else f"{pre}[{first}:{last}]{suf}")

    for n in names:
        m = _INDEX.match(n)
        if m:
            pre, k, suf = m.group(1), int(m.group(2)), m.group(3)
            if run is not None and len(run) == 5 and run[0] == pre and run[1] == suf and \
                    (k - run[3] == run[4] if run[4] else abs(k - run[3]) == 1):
                run[4] = k - run[3]
                run[3] = k
                continue
            flush()
            run = [pre, suf, k, k, 0]
        else:
            if run is not None and len(run) == 2 and run[0] == n:
                run[1] += 1
                continue
            flush()
            run = [n, 1]
    flush()
    return ",".join(out)
