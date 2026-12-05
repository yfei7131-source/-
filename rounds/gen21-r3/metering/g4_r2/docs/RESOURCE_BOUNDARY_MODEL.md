# PROJECT Ω — G4-R2 / T01: Resource Boundary Mathematical Model

**Author Window**: Antigravity A02  
**Status**: Research Analysis (does not alter formal `G4 FAIL`, `watchdog_headroom_ms = 0.0`, budgets, or tolerances)  
**Inherited Empirical Anchor**: A03 Phase B (`0213ec07bd6630798fe1cce12bcf9d762b8fd75c`, 261 independent trials on WSL2 Linux `6.18.58.1-microsoft-standard-WSL2`, Python 3.11.2, single-core pinned cgroup v2)

---

## 1. Purpose and Epistemic Scope

This document establishes disjoint, zero-double-counting mathematical models for **CPU-time** and **wall-clock** resource boundaries in isolated episode execution. It formalizes why user-space asynchronous `SIGKILL` (`cgroup.kill`) enforcement under `watchdog_headroom_ms = 0.0` fails `FINAL_RESOURCE_CONTROL` in A03 Phase B, derives the exact feasibility inequalities linking budget $B$, tolerance $\epsilon$, quantum $Q$, observation delay $D$, teardown cost $T_{\text{stop}}$, and headroom $H$, and strictly separates empirical maxima, statistical summaries, and provable worst-case bounds.

> [!IMPORTANT]
> **Scope Limit (No False Generalization)**: Quantitative parameters substituted in Section 5 come exclusively from A03 Phase B measurements on **non-RT WSL2 (`6.18.58.1-microsoft-standard-WSL2`) + CPython 3.11**. The absence of a provable finite upper bound under non-RT Linux/WSL2 does **not** generalize to `PREEMPT_RT` kernels, isolated bare-metal cores with hardware PMU/timer interrupts, RTOSes, or compiled native runtimes.

---

## 2. Disjoint Cost Decomposition (Zero Double-Counting)

Every cost term below is partitioned onto non-overlapping clock intervals and process sets so that no CPU nanosecond or wall nanosecond is counted twice.

### 2.1 CPU-Time Model (Per-Episode Combined + Lifecycle Ledger)

For an episode $i$ executed inside a delegated cgroup v2 leaf $g$ monitored by parent $p$, let:

- **Metered episode CPU boundary**: $[t_0, t_1]$ where $t_0$ is captured immediately before IPC dispatch (`cg_cpu0`, `parent_cpu0`) and $t_1$ is captured after episode completion or full `cgroup.kill` + `wait4()` reap (`cg_cpu1`, `parent_cpu1`).
- **Child-tree cgroup CPU** (`measured_cpu_ns`): $\Delta C_{\text{child}}(i) = \text{cpu.stat}(t_1) - \text{cpu.stat}(t_0)$ (worker + all direct, exited, and escaped descendants).
- **Parent monitor CPU** (`parent_monitor_cpu_ns`): $\Delta C_{\text{parent}}(i) = C_p(t_1) - C_p(t_0)$.
- **Combined episode CPU** (`combined_cpu_ns`): $C_{\text{comb}}(i) = \Delta C_{\text{child}}(i) + \Delta C_{\text{parent}}(i)$.

Decomposing $C_{\text{comb}}(i)$ into strictly disjoint phases:

$$
C_{\text{comb}}(i) \;=\; W_{\text{eff}}^{\text{cpu}}(i) \;+\; M_{\text{ipc+mon}}^{\text{cpu}}(i) \;+\; D_{\text{obs}}^{\text{cpu}}(i) \;+\; Q_{\text{last}}^{\text{cpu}}(i) \;+\; T_{\text{stop}}^{\text{cpu}}(i)
$$

where:
1. $W_{\text{eff}}^{\text{cpu}}(i) \ge 0$: **Effective algorithmic compute** executed by the task before budget exhaustion (committed work units / solver evaluations).
2. $M_{\text{ipc+mon}}^{\text{cpu}}(i) \ge 0$: **Monitoring, IPC, and scheduling bookkeeping CPU** incurred during normal active monitoring up to the last poll before budget exhaustion (`_send_frame`, `select()`, `pread(cpu.stat)`, `clock_gettime`, worker frame decode, `WorkerStateGuard` audit on clean return).
3. $D_{\text{obs}}^{\text{cpu}}(i) \ge 0$: **Budget observation and trigger delay CPU** burned by the child tree between the instant true combined CPU first crosses the trigger threshold $B_{\text{trig}}^{\text{cpu}} = B_{\text{cpu}} - H_{\text{cpu}}$ and the instant the monitor observes $C_{\text{obs}} \ge B_{\text{trig}}^{\text{cpu}}$. It is composed of:
   - Requested poll sleep interval $\tau_{\text{req}}$ (software timer choice, fixed in T02 for `SUPP-04`), plus
   - Kernel/hypervisor wakeup & scheduler preemption delay $\delta_{\text{sched}}^{\text{cpu}}$ (e.g., EEVDF base slice while worker spins on the same pinned CPU).
4. $Q_{\text{last}}^{\text{cpu}}(i) \ge 0$: **Last uninterruptible compute quantum** already committed at the moment the trigger check runs (for cooperative quantum control: the remaining part of the currently executing quantum; for asynchronous OS kill: residual user/kernel execution between trigger decision and kernel `SIGKILL` delivery across all threads/descendants in `cgroup.kill`).
5. $T_{\text{stop}}^{\text{cpu}}(i) \ge 0$: **Termination and resource release CPU** paid *after* the stop decision:
   - **Graceful IPC return** (clean completion or cooperative checkpoint): $T_{\text{grace}}^{\text{cpu}}$ = response frame serialization + `WorkerStateGuard` + `os.pread(cpu.stat)` (worker stays alive; zero `do_exit()`/`mmput()`).
   - **Asynchronous hard kill** (`cgroup.kill` -> `SIGKILL`): $T_{\text{kill}}^{\text{cpu}} = T_{\text{kill,child}}^{\text{cpu}} + T_{\text{kill,parent}}^{\text{cpu}}$, encompassing kernel `do_exit()`, `mmput()` page-table teardown for CPython + descendants, `wait4()` reap loop, `close(fds)`, and `rmdir(cg_dir)`.

6. **Initialization and Lifecycle Cost (Strictly Separate Ledger Tier — Zero Double-Counting)**:
   For a batch of $N$ episodes over a complete runtime session:
   $$
   C_{\text{total,batch}}^{\text{cpu}} \;=\; \sum_{i=1}^{N} C_{\text{comb}}(i) \;+\; \underbrace{L_{\text{init}}^{\text{cpu}} \;+\; \sum_{w} L_{\text{spawn}}^{\text{cpu}}(w) \;+\; \sum_{w} L_{\text{retire}}^{\text{cpu}}(w)}_{L_{\text{lifecycle}}^{\text{cpu}}} \;+\; C_{\text{learn}}^{\text{cpu}}
   $$
   **Anti-double-counting invariant**:
   - On `KILL_RETIRE`, all kill-teardown parent CPU and killed-episode child teardown CPU are already inside $T_{\text{kill}}^{\text{cpu}}(i) \subset C_{\text{comb}}(i)$; therefore `KILL_RETIRE` records `parent_cpu_ns = 0`, `worker_pre_cgroup_cpu_ns = 0`, and `cgroup_cpu_ns = idle_cg_prior` (strictly inter-episode idle gap before episode $i$).
   - On `CLEAN_RETIRE` (dirty recycle or `close()`), teardown occurs strictly *after* `parent_cpu1` / `cg_cpu1` of episode $i$ are sealed, so $L_{\text{retire}}^{\text{cpu}}(w)$ is completely disjoint from $C_{\text{comb}}(i)$.
   - Per-worker cgroup conservation holds identically:
     $$
     L_{\text{boot,cg}}(w) \;+\; \sum_{i \in \mathcal{E}(w)} \Delta C_{\text{child}}(i) \;+\; L_{\text{idle+teardown,cg}}(w) \;=\; C_{\text{cg,final}}(w)
     $$
   - Single-episode cold cost (if a single episode must bear its own spawn) is $C_{\text{comb}}(i) + L_{\text{spawn}}(w)$, whereas amortized full-lifecycle cost for $N > 0$ (ONLY valid when `lifecycle_completeness_status == "COMPLETE"`) is $C_{\text{total,batch}}^{\text{cpu}} / N$.

---

### 2.2 Wall-Clock Model (Separate from CPU-Time)

Wall-clock time $W_{\text{total}}(i) = t_1^{\text{mono}} - t_0^{\text{mono}}$ advances during **both** CPU execution and blocking waits (`time.sleep()`, futex/I/O waits, and host preemption):

$$
W_{\text{total}}(i) \;=\; W_{\text{eff}}^{\text{wall}}(i) \;+\; W_{\text{idle/block}}(i) \;+\; M_{\text{ipc+mon}}^{\text{wall}}(i) \;+\; D_{\text{obs}}^{\text{wall}}(i) \;+\; Q_{\text{last}}^{\text{wall}}(i) \;+\; T_{\text{stop}}^{\text{wall}}(i) \;+\; J_{\text{preempt}}^{\text{wall}}(i)
$$

where:
- $W_{\text{idle/block}}(i) \ge 0$ is deliberate task sleeping or blocking I/O (zero CPU cost, nonzero wall cost).
- $J_{\text{preempt}}^{\text{wall}}(i) \ge 0$ is external scheduling/hypervisor preemption stall during which neither the worker nor the monitor runs (zero process CPU cost, **unbounded** wall cost on non-RT host/hypervisor).
- Notice the fundamental asymmetry: on a single pinned CPU, $\Delta C_{\text{child}}(i) + \Delta C_{\text{parent}}(i) \le W_{\text{total}}(i)$ (physical conservation: 1 core delivers at most $1\text{ s}$ CPU per $1\text{ s}$ wall), whereas wall time can exceed CPU time arbitrarily whenever $W_{\text{idle/block}} > 0$ or $J_{\text{preempt}}^{\text{wall}} > 0$.

---

## 3. Feasibility Inequalities Linking $(B, \epsilon, H, Q, D, T_{\text{stop}})$

Let $B$ be the formal resource budget (CPU or wall), $\epsilon \ge 0$ the formal post-budget tolerance (`cpu_tolerance_ms = 0.20`, `wall_tolerance_ms = 0.50`), and $H \ge 0$ the internal trigger headroom (`trigger_threshold = B - H`, currently fixed at $H = 0.0$ in formal evaluation).

### 3.1 Necessary and Sufficient Condition for Final-Budget Satisfaction

Suppose a task attempts to consume more than $B - H$. At the instant the stop trigger fires, observed usage is:

$$
R_{\text{obs}} \;=\; (B - H) + \Delta_{\text{obs}}, \qquad 0 \le \Delta_{\text{obs}} \le D_{\text{obs}}
$$

After the trigger fires, the residual uninterruptible quantum $Q_{\text{rem}} \le Q_{\max}$ and stop/teardown cost $T_{\text{stop}}$ accrue before the measurement boundary closes:

$$
R_{\text{final}} \;=\; R_{\text{obs}} + Q_{\text{rem}} + T_{\text{stop}} \;=\; B - H + \Delta_{\text{obs}} + Q_{\text{rem}} + T_{\text{stop}}
$$

Therefore, guaranteeing final budget compliance $R_{\text{final}} \le B + \epsilon$ requires:

$$
\boxed{\; H \;\ge\; D_{\text{obs,max}} + Q_{\max} + T_{\text{stop,max}} - \epsilon \;} \tag{Eq. 1: Headroom Constraint}
$$

Simultaneously, for the system to accomplish **non-zero useful work** ($W_{\text{eff}} > 0$) before triggering, the remaining usable budget after fixed per-episode monitoring overhead $M_{\text{fixed}}$ and reserve $H$ must be strictly positive:

$$
\boxed{\; W_{\text{eff,avail}} \;=\; B - H - M_{\text{fixed}} \;>\; 0 \quad \Longleftrightarrow \quad B + \epsilon \;>\; M_{\text{fixed}} + D_{\text{obs,max}} + Q_{\max} + T_{\text{stop,max}} \;} \tag{Eq. 2: Usable Work Constraint}
$$

### 3.2 Direct Corollary for `H = 0.0` (Formal Policy)

When formal trigger headroom is locked at $H = 0.0$, Eq. 1 reduces to:

$$
D_{\text{obs,max}} + Q_{\max} + T_{\text{stop,max}} \;\le\; \epsilon \tag{Eq. 3: Zero-Headroom Barrier}
$$

- **CPU axis** ($\epsilon_{\text{cpu}} = 0.20\text{ ms}$): Total post-trigger overshoot (observation delay + last quantum + termination/teardown) MUST be $\le 0.20\text{ ms}$.
- **Wall axis** ($\epsilon_{\text{wall}} = 0.50\text{ ms}$): Total post-trigger wall latency (timer wakeup jitter + termination/reap wall) MUST be $\le 0.50\text{ ms}$.

**Critical structural implication**: Under Eq. 3, **even an idealized zero-latency watchdog ($D_{\text{obs}} = 0, Q_{\max} = 0$)** CANNOT satisfy `FINAL_RESOURCE_CONTROL` whenever termination/teardown cost alone exceeds $\epsilon$ ($T_{\text{stop}} > \epsilon$).

---

## 4. Strict Separation of Bound Classes

| Bound Class | Mathematical Definition | Valid Claims | Invalid / Prohibited Claims |
| :--- | :--- | :--- | :--- |
| **1. Empirical Maximum** | $\hat{R}_{\max}^{(n)} = \max_{1 \le k \le n} R_k$ over $n$ observed runs on fixed hardware/OS | Lower bound on true worst case; valid falsifier (a single violation disproves compliance) | **NOT** an upper bound on run $n+1$; passing $n$ trials never proves worst-case safety |
| **2. Statistical Estimate** | Median, IQR, p95/p99 over $n$ runs | Characterizes typical cost and variance; useful for engineering comparison | **NOT** a hard budget guarantee; tail outliers still violate hard resource gates |
| **3. Provable Worst-Case Upper Bound** | Deterministic $U < \infty$ such that $\forall$ admissible inputs and schedules, $R_{\text{final}} \le U$ | Required for mathematical hard-budget guarantees | **Does NOT exist** for asynchronous user-space `SIGKILL` or wall-clock deadlines on non-RT Linux/WSL2 |

### Proof Sketch: Why No Provable Finite Upper Bound Exists on Non-RT WSL2

On WSL2 (`6.18.58.1-microsoft-standard-WSL2`, non-RT kernel inside Hyper-V):
1. **Unbounded wall preemption ($J_{\text{preempt}}^{\text{wall}}$)**: The Windows host scheduler and Hyper-V vCPU dispatcher can preempt the Linux guest for arbitrary intervals outside guest kernel control; no finite deterministic $U_{\text{wall}}$ exists.
2. **Unbounded user-space poll wakeup ($D_{\text{obs}}^{\text{cpu}}$)**: User-space `select()`/`hrtimer` wakeups are subject to non-RT timer slack and EEVDF scheduling slice contention (confirmed empirically in A03 Phase B `R1b_b21_tail_spin_c2_w60_0`: `polls=1`, trigger delayed to `4.918 ms` on a `2.0 ms` CPU budget).
3. **Kernel teardown floor ($T_{\text{kill}}^{\text{cpu}} > \epsilon_{\text{cpu}}$)**: Asynchronous `cgroup.kill` invokes Linux `do_exit()` + `mmput()` over the CPython worker address space and any descendants, consuming `1.18–1.90 ms` CPU even on a single process (and up to `5.4 ms` with escaped descendants), which empirically falsifies Eq. 3 ($T_{\text{kill}} \gg 0.20\text{ ms}$) in **100% (`12/12`)** of A03 Phase B `B2_1` tail-spin trials.

---

## 5. Quantitative Substitution from Inherited A03 Phase B Evidence

All values below are inherited verbatim from A03 Phase B (`0213ec07bd6630798fe1cce12bcf9d762b8fd75c`, `PHASE_B_REPORT.md` and `phase_b_independent_stats.json`) — zero timed experiments were re-run.

| Component | Symbol | Inherited A03 Phase B Measurement (`R1b`, WSL2) | Class | Comparison vs Formal Spec |
| :--- | :--- | :--- | :--- | :--- |
| Warm clean combined CPU (`B1_1`, `2 ms` budget, $n=28$) | $W_{\text{eff}} + M_{\text{warm}} + T_{\text{grace}}$ | Median `1.07 ms`, max `2.171 ms` (`28/28 <= 2.20 ms`) | Empirical / Statistical | Fits $2.0 + 0.20\text{ ms}$ warm (`mon_med = 0.285 ms`) |
| Cold runtime lifecycle (`B1_2`, $n=6$) | $L_{\text{init}} + L_{\text{spawn}} + L_{\text{retire}}$ | Median `9.29 ms`, max `11.53 ms` (`init 3.18 + spawn 4.52 + teardown 1.47`) | Empirical / Statistical | Single cold spawn (`4.52 ms`) exceeds $2.20\text{ ms}$ budget |
| Outer Python process startup (`B1_2`) | $L_{\text{outer\_py}}$ | `77–108 ms` (outside runtime class) | Empirical | Dominates unamortized single-process cold cost |
| Trigger overshoot on `B2_1` tail spin ($n=12$) | $D_{\text{obs}}^{\text{cpu}}$ | `11/12 <= +0.20 ms`; 1 outlier `+2.918 ms` (`polls=1`, `trig 4.918 ms` on `2 ms`) | Empirical | `11/12` tight; `1/12` scheduling tail falsifies bound |
| Trigger overshoot on `B_SUPP_DELAYED_BURST` ($4\text{ ms}$ CPU) | $D_{\text{obs}}^{\text{cpu}}$ | `trig 6.659 ms` (`+2.659 ms` on `R1b` idle 0.80 backoff) | Empirical | Mitigated (not bounded) by T02 (`<= 1.50 ms` idle cap) |
| Post-`SIGKILL` CPU teardown (`B2_1`, $n=12$) | $T_{\text{kill}}^{\text{cpu}}$ | Median `+1.35–1.50 ms` (range `~1.18–1.90 ms`); final `0/12 <= B + 0.20 ms` | Empirical | **$6\times\text{–}9.5\times$ larger than $\epsilon_{\text{cpu}} = 0.20\text{ ms}$** |
| Post-`SIGKILL` CPU teardown with descendants (`B2_2`, $n=8$) | $T_{\text{kill}}^{\text{cpu}}$ | Worst final `+5.428 ms`; final `0/8` | Empirical | Scales with descendant count & address spaces |
| Post-`SIGKILL` wall teardown (`B3_1`, $n=6$) | $T_{\text{kill}}^{\text{wall}}$ | Trigger `6/6 <= +0.50 ms`; final `+1.571..+2.380 ms` (`0/6`) | Empirical | **$3.1\times\text{–}4.8\times$ larger than $\epsilon_{\text{wall}} = 0.50\text{ ms}$** |

### Mathematical Diagnosis Summary

1. **Why Polling Optimization Alone Cannot Close G4**: Even if T02 reduced $D_{\text{obs}}^{\text{cpu}} \to 0$ on every trial, Eq. 3 still fails for every hard-killed task because $T_{\text{kill}}^{\text{cpu}} \approx 1.35\text{--}1.90\text{ ms} > 0.20\text{ ms}$ and $T_{\text{kill}}^{\text{wall}} \approx 1.57\text{--}2.38\text{ ms} > 0.50\text{ ms}$.
2. **Only Two Mathematically Viable Paths to Reduce $R_{\text{final}} - B$**:
   - **Path 1 (Eliminate `SIGKILL` on the normal budget-exhaustion path)**: Replace asynchronous `SIGKILL` with **bounded compute quanta + graceful in-worker checkpoint/yield** (Mechanism B+C, T03), dropping $T_{\text{stop}}$ from $T_{\text{kill}} \approx 1.5\text{ ms}$ to $T_{\text{grace}} \approx 0.05\text{--}0.15\text{ ms}$ AND using an explicit internal cooperative reserve $H_{\text{coop}} \ge Q_{\max} + M_{\text{step}}$ (for cooperative tasks, while retaining `cgroup.kill` as non-cooperative OS backstop).
   - **Path 2 (Change execution substrate / OS / headroom policy)**: Either lower $T_{\text{kill}}$ via tiny native static binaries (Mechanism E, removing CPython's ~25–40 MB RSS `mmput()` teardown), move to bare-metal/RT Linux (T04), or formally revise $(B, \epsilon, H)$ via governance (outside A02's authority).
