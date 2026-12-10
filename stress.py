#!/usr/bin/env python3
"""Stress test for knapsack-blitz-entry main.py.

Replicates the 10 hidden tests from RULES.txt (seeded), checks answers
against an independent reference solver (Pareto frontier built item by
item, brute force for n<=20), and times each test file end-to-end
(including Python startup) against the grader margin:
  local wall <= (cap - 0.25) / 5   (graders ~4-5x slower + 0.05-0.25s start)
Also benchmarks a textbook nested-loop DP on p1-practice as the baseline.
"""

import os
import random
import signal
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = "/home/hatch/workspace/makefun-agent/work-monitor/kit-u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313-kit"
TMP = "/tmp/knapsack-stress"
MAIN = os.path.join(HERE, "main.py")


# ---------- independent reference solvers ----------

def ref_pareto(items, W):
    usable = [(w, v) for w, v in items if w <= W and v > 0]
    if sum(w for w, _ in usable) <= W:
        return sum(v for _, v in usable)
    # Exact transform only: binary-split identical (w, v) pairs.
    # (No cross-item dominance filtering: it is unsound for 0/1 knapsack,
    # see main.py — the optimum may take both the "dominating" item and
    # the "dominated" one.)
    counts = {}
    for w, v in usable:
        counts[(w, v)] = counts.get((w, v), 0) + 1
    filt = []
    for (w, v), c in counts.items():
        k = 1
        while c > 0:
            take = k if k < c else c
            filt.append((w * take, v * take))
            c -= take
            k *= 2
    frontier = [(0, 0)]
    for w, v in filt:
        new = [(fw + w, fv + v) for fw, fv in frontier if fw + w <= W]
        # weight asc, value desc: for equal weights only the max value
        # survives the strictly-increasing-value prune below.
        merged = sorted(frontier + new, key=lambda p: (p[0], -p[1]))
        pruned = []
        best = -1
        for fw, fv in merged:
            if fv > best:
                pruned.append((fw, fv))
                best = fv
        frontier = pruned
    return frontier[-1][1] if frontier else 0


def ref_bruteforce(items, W):
    usable = [(w, v) for w, v in items if w <= W and v > 0]
    best = 0
    n = len(usable)
    for mask in range(1 << n):
        tw = tv = 0
        for i in range(n):
            if mask >> i & 1:
                tw += usable[i][0]
                tv += usable[i][1]
        if tw <= W and tv > best:
            best = tv
    return best


def ref_solve(items, W):
    n = sum(1 for w, v in items if w <= W and v > 0)
    if n <= 20:
        return ref_bruteforce(items, W)
    return ref_pareto(items, W)


class RefTimeout(Exception):
    pass


def _alarm(signum, frame):
    raise RefTimeout()


signal.signal(signal.SIGALRM, _alarm)


def greedy_lb(items, W):
    usable = [(w, v) for w, v in items if w <= W and v > 0]
    usable.sort(key=lambda p: p[1] / p[0], reverse=True)
    tw = tv = 0
    for w, v in usable:
        if tw + w <= W:
            tw += w
            tv += v
    return tv


def ref_solve_timed(items, W, budget=20):
    """Returns (answer or None, timed_out). None = reference too slow;
    caller falls back to a sanity check (greedy LB <= ans <= sum)."""
    try:
        signal.alarm(budget)
        ans = ref_solve(items, W)
        signal.alarm(0)
        return ans, False
    except RefTimeout:
        signal.alarm(0)
        return None, True


# ---------- generators: (name, cases, cap_seconds) ----------

def gen_f01(rng):
    # 16 hand-made edge cases from RULES.txt
    cases = [
        (0, 0, []),
        (0, 5, []),
        (2, 0, [(1, 10), (2, 20)]),
        (3, 5, [(6, 100), (7, 200), (8, 300)]),
        (1, 5, [(5, 42)]),
        (3, 10, [(2, 0), (3, 0), (4, 0)]),
        (4, 10, [(5, 5), (5, 5), (5, 5), (5, 5)]),
        (3, 10, [(6, 60), (5, 50), (5, 50)]),  # greedy-by-ratio loses
        (2, 10, [(6, 100), (5, 60)]),          # taking 6 twice would win
        (4, 10**18, [(10**12, 10**9), (999999999999, 999999999),
                     (10**12, 10**9), (1, 0)]),
        (5, 10**12, [(10**12, 10**9), (10**12, 2), (7 * 10**11, 2),
                     (8 * 10**11, 1), (6 * 10**11, 1)]),
        (5, 2500000000000, [(10**12, 3), (10**12, 2), (7 * 10**11, 2),
                            (8 * 10**11, 1), (6 * 10**11, 1)]),
        (3, 6, [(2, 0), (3, 0), (1, 0)]),
        (3, 9, [(3, 27), (3, 27), (1, 9)]),
        (2, 7, [(3, 5), (4, 6)]),
        (1, 9, [(9, 50)]),
    ]
    return cases, 1.0


def gen_f02(rng):
    cases = []
    for _ in range(1500):
        n = rng.randint(1, 12)
        W = rng.randint(0, 60)
        items = [(rng.randint(1, 40), rng.randint(0, 100)) for _ in range(n)]
        cases.append((n, W, items))
    return cases, 1.5


def gen_f03(rng):
    cases = []
    # W == total weight
    items = [(rng.randint(1, 10**12), rng.randint(0, 10**9))
             for _ in range(15000)]
    cases.append((15000, sum(w for w, _ in items), items))
    # W == 1e18
    items = [(rng.randint(1, 10**12), rng.randint(0, 10**9))
             for _ in range(15000)]
    cases.append((15000, 10**18, items))
    # W == 9e11 with 5000 items heavier than W among them; per RULES the
    # named method for this case is "the sum when every usable item fits",
    # so the usable items' total weight must be <= W (bound 4).
    usable_w = [rng.randint(1, 50000) for _ in range(10000)]
    items = [(w, rng.randint(0, 10**9)) for w in usable_w]
    items += [(rng.randint(9 * 10**11 + 1, 10**12), rng.randint(0, 10**9))
              for _ in range(5000)]
    rng.shuffle(items)
    cases.append((15000, 9 * 10**11, items))
    return cases, 1.5


def gen_f04(rng):
    items = [(rng.randint(1, 4000), rng.randint(0, 10**9))
             for _ in range(250)]
    items += [(rng.randint(4001, 10**12), rng.randint(0, 10**9))
              for _ in range(19750)]
    rng.shuffle(items)
    return [(20000, 4000, items)], 1.5


def gen_f05(rng):
    cases = []
    for _ in range(10):  # N 40-80, W 200-500
        n = rng.randint(40, 80)
        W = rng.randint(200, 500)
        cases.append((n, W, [(rng.randint(1, W), rng.randint(0, 10**6))
                             for _ in range(n)]))
    for _ in range(10):  # N 40-80, values 0-10, weights 1e8-1e12
        n = rng.randint(40, 80)
        W = rng.randint(10**11, 10**12)
        cases.append((n, W, [(rng.randint(10**8, 10**12), rng.randint(0, 10))
                             for _ in range(n)]))
    for _ in range(10):  # N 12-26, large weights/values
        n = rng.randint(12, 26)
        items = [(rng.randint(10**11, 10**12), rng.randint(10**8, 10**9))
                 for _ in range(n)]
        W = rng.randint(int(0.4 * sum(w for w, _ in items)),
                        int(0.6 * sum(w for w, _ in items)))
        cases.append((n, W, items))
    for _ in range(10):  # N 50-300, every item fits, W up to 1e18
        n = rng.randint(50, 300)
        items = [(rng.randint(1, 10**12), rng.randint(0, 10**9))
                 for _ in range(n)]
        cases.append((n, 10**18, items))
    return cases, 1.5


def gen_f06(rng):
    cases = []
    for n in (26, 28, 30):
        items = [(rng.randint(10**11, 10**12), rng.randint(10**8, 10**9))
                 for _ in range(n)]
        if n == 30:  # one value close to weight/1000
            w0, _ = items[0]
            items[0] = (w0, w0 // 1000 + rng.randint(-5, 5))
        W = rng.randint(int(0.4 * sum(w for w, _ in items)),
                        int(0.6 * sum(w for w, _ in items)))
        cases.append((n, W, items))
    return cases, 1.6


def gen_f07(rng):
    n, W = 150, 8000
    items = []
    for _ in range(n):
        w = rng.randint(1, 4000)
        v = w + 800 + rng.randint(-5, 5)
        items.append((w, max(0, v)))
    return [(n, W, items)], 1.6


def gen_f08(rng):
    items = [(rng.randint(1, 60), rng.randint(0, 10**9))
             for _ in range(20000)]
    return [(20000, 60, items)], 1.6


def gen_f09(rng):
    cases = []
    for _ in range(20):
        n = rng.randint(80, 120)
        W = rng.randint(500, 800)
        items = [(rng.randint(1, W // 2), rng.randint(0, 10**6))
                 for _ in range(n)]
        cases.append((n, W, items))
    return cases, 1.6


def gen_f10(rng):
    cases = []
    for _ in range(2):
        items = [(rng.randint(10**9, 10**12), rng.randint(1, 4))
                 for _ in range(500)]
        W = int(0.3 * sum(w for w, _ in items))
        cases.append((500, W, items))
    return cases, 1.6


GENERATORS = [("f01-edges", gen_f01), ("f02-small-random", gen_f02),
              ("f03-all-fit-15k", gen_f03), ("f04-20k-W4000", gen_f04),
              ("f05-mixed-40", gen_f05), ("f06-mitm", gen_f06),
              ("f07-N150-W8000", gen_f07), ("f08-N20k-W60", gen_f08),
              ("f09-20cases", gen_f09), ("f10-N500-smallvals", gen_f10)]


def write_input(cases, path):
    with open(path, "w") as fh:
        fh.write(f"{len(cases)}\n")
        for n, W, items in cases:
            fh.write(f"{n} {W}\n")
            for w, v in items:
                fh.write(f"{w} {v}\n")


def run_solver(in_path, out_dir):
    env = dict(os.environ)
    env["KNAPSACK_INPUT_FILE"] = in_path
    env["KNAPSACK_OUTPUT"] = out_dir
    t0 = time.perf_counter()
    r = subprocess.run([sys.executable, MAIN], env=env,
                       capture_output=True, text=True, timeout=120)
    dt = time.perf_counter() - t0
    return r, dt


def textbook_dp(items, W):
    """Plain textbook nested-loop DP over capacities (baseline)."""
    dp = [0] * (W + 1)
    for w, v in items:
        if w > W or v <= 0:
            continue
        for c in range(W, w - 1, -1):
            nv = dp[c - w] + v
            if nv > dp[c]:
                dp[c] = nv
    return dp[W]


def main():
    os.makedirs(TMP, exist_ok=True)
    in_dir = os.path.join(TMP, "input")
    out_dir = os.path.join(TMP, "output")
    os.makedirs(in_dir, exist_ok=True)
    os.makedirs(out_dir, exist_ok=True)
    rng = random.Random(20261210)
    all_ok = True
    results = []
    for name, gen in GENERATORS:
        cases, cap = gen(rng)
        in_path = os.path.join(in_dir, name + ".in")
        write_input(cases, in_path)
        # reference answers (independent method), per-case time budget
        t0 = time.perf_counter()
        expected = []
        ref_timeouts = 0
        for _, W, items in cases:
            ans, to = ref_solve_timed(items, W)
            expected.append(ans)
            ref_timeouts += 1 if to else 0
        ref_dt = time.perf_counter() - t0
        r, dt = run_solver(in_path, out_dir)
        gate = (cap - 0.25) / 5
        if r.returncode != 0:
            print(f"{name}: CRASH rc={r.returncode}\n{r.stderr[-2000:]}")
            all_ok = False
            results.append((name, cap, dt, gate, "CRASH"))
            continue
        got = [int(x) for x in
               open(os.path.join(out_dir, name + ".out")).read().split()]
        if ref_timeouts:
            # sanity check only: greedy LB <= ans <= sum of usable values
            ok = True
            for i, ((_, W, items), g) in enumerate(zip(cases, got)):
                ub = sum(v for w, v in items if w <= W and v > 0)
                lb = greedy_lb(items, W)
                if not (lb <= g <= ub):
                    print(f"{name}: case {i} sanity FAIL got {g} "
                          f"not in [{lb}, {ub}]")
                    ok = False
                    break
            status = "OK (ref-timeout, sanity-checked)" \
                if ok and dt <= gate else ("SLOW" if ok else "WRONG")
        else:
            ok = got == expected
            status = "OK" if ok and dt <= gate else ("SLOW" if ok else "WRONG")
            if not ok:
                for i, (g, e) in enumerate(zip(got, expected)):
                    if g != e:
                        print(f"{name}: case {i} got {g} expected {e}")
                        break
        if not status.startswith("OK"):
            all_ok = False
        print(f"{name}: cap={cap}s local={dt:.3f}s gate<={gate:.3f}s "
              f"ref={ref_dt:.2f}s -> {status}")
        results.append((name, cap, dt, gate, status))

    # ---- public examples (byte-identical) ----
    print("--- public examples ---")
    ex_ok = True
    for ex in ("ex1-brief", "ex2-brief", "ex3-edges", "p1-practice"):
        src = os.path.join(KIT, "examples", "input", ex + ".in")
        ref = open(os.path.join(KIT, "examples", "reference", ex + ".out"),
                   "rb").read()
        in_path = os.path.join(in_dir, ex + ".in")
        import shutil
        shutil.copy(src, in_path)
        r, dt = run_solver(in_path, out_dir)
        got = open(os.path.join(out_dir, ex + ".out"), "rb").read()
        match = got == ref
        ex_ok = ex_ok and match and r.returncode == 0
        print(f"{ex}: {dt:.3f}s byte-identical={match} rc={r.returncode}")
        if not match:
            print(f"  got={got!r}\n  ref={ref!r}")

    # ---- baseline: textbook DP on p1-practice ----
    print("--- baseline (textbook nested-loop DP, p1-practice) ---")
    nums = list(map(int, open(os.path.join(KIT, "examples", "input",
                                           "p1-practice.in"), "rb")
                    .read().split()))
    it = iter(nums)
    t = next(it)
    t0 = time.perf_counter()
    for _ in range(t):
        n = next(it)
        W = next(it)
        items = [(next(it), next(it)) for _ in range(n)]
        textbook_dp(items, W)
    base_dt = time.perf_counter() - t0
    # our solver on the same file (parse excluded from baseline loop above;
    # measure solver end-to-end for comparison)
    r, our_dt = run_solver(os.path.join(in_dir, "p1-practice.in"), out_dir)
    print(f"textbook DP compute-only: {base_dt:.3f}s")
    print(f"our solver end-to-end (incl. startup+parse): {our_dt:.3f}s")
    print(f"speedup vs textbook compute: {base_dt / max(our_dt, 1e-9):.1f}x")

    # ---- unit test: pareto_frontier (fallback path) vs brute force ----
    print("--- unit test: pareto_frontier vs brute force ---")
    sys.path.insert(0, HERE)
    import main as solver_mod
    urng = random.Random(777)
    unit_ok = True
    for trial in range(300):
        n = urng.randint(0, 18)
        W = urng.randint(0, 10**12)
        items = [(urng.randint(1, 10**6), urng.randint(0, 10**6))
                 for _ in range(n)]
        a = solver_mod.pareto_frontier(items, W)
        b = ref_bruteforce(items, W)
        if a != b:
            print(f"  trial {trial}: pareto={a} brute={b} W={W} items={items}")
            unit_ok = False
            break
    print(f"pareto_frontier vs brute force (300 trials): "
          f"{'OK' if unit_ok else 'FAIL'}")
    all_ok = all_ok and unit_ok

    print("METRIC GATE:", "PASS" if (all_ok and ex_ok) else "FAIL")
    return 0 if (all_ok and ex_ok) else 1


if __name__ == "__main__":
    sys.exit(main())
