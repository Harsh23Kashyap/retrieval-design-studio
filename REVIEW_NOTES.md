# Review notes

Independent protocol review preceded scoring. It required fixed request sequences across timing repetitions and an explicit unique-window unit; `AMENDMENTS.md` records the clarification before the initial freeze.

An independent implementation review read `PROTOCOL.md`, `AMENDMENTS.md`, `retrieval.py`, `design.py`, `data.py` and `study.py` through EOF (599 lines at review time). It found no held-out leakage, selector fairness, repeat grouping, p95 indexing, oracle-selection or recall/nDCG denominator issue. Two limitations were recorded before held-out evaluation:

- The generic predictor's LRU uses query IDs while the actual retriever uses exact text. Calibration/test text is unique after the documented source corrections, so these keys are equivalent for all primary selections. The source fit split retains internal duplicate texts (including IDs 85/86 and 89/90); it is not a generic guarantee for arbitrary callers. The separate validator checks exact-text uniqueness in evaluated windows.
- The exported `oracle_quality_regret` field clips a negative difference to zero if an over-budget design has higher recall than the budget-feasible oracle. Report it as a **nonnegative recall shortfall**, not as a feasibility or optimality certificate. Violations are always reported separately.

The initial freeze commit is `11a3dc5`. Protocol and primary implementation remain unchanged after that freeze; website/report/validation code is separate. These notes do not assert that either selector improves the result.

Coverage follows directly from the frozen schedule: all 300 official test queries receive actual quality rankings, while the latency windows use 32 query IDs from each of six cohorts, or 192 distinct test query IDs. The other patterns use subsets of those same cohort pools. The 128-entry cache never faces more than 32 distinct query IDs in a window, so this experiment does not test eviction pressure. Repeated-window p95 can exclude the few initial misses in the recurring pattern; the request trace exposes them rather than implying every request is fast.
