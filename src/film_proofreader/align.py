"""Line the script up with what was heard.

A word-level edit distance with two additions: a run of missing or extra words
costs a little less than the same number scattered about (so a dropped sentence
comes out as one block), and words that only differ in spacing match
("lemon wagon" and "lemonwagon", "e mail" and "email").
"""

from __future__ import annotations

from dataclasses import dataclass

MAX_JOIN = 6
GAP_OPEN = 1.0
GAP_MORE = 0.9


@dataclass
class Op:
    kind: str  # "match", "sub", "del" (script only), "ins" (heard only)
    i1: int
    i2: int
    j1: int
    j2: int


def _similarity(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    same = len(set(a) & set(b)) / len(set(a) | set(b))
    if a[0] == b[0]:
        same = (same + 1) / 2
    return same


def align(script: list, heard: list) -> list:
    """The cheapest way to turn one list of words into the other.

    Only a band around the diagonal is worked out. Leaving a band of this width
    costs about 0.9 for each step sideways, so when the cheapest way inside it is
    much cheaper than that, there is no better one outside; else the band grows.
    """
    longest = max(len(script), len(heard))
    band = 60 + abs(len(script) - len(heard))
    while True:
        cost, ops = _align(script, heard, band)
        if band >= longest or cost <= 0.4 * (band - abs(len(script) - len(heard))):
            return ops
        band *= 2


def _align(script: list, heard: list, band: int) -> tuple:
    n, m = len(script), len(heard)
    inf = float("inf")
    # state 0: after match/sub, 1: inside a run of "del", 2: inside a run of "ins"
    cost = [[[inf, inf, inf] for _ in range(m + 1)] for _ in range(n + 1)]
    back: dict = {}
    cost[0][0][0] = 0.0

    def offer(i, j, state, value, origin):
        if value < cost[i][j][state] - 1e-9:
            cost[i][j][state] = value
            back[(i, j, state)] = origin

    for i in range(n + 1):
        for j in range(max(0, i - band), min(m, i + band) + 1):
            for state in (0, 1, 2):
                here = cost[i][j][state]
                if here == inf:
                    continue
                if i < n and j < m:
                    a, b = script[i], heard[j]
                    if a == b:
                        offer(i + 1, j + 1, 0, here, (i, j, state, "match"))
                    else:
                        step = 1.0 + 0.2 * (1 - _similarity(a, b))
                        offer(i + 1, j + 1, 0, here + step, (i, j, state, "sub"))
                    # several words on one side spell one word on the other
                    joined = script[i]
                    for k in range(2, MAX_JOIN + 1):
                        if i + k > n:
                            break
                        joined += script[i + k - 1]
                        if joined == heard[j]:
                            offer(i + k, j + 1, 0, here, (i, j, state, "match"))
                    joined = heard[j]
                    for k in range(2, MAX_JOIN + 1):
                        if j + k > m:
                            break
                        joined += heard[j + k - 1]
                        if joined == script[i]:
                            offer(i + 1, j + k, 0, here, (i, j, state, "match"))
                if i < n:
                    step = GAP_MORE if state == 1 else GAP_OPEN
                    offer(i + 1, j, 1, here + step, (i, j, state, "del"))
                if j < m:
                    step = GAP_MORE if state == 2 else GAP_OPEN
                    offer(i, j + 1, 2, here + step, (i, j, state, "ins"))

    i, j = n, m
    state = min((0, 1, 2), key=lambda s: cost[n][m][s])
    ops: list = []
    while i or j:
        pi, pj, pstate, kind = back[(i, j, state)]
        ops.append(Op(kind, pi, i, pj, j))
        i, j, state = pi, pj, pstate
    ops.reverse()
    return min(cost[n][m]), ops


@dataclass
class Difference:
    i1: int
    i2: int  # script tokens i1:i2 ...
    j1: int
    j2: int  # ... were heard as heard tokens j1:j2


def differences(ops: list, script: list, heard: list) -> list:
    """Group neighbouring edits. One small shared word does not split a group."""
    small = {"a", "an", "the", "and", "to", "of", "in", "is", "it", "on", "for"}
    groups: list = []
    open_group = None
    for index, op in enumerate(ops):
        if op.kind != "match":
            if open_group is None:
                open_group = Difference(op.i1, op.i2, op.j1, op.j2)
            else:
                open_group.i2, open_group.j2 = op.i2, op.j2
            continue
        if open_group is not None:
            bridge = (
                index + 1 < len(ops)
                and ops[index + 1].kind != "match"
                and op.i2 - op.i1 == 1
                and script[op.i1] in small
            )
            if bridge:
                open_group.i2, open_group.j2 = op.i2, op.j2
                continue
            groups.append(open_group)
            open_group = None
    if open_group is not None:
        groups.append(open_group)
    return groups
