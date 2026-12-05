# PROJECT Ω — G4-R2 / T03: Bounded Compute Control Mechanism Study

**Author Window**: Antigravity A02  
**Status**: Research Prototype & Comparative Analysis (isolated under `g4_r2/prototype/`; does NOT replace locked `v1.1`, `RT-P01`, or alter `G4 FAIL`, formal `watchdog_headroom_ms = 0.0`, budgets, or tolerances)

---

## 1. Why Existing OS Throttles (`cpu.max`, `RLIMIT_CPU`) Are NOT Sufficient Standalone Solutions

Before comparing new control mechanisms, two frequently proposed Linux primitives must be explicitly ruled out as standalone microsecond-level single-task hard budget solutions:

1. **Linux cgroup v2 `cpu.max` (CFS/EEVDF bandwidth controller)**:
   - `cpu.max` enforces a *recurring* quota per period (minimum practical period $\ge 1\text{ ms}$) by **throttling** runnable tasks until the next period rather than **terminating** a task upon reaching a one-shot cumulative CPU budget $B$.
   - Throttling converts CPU overuse into **wall-clock overrun** ($W_{\text{total}} \gg B_{\text{wall}}$), does not stop the task on budget exhaustion, and still incurs full `cgroup.kill` teardown $T_{\text{kill}} \approx 1.35\text{--}1.90\text{ ms}$ if a monitor subsequently kills the throttled process.
2. **POSIX `RLIMIT_CPU`**:
   - Granularity is **1 integer second** ($1000\text{ ms}$, $500\times$ coarser than the $2.0\text{ ms}$ Pareto budget).
   - Furthermore, IC01-C / IC01-D independently confirmed a Linux 6.18 WSL2 cputimer bug affecting `RLIMIT_CPU` delivery reliability.

---

## 2. Comparative Evaluation of Five Control Mechanisms (A–E)

Each mechanism is evaluated strictly against T01's feasibility inequalities:
$$
H \ge D_{\text{obs,max}} + Q_{\max} + T_{\text{stop,max}} - \epsilon, \qquad B + \epsilon > M_{\text{fixed}} + D_{\text{obs,max}} + Q_{\max} + T_{\text{stop,max}}
$$

| Option | Mechanism | Terms Reduced | Theoretical Feasibility (Non-RT Linux/WSL2) | Applicability Scope | Min. Implementation Cost | Residual Failure Mode / Counterexample |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **A** | **Interruptible compute primitives** (e.g., C-extension / bytecode hook checking atomic stop flag every $k$ ops) | Shrinks $Q_{\max}$ (e.g., to $< 50\;\mu\text{s}$), avoids `SIGKILL` ($T_{\text{kill}} \to T_{\text{grace}}$) | **Conditional**: feasible only inside controlled primitive loops; no provable bound if task enters uninstrumented C calls (`re`, `numpy`, `zlib`, `sleep`) | Pure-Python or custom-compiled solver kernels only; NOT arbitrary black-box binaries | Medium–High (requires instrumenting or modifying every solver primitive / interpreter hook) | Uninstrumented C-extension call or syscall blocks interrupt check until completion |
| **B** | **Bounded compute quanta & checkpoints** (explicit chunked step loop + pre-quantum reserve check + graceful IPC checkpoint return) | Eliminates `SIGKILL` ($T_{\text{kill}} \approx 1.5\text{ ms} \to T_{\text{grace}} \approx 0.05\text{--}0.15\text{ ms}$); bounds $Q_{\max}$ to 1 declared quantum | **High for cooperative structured tasks** (iterative search, MITM/beam/DP solvers); **does NOT hold** for arbitrary non-cooperative code | Any iterative/steppable algorithm (`OmegaLPMR2` search steps, chunked loops) | **Low** (self-contained controller wrapper + standard quantum task interface) | A single oversized quantum ($Q > H_{\text{coop}}$) or rogue non-cooperative loop still triggers OS kill tail |
| **C** | **Cooperative budget control + non-cooperative OS isolation** (Option B inside cgroup v2 worker with fail-closed `cgroup.kill` backstop) | Cooperative path eliminates $T_{\text{kill}}$ and worker respawn; OS backstop bounds blast radius of uncooperative/escaped code | **Best hybrid**: separates normal bounded-budget stop (graceful, low overhead) from adversarial fault containment (fail-closed `cgroup.kill`) | Both cooperative solvers (fast graceful path) and untrusted/faulty tasks (isolated kill path) | **Low** (directly reuses `g4_r2` `PersistentCgroupWorkerRuntime` with `headroom=0.0` unchanged) | Non-cooperative tasks STILL pay $T_{\text{kill}}$ (`~1.35–1.90 ms`) + WSL2 wall preemption jitter |
| **D** | **Upfront resource reservation & conservative admission** (reject tasks whose $M_{\text{fixed}} + Q_{\max} + H_{\text{coop}} > B$ before execution) | Prevents mathematically infeasible episodes from ever starting (`W_eff_avail <= 0`) | **Necessary companion, NOT standalone**: prevents doomed launches, but alone cannot execute or interrupt tasks | Pre-execution gate paired with B/C | **Very Low** (explicit admission equation + transparent rejection accounting) | Trivially abused if thresholds are tuned to reject everything -> MUST report both completed work and rejection rate |
| **E** | **Lower-overhead native compute execution** (compiled C/Rust/Zig tiny static worker without CPython VM) | Shrinks $L_{\text{spawn}}$ (`4.5 ms` -> `< 0.5 ms`), $M_{\text{fixed}}$, and `mmput()` $T_{\text{kill}}$ (small RSS page tables vs CPython's ~25–40 MB) | **Strongest long-term path for non-cooperative `SIGKILL` tail**, but requires rewriting runtime + solver out of CPython and still lacks hard-RT guarantees on WSL2 | Production native workloads; cannot execute unmodified Python `OmegaLPMR2` without embedding Python (which re-introduces RSS/`mmput` cost!) | **High** (new toolchain, ABI, and solver rewrite; out of scope for minimal R2b prototype) | Embedding CPython negates `mmput` savings; non-RT WSL2 scheduler jitter remains |

---

## 3. Selected Prototype Architecture: Mechanism B + C (+ Explicit D Admission)

We select **one** minimal, highest-leverage research prototype: **Bounded Compute Quanta & Checkpoints wrapped inside Non-Cooperative Delegated Cgroup v2 Isolation (`g4_r2/prototype/bounded_quantum_controller.py`)**, accompanied by transparent upfront feasibility admission (D):

1. **Formal Policy Zero-Drift**:
   - The outer `PersistentCgroupWorkerRuntime` runs with **unchanged formal `EpisodeBudgetSpec.watchdog_headroom_ms = 0.0`**, unchanged tolerances (`0.20 ms` CPU / `0.50 ms` wall), and unchanged cgroup v2 `cgroup.kill` + 10-invariant `WorkerStateGuard`.
2. **Cooperative Bounded-Quantum Loop (Inside Worker)**:
   - A cooperative task implements `step_quantum(state) -> (new_state, work_units_done, is_done, output)`.
   - Before each quantum, the worker reads `CLOCK_PROCESS_CPUTIME_ID` and `perf_counter_ns` and checks whether:
     $$
     C_{\text{worker}} + H_{\text{coop}}^{\text{cpu}} \le B_{\text{cpu}} \quad \text{and} \quad W_{\text{worker}} + H_{\text{coop}}^{\text{wall}} \le B_{\text{wall}}
     $$
     where $H_{\text{coop}}$ is an **explicit, pre-declared research-only internal cooperative stop reserve** ($H_{\text{coop}} \ge Q_{\max} + M_{\text{step}}$).
   - If the next quantum cannot safely fit, the worker **gracefully yields** (`channel="COOP_QUANTUM_CHECKPOINT_STOP"`, `output="<ABSTAIN>"`, `checkpoint_state` preserved) over the persistent IPC socket:
     - **Zero `SIGKILL`** (`hard_killed=False`)
     - **Zero `do_exit()`/`mmput()` teardown** ($T_{\text{stop}} = T_{\text{grace}}$ instead of $T_{\text{kill}}$)
     - **Zero worker respawn** (`worker_recycled_after_episode=False`, next episode remains warm!)
3. **Non-Cooperative OS Isolation Backstop**:
   - If a task violates its quantum contract (e.g., ignores checkpoints and spins indefinitely, or forks escaped `setsid()` descendants), the outer `PersistentCgroupWorkerRuntime` watchdog (`headroom=0.0`) still terminates the entire cgroup atomically via `cgroup.kill`, cleans all descendants (`0` orphans), and recycles the worker.
4. **Anti-Cheating Accounting Contract**:
   - Every batch report (`BoundedQuantumBatchSummary`) MUST report simultaneously:
     - `effective_work_units_completed` (proves real work was done, not trivial no-op)
     - `completed_episodes`, `early_stopped_episodes`, `admission_rejected_episodes`, `hard_killed_episodes`
     - `rejection_rate` and `non_completion_rate` (explicitly prevents "reject everything to pass budget")
     - Full conserved `RtP01Ledger` + `lifecycle_completeness_status == "COMPLETE"` (zero hidden teardown or shrunk denominators).

---

## 4. Falsifiable Hypothesis, Explicit Counterexamples, and A03 Validation Matrix

### Falsifiable Hypothesis (`H-T03`)

> On a warm persistent cgroup v2 worker, for cooperative workloads whose declared maximum quantum CPU satisfies $Q_{\max} \le 0.25\text{ ms}$ with fixed monitoring overhead $M_{\text{warm}} \approx 0.30\text{ ms}$ and cooperative reserve $H_{\text{coop}} \ge Q_{\max} + M_{\text{warm}}$, graceful checkpoint termination eliminates `SIGKILL` teardown (`hard_killed = 0%`, `worker_recycled = 0%`), completes strictly positive effective work (`effective_work_units > 0`), and reduces final combined CPU overshoot by $\ge 1.0\text{ ms}$ relative to asynchronous `SIGKILL` (`T_kill ~ 1.35–1.90 ms`) under identical budgets $B_{\text{cpu}} \in \{2.0, 4.0, 8.0\}\text{ ms}$.

### Explicit Counterexamples (Boundary of Mechanism B+C)

1. **Counterexample CE-1 (Non-Cooperative Quantum Violation)**: A rogue task that enters an uncheckpointed infinite loop inside `step_quantum()` bypasses cooperative checks, triggers the OS cgroup v2 `WATCHDOG_CPU_LIMIT`, is killed via `cgroup.kill`, and STILL incurs the kernel `SIGKILL` teardown tail $T_{\text{kill}}$. **Proves**: Mechanism B+C does NOT solve final-budget `SIGKILL` overshoot for arbitrary uncooperative Python code.
2. **Counterexample CE-2 (Infeasible Tight Budget / Oversized Quantum)**: A task with $Q_{\max} = 1.8\text{ ms}$ under $B_{\text{cpu}} = 2.0\text{ ms}$ and $H_{\text{coop}} = 0.6\text{ ms}$ fails admission (`B - H_coop < Q_max`) and is transparently rejected (`ADMISSION_REJECTED`, `effective_work_units = 0`, `rejection_rate > 0`). **Proves**: Bounded-quantum control requires $Q_{\max} \ll B$.
3. **Counterexample CE-3 (External WSL2 Preemption)**: Even during a compliant `0.15 ms` quantum, a Hyper-V host preemption can stall wall-clock beyond $B_{\text{wall}}$. **Proves**: Non-RT WSL2 cannot offer a provable worst-case wall upper bound even for cooperative tasks.

### Minimal Independent Validation Matrix for A03 (Recommended Next Step)

| Experiment ID | Workload | Budget $(B_{\text{cpu}}, B_{\text{wall}})$ | Primary Metrics to Verify | Falsification Criterion |
| :--- | :--- | :--- | :--- | :--- |
| **M-T03-1** | Cooperative solvable task (`target=4` quanta, $Q \approx 0.15\text{ ms}$) | `(2.0 ms, 12.0 ms)` warm | `effective_work_units == 4`, `hard_killed == False`, `combined_cpu_ms <= 2.20 ms` | Fails if warm cooperative task cannot complete useful work within `2.0 + 0.20 ms` |
| **M-T03-2** | Cooperative long task (`target=500` quanta, $Q \approx 0.15\text{ ms}$) | `(2.0 ms, 12.0 ms)` & `(4.0 ms, 20.0 ms)` warm | `effective_work_units > 0`, `hard_killed == False`, `worker_recycled == False`, `combined_cpu_ms <= B + 0.20 ms` | Falsifies `H-T03` if graceful checkpoint still exceeds `B + 0.20 ms` or triggers `SIGKILL` |
| **M-T03-3** | Infeasible quantum (`Q_max = 1.8 ms`) | `(2.0 ms, 12.0 ms)` | `status == "ADMISSION_REJECTED"`, `rejection_rate` explicitly logged, `0` silent drops | Fails if infeasible task is silently dropped or mislabeled `CORRECT` |
| **M-T03-4** | Non-cooperative rogue task (CE-1) | `(4.0 ms, 20.0 ms)` | `hard_killed == True`, `termination_reason == "WATCHDOG_CPU_LIMIT"`, `0` orphans, worker recycled | Fails if OS cgroup v2 fail-closed backstop fails to kill or leaks descendants |
