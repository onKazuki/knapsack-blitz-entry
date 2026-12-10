#!/usr/bin/env python3
"""Exact 0/1 knapsack solver — 0/1 Knapsack Blitz: Fastest Solver Wins.

Reads one batch of cases from /input/<id>.in, writes one answer per case
to /output/<id>.out. Python 3.13, standard library only, deterministic,
no network.

Per-case dispatch on the four bounds (n = usable items, weight <= W):
  1. all usable items fit            -> answer is their total value
  2. n <= 30                         -> meet-in-the-middle (Pareto-pruned)
  3. n * W <= 2,000,000              -> DP over capacities, packed SWAR
     (several cells per big int; ~3-12x faster than list DP)
  4. n * total-value <= 2,000,000    -> DP over values, packed SWAR
  5. fallback                        -> dominance-pruned Pareto frontier

Identical (weight, value) pairs are binary-split into pseudo-items first
(an exact transform). No cross-item dominance filtering is applied: for
0/1 knapsack it is unsound — a lighter, more valuable item does not make
another item useless, because the optimum may take both.
"""
import os
from bisect import bisect_right

CAP_DP = 2_000_000


def split_identical(items):
    """Group identical (weight, value) pairs and binary-split each group.

    This is exact: identical items are interchangeable, so c copies of
    (w, v) are equivalent to pseudo-items (w, v), (2w, 2v), (4w, 4v), ...
    NOTE: no cross-item "dominance" filtering is done here on purpose.
    Dropping an item because a lighter, more valuable item exists is
    WRONG for 0/1 knapsack: the optimum may take both (e.g. (4,40) and
    (6,30) with W=10 -> 70, not 40). Only identical pairs collapse.
    Returns a list of (weight, value) pseudo-items.
    """
    counts = {}
    for w, v in items:
        counts[(w, v)] = counts.get((w, v), 0) + 1
    out = []
    for (w, v), c in counts.items():
        k = 1
        while c > 0:
            take = k if k < c else c
            out.append((w * take, v * take))
            c -= take
            k *= 2
    return out


def dp_capacity(items, W):
    """DP over capacities. dp[c] = best value with weight exactly <= c."""
    dp = [0] * (W + 1)
    for w, v in items:
        # RHS is fully evaluated before assignment, so dp[:W+1-w] is old.
        shifted = [x + v for x in dp[:W + 1 - w]]
        dp[w:] = list(map(max, dp[w:], shifted))
    return dp[W]


def _swar_consts(lanes, bits):
    """Constants for lane-parallel SWAR arithmetic.

    Each lane is B = bits + 1 wide (bits for the value, one guard bit).
    Returns (B, ones, guard_mask, lane_mask) where `ones` has 1 in every
    lane and `guard_mask` has the guard bit of every lane set.
    """
    B = bits + 1
    ones = ((1 << (B * lanes)) - 1) // ((1 << B) - 1)
    guard = ones << bits
    return B, ones, guard, (1 << (B * lanes)) - 1


def _swar_max(a, b, B, guard):
    """Per-lane max of packed ints a, b (guard bits clear in both).

    t has the guard bit set exactly where a >= b (the subtraction can
    never borrow across a lane: each lane of a|guard is >= 2**bits while
    each lane of b is < 2**bits). Broadcasting that bit to the whole
    lane and selecting gives the elementwise max.
    """
    t = ((a | guard) - b) & guard
    m = (t >> (B - 1)) * ((1 << B) - 1)
    return (a & m) | (b & ~m)


def _swar_min(a, b, B, guard):
    """Per-lane min of packed ints a, b (guard bits clear in both)."""
    t = ((a | guard) - b) & guard
    m = (t >> (B - 1)) * ((1 << B) - 1)
    return (a & ~m) | (b & m)


def dp_capacity_swar(items, W, total_value):
    """DP over capacities, lane-parallel via packed big ints.

    Lane c holds dp[c]; one big-int max per item instead of W Python
    steps. Lane values never exceed total_value < 2**bits, so the
    per-lane adds can never carry into the next lane.
    """
    lanes = W + 1
    bits = total_value.bit_length()
    B, ones, guard, mask = _swar_consts(lanes, bits)
    dp = 0
    v_ones = ones  # v * ones adds v to every lane
    for w, v in items:
        shift = w * B
        cand = ((dp << shift) & mask) + v * v_ones
        # lanes c < w cannot take the item: force them to 0 so max()
        # keeps the old dp there instead of inventing value v.
        cand &= ~((1 << shift) - 1) & mask
        dp = _swar_max(dp, cand, B, guard)
    return (dp >> (W * B)) & ((1 << bits) - 1)


def dp_value(items, W, total_value):
    """DP over values. dp[val] = min weight achieving exactly val."""
    INF = W + 1  # any weight above W is useless; W+1 is the sentinel
    dp = [INF] * (total_value + 1)
    dp[0] = 0
    for w, v in items:
        shifted = [x + w for x in dp[:total_value + 1 - v]]
        dp[v:] = list(map(min, dp[v:], shifted))
    for val in range(total_value, -1, -1):
        if dp[val] <= W:
            return val
    return 0


def dp_value_swar(items, W, total_value):
    """DP over values, lane-parallel via packed big ints.

    Lane val holds min weight for exactly val. Lane values never exceed
    W + 1 + max weight < 2**bits, so per-lane adds cannot carry across.
    """
    lanes = total_value + 1
    max_w = max(w for w, _ in items)
    bits = (W + max_w + 1).bit_length()
    B, ones, guard, mask = _swar_consts(lanes, bits)
    INF = W + 1
    dp = (INF * ones) & ~((1 << B) - 1)  # every lane INF except lane 0 = 0
    for w, v in items:
        shift = v * B
        cand = ((dp << shift) & mask) + w * ones
        # lanes val < v cannot take the item: force them to INF so min()
        # keeps the old dp there.
        low = (1 << shift) - 1
        cand = (cand & ~low) | ((INF * ones) & low)
        cand &= mask
        dp = _swar_min(dp, cand, B, guard)
    # highest val whose lane weight <= W
    for val in range(total_value, -1, -1):
        if ((dp >> (val * B)) & ((1 << bits) - 1)) <= W:
            return val
    return 0


def mitm(items, W):
    """Meet-in-the-middle with Pareto-pruned subset lists."""
    n = len(items)
    half = n // 2
    left = items[:half]
    right = items[half:]

    def subsets(part):
        sums = [(0, 0)]
        for w, v in part:
            sums += [(sw + w, sv + v) for sw, sv in sums
                     if sw + w <= W]
        # prune dominated: sort by weight asc, value desc (so that for
        # equal weights only the highest value survives), keep running
        # max value
        sums.sort(key=lambda p: (p[0], -p[1]))
        pruned = []
        best_v = -1
        for sw, sv in sums:
            if sv > best_v:
                pruned.append((sw, sv))
                best_v = sv
        return pruned

    L = subsets(left)
    R = subsets(right)
    r_weights = [w for w, _ in R]
    r_values = [v for _, v in R]
    best = 0
    for w1, v1 in L:
        rem = W - w1
        i = bisect_right(r_weights, rem) - 1
        if i >= 0:
            tot = v1 + r_values[i]
            if tot > best:
                best = tot
    return best


def pareto_frontier(items, W):
    """Fallback: dominance-pruned (weight, value) frontier, item by item."""
    frontier = [(0, 0)]
    for w, v in items:
        new = [(fw + w, fv + v) for fw, fv in frontier if fw + w <= W]
        # weight asc, value desc: for equal weights only the max value
        # survives the strictly-increasing-value prune below.
        merged = sorted(frontier + new, key=lambda p: (p[0], -p[1]))
        pruned = []
        best_v = -1
        for fw, fv in merged:
            if fv > best_v:
                pruned.append((fw, fv))
                best_v = fv
        frontier = pruned
    return frontier[-1][1] if frontier else 0


def solve_case(items, W):
    """items: raw (weight, value) list. Returns the exact max value."""
    total_w = 0
    total_v = 0
    usable = []
    for w, v in items:
        if w <= W and v > 0:
            usable.append((w, v))
            total_w += w
            total_v += v
    if not usable or W == 0:
        return 0
    if total_w <= W:
        return total_v

    items = split_identical(usable)
    n = len(items)
    if n == 0:
        return 0
    if n == 1:
        return items[0][1]

    # Cheapest applicable exact method.
    # MITM cost ~ 2**(n/2); DP costs n*W or n*total_v.
    if n <= 30:
        mitm_cost = 1 << (n // 2 + 1)
        if mitm_cost < n * W and mitm_cost < n * total_v:
            return mitm(items, W)
    if n * W <= CAP_DP:
        return dp_capacity_swar(items, W, total_v)
    if n * total_v <= CAP_DP:
        return dp_value_swar(items, W, total_v)
    if n <= 30:
        return mitm(items, W)
    return pareto_frontier(items, W)


def main():
    in_dir = os.environ.get("KNAPSACK_INPUT", "/input")
    out_dir = os.environ.get("KNAPSACK_OUTPUT", "/output")
    in_file = os.environ.get("KNAPSACK_INPUT_FILE")
    if in_file:
        in_dir = os.path.dirname(in_file)
        in_name = os.path.basename(in_file)
    else:
        names = [f for f in os.listdir(in_dir) if f.endswith(".in")]
        names.sort()
        in_name = names[0]
    case_id = in_name[:-3]
    with open(os.path.join(in_dir, in_name), "rb") as fh:
        data = fh.read()
    nums = list(map(int, data.split()))
    it = iter(nums)
    t = next(it)
    out_lines = []
    for _ in range(t):
        n_items = next(it)
        W = next(it)
        items = [(next(it), next(it)) for _ in range(n_items)]
        out_lines.append(str(solve_case(items, W)))
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, case_id + ".out"), "wb") as fh:
        fh.write(("\n".join(out_lines) + "\n").encode())


if __name__ == "__main__":
    main()
