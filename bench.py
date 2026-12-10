#!/usr/bin/env python3
"""Benchmark SWAR vs list DP on the stress classes (compute only)."""
import random
import sys
import time

sys.path.insert(0, "/home/hatch/workspace/makefun-agent/knapsack-blitz-entry")
import main as m


def bench(fn, *args, reps=3):
    best = 1e9
    for _ in range(reps):
        t0 = time.perf_counter()
        r = fn(*args)
        best = min(best, time.perf_counter() - t0)
    return best, r


rng = random.Random(42)

# f07-like: N=150, W=8000, values ~ weight+800
items = []
for _ in range(150):
    w = rng.randint(1, 4000)
    items.append((w, max(0, w + 800 + rng.randint(-5, 5))))
items = m.split_identical([(w, v) for w, v in items if v > 0])
tv = sum(v for _, v in items)
t1, r1 = bench(m.dp_capacity, items, 8000)
t2, r2 = bench(m.dp_capacity_swar, items, 8000, tv)
print(f"f07 capDP  list={t1:.3f}s swar={t2:.3f}s ans={r1}=={r2} "
      f"speedup={t1 / t2:.1f}x")

# f09-like: 20 cases N~100 W~650 (total)
tot1 = tot2 = 0.0
for _ in range(20):
    n = rng.randint(80, 120)
    W = rng.randint(500, 800)
    it = [(rng.randint(1, W // 2), rng.randint(0, 10**6)) for _ in range(n)]
    it = m.split_identical([(w, v) for w, v in it if v > 0])
    tv = sum(v for _, v in it)
    a, r1 = bench(m.dp_capacity, it, W, reps=1)
    b, r2 = bench(m.dp_capacity_swar, it, W, tv, reps=1)
    assert r1 == r2, (r1, r2)
    tot1 += a
    tot2 += b
print(f"f09 capDP  list={tot1:.3f}s swar={tot2:.3f}s speedup={tot1 / tot2:.1f}x")

# f10-like: N=500, values 1-4, W huge
items = [(rng.randint(10**9, 10**12), rng.randint(1, 4)) for _ in range(500)]
W = int(0.3 * sum(w for w, _ in items))
items = m.split_identical(items)
tv = sum(v for _, v in items)
t1, r1 = bench(m.dp_value, items, W, tv)
t2, r2 = bench(m.dp_value_swar, items, W, tv)
print(f"f10 valDP  list={t1:.3f}s swar={t2:.3f}s ans={r1}=={r2} "
      f"speedup={t1 / t2:.1f}x")

# f08-like: N=20000, W=60
items = [(rng.randint(1, 60), rng.randint(0, 10**9)) for _ in range(20000)]
items = m.split_identical([(w, v) for w, v in items if v > 0])
tv = sum(v for _, v in items)
t1, r1 = bench(m.dp_capacity, items, 60)
t2, r2 = bench(m.dp_capacity_swar, items, 60, tv)
print(f"f08 capDP  list={t1:.3f}s swar={t2:.3f}s ans={r1}=={r2} "
      f"speedup={t1 / t2:.1f}x")

# f04-like: 250 usable, W=4000
items = [(rng.randint(1, 4000), rng.randint(0, 10**9)) for _ in range(250)]
items = m.split_identical(items)
tv = sum(v for _, v in items)
t1, r1 = bench(m.dp_capacity, items, 4000)
t2, r2 = bench(m.dp_capacity_swar, items, 4000, tv)
print(f"f04 capDP  list={t1:.3f}s swar={t2:.3f}s ans={r1}=={r2} "
      f"speedup={t1 / t2:.1f}x")

# tiny case: n=12, W=60 (f02-style)
items = [(rng.randint(1, 40), rng.randint(0, 100)) for _ in range(12)]
items = m.split_identical([(w, v) for w, v in items if v > 0])
tv = sum(v for _, v in items)
t1, r1 = bench(m.dp_capacity, items, 60, reps=5)
t2, r2 = bench(m.dp_capacity_swar, items, 60, tv, reps=5)
print(f"tiny capDP list={t1*1000:.2f}ms swar={t2*1000:.2f}ms ans={r1}=={r2}")
