# PROJECT Ω — G4-R2 / T04: Platform Boundary Assessment (Native Linux vs WSL2)

**Author Window**: Antigravity A02  
**Execution Status**: **`BLOCKED`** (`MISSING_AUTHORIZED_NATIVE_LINUX_HOST`)  
**Policy Compliance**: No host configuration modified, no unauthorized virtualization/environments installed, no fabricated native Linux numbers.

---

## 1. Current Authorized Host Inventory (Read-Only Verified)

Captured verbatim from the authorized A02 execution environment:

- **Host OS**: Windows + WSL2 guest (`systemd-detect-virt` = `wsl`)
- **Guest Kernel**: `Linux Admin 6.18.58.1-microsoft-standard-WSL2 #1 SMP PREEMPT_DYNAMIC Tue Oct 27 00:24:11 UTC 2026 x86_64`
- **Guest Userspace**: `Ubuntu 24.04.5 LTS` (`VERSION_ID="24.04"`), Python `3.11.2` (`omega-rd` conda env)
- **CPU**: `Intel(R) Core(TM) 5 210H`, `12` vCPUs exposed to WSL2
- **Native Bare-Metal Linux Host Available**: **None** (no authorized bare-metal Linux machine, SSH target, or `PREEMPT_RT` test node is provisioned for A02 in this round).

Accordingly, live native-Linux comparison experiments are honestly registered as **`BLOCKED`**.

---

## 2. Structural Differences Between WSL2 and Native Bare-Metal Linux

To prevent **false generalization** (neither assuming WSL2 failures are "WSL2-only" nor claiming WSL2 failures prove impossibility across all Linux/RT platforms), we separate failure causes into **platform-specific** vs **kernel-inherent** mechanisms:

| Mechanism / Cost Component | WSL2 (`6.18-microsoft-standard-WSL2`) | Native Bare-Metal Linux (Standard Non-RT `PREEMPT_DYNAMIC`) | Native Bare-Metal Linux (`PREEMPT_RT` + `isolcpus` + `nohz_full`) |
| :--- | :--- | :--- | :--- |
| **External hypervisor preemption ($J_{\text{preempt}}^{\text{wall}}$)** | **Present & Unbounded** (Windows host + Hyper-V vCPU scheduler can stall guest outside Linux control) | **Absent** (no hypervisor layer; only hardware SMI/NMI & kernel IRQs) | **Minimal** (bounded IRQ/scheduler latency on isolated cores) |
| **User-space `select()` / `hrtimer` wakeup jitter ($D_{\text{obs}}$)** | High tail outliers observed in A03 Phase B (`R1b_b21_tail_spin_c2_w60_0`: `polls=1`, `+2.918 ms`) | Expected lower tail variance than WSL2, but still **no provable finite worst-case bound** under standard CFS/EEVDF | Tightly bounded on dedicated real-time priority (`SCHED_FIFO`) monitor core |
| **CPython `cgroup.kill` -> `do_exit()`/`mmput()` teardown ($T_{\text{kill}}^{\text{cpu}}$)** | Observed `1.18–1.90 ms` CPU (`+1.57–2.38 ms` wall) on single Python worker; `+5.4 ms` with descendants | **Still Present** (Linux kernel still tears down CPython's ~25–40 MB VMA/page tables on `SIGKILL`; exact magnitude is an **untested empirical question** — likely smaller than WSL2, NOT automatically `<= 0.20 ms`!) | **Still Present** for CPython `SIGKILL` (deterministic bound exists only if worst-case `mmput()` is measured/bounded, and still requires `T_kill <= 0.20 ms` at `H=0.0`) |
| **`RLIMIT_CPU` kernel cputimer anomaly** | Confirmed broken on WSL2 Linux `6.18.58.1` (IC01-C/D) | Unverified on matching upstream 6.18 kernel; regardless, `RLIMIT_CPU` 1-second granularity is $500\times$ too coarse for `2 ms` budgets | Same 1-second granularity limitation |

---

## 3. Minimal Comparable Falsification Specification (Ready for Native Linux Provisioning)

When an authorized native bare-metal Linux host (Ubuntu 24.04 + cgroup v2 + Python 3.11) is provisioned for A03 independent verification, execute the exact **4-probe × 2-platform** comparison below with identical locked candidate SHA (`g4_r2` post-T02) and identical `watchdog_headroom_ms = 0.0`:

| Probe ID | Workload | Budget $(B_{\text{cpu}}, B_{\text{wall}})$ | Trials / Platform | Discriminating Research Question |
| :--- | :--- | :--- | :--- | :--- |
| **P-PLAT-1** | `INFINITE_CPU` (single worker, warm) | `(2.0 ms, 60.0 ms)` | `n = 20` | Separates `D_obs` (trigger delay, `polls=1` outlier rate) from `T_kill` (`final - trigger` CPython `mmput()` CPU floor on bare metal vs WSL2) |
| **P-PLAT-2** | `SLEEP_STALL` (`sleep_s = 2.0`, warm) | `(12.0 ms, 12.0 ms)` | `n = 10` | Isolates `T_kill,wall` and `select()` timer wakeup accuracy without Hyper-V vCPU preemption |
| **P-PLAT-3** | `SLEEP_MS` delayed burst (`sleep=5ms`, `burn=15ms`) | `(4.0 ms, 40.0 ms)` | `n = 10` | Tests T02's bounded idle backoff (`<= 1.50 ms`) against delayed CPU bursts on bare metal |
| **P-PLAT-4** | T03 `IterativeHashQuantumTask` (`COOP_EARLY_STOP`) | `(4.0 ms, 25.0 ms)` & `(2.0 ms, 12.0 ms)` | `n = 10` | Tests whether eliminating `SIGKILL` via Mechanism B+C achieves `combined_cpu_ms <= B + 0.20 ms` with `effective_work_units > 0` on bare metal |

### Explicit Falsification Criteria

1. **H-PLAT-A (Teardown Floor Hypothesis)**: If native bare-metal `P-PLAT-1` STILL records `median(final_combined - trigger_combined) > 0.20 ms` (`T_kill > eps_cpu`), then the `FINAL_RESOURCE_CONTROL` failure under `H = 0.0` is proven to be a **CPython + asynchronous `SIGKILL` kernel teardown barrier**, NOT merely a WSL2 artifact.
2. **H-PLAT-B (Hypervisor Jitter Hypothesis)**: If native bare-metal `P-PLAT-1` eliminates the `polls=1` `+2.9 ms` trigger outlier (`max(trigger_combined - B_cpu) <= 0.20 ms` across `20/20`) while WSL2 exhibits it, then the trigger tail is attributable to WSL2/Hyper-V scheduling jitter rather than user-space polling math.
3. **Blocking Resolution**: Until an authorized native Linux host runs `P-PLAT-1..4`, T04 remains **`BLOCKED`** and no cross-platform claim is promoted.
