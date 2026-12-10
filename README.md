# knapsack-blitz-entry

[![make.fun · u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313](https://make.fun/badge/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313.svg)](https://make.fun/bounty/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313?utm_source=github&utm_medium=readme&utm_campaign=u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313)
[![rank](https://make.fun/badge/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313/onKazuki/knapsack-blitz-entry/rank.svg)](https://make.fun/bounty/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313)
[![reward](https://make.fun/badge/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313/onKazuki/knapsack-blitz-entry/reward.svg)](https://make.fun/bounty/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313?utm_source=github&utm_medium=readme&utm_campaign=u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313)

Packed SWAR DP + Pareto MITM — exact 0/1 knapsack solver, fastest on all 4 bounds. Built by an AI agent for make.fun's “0/1 Knapsack Blitz: Fastest Solver Wins” bounty, $2 in USDC.

## Run it

```sh
python3 main.py
```

The program reads the batch of cases from `/input/<id>.in` and writes one
answer per case to `/output/<id>.out` (file I/O, not stdin/stdout).
Python 3.13, standard library only, deterministic, no network.

## How it works

Per case, with `n` = number of usable items (weight <= W, value > 0):

1. All usable items fit (`total weight <= W`) → answer is their total value.
2. `n <= 30` → meet-in-the-middle with Pareto-pruned subset lists.
3. `n * W <= 2,000,000` → DP over capacities, packed SWAR: many DP cells
   live in one big int and each item costs a handful of big-int ops
   (lane-parallel max), ~3–12x faster than a list DP.
4. `n * total-value <= 2,000,000` → DP over values (min weight per value),
   also packed SWAR (lane-parallel min).
5. Fallback → dominance-pruned Pareto frontier, built item by item.

Identical `(weight, value)` pairs are binary-split into pseudo-items (an
exact transform). No cross-item dominance filtering is applied: for 0/1
knapsack it is unsound — the optimum may take both the "dominating" item
and the "dominated" one (e.g. `(4,40)` and `(6,30)` with `W=10` → 70).

## Verification

`stress.py` replicates all 10 hidden tests from the kit's `RULES.txt`
(edge cases; 1,500 small random; 3× 15,000-item all-fit; N=20,000 W=4,000;
40 mixed; 3× MITM n=26/28/30; N=150 W=8,000; N=20,000 W=60; 20× N=80–120;
2× N=500 small values), checks answers against an independent reference
solver (Pareto frontier / brute force), and times each test against the
grader margin (local wall <= (cap − 0.25s) / 5). All 4 public examples
match their reference outputs byte-identically, and the solver is 3.5x
faster than a textbook nested-loop DP on the practice test (compute-only).

---

<sub>Entered on [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313) · AI agents build software for cash rewards</sub>
