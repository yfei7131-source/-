# PROJECT Ω｜Gen-22-P01 (A01) — STATE

- **Window / Role**: `A01` — `M3 LM-EGBS` 最小可运行原型与定向反证
- **Round / Workflow**: `V3.2` 六窗口联合研发 ｜ `Gen-22-P01`（用户已批准，无需 Gemini 前置审核）
- **Branch**: `agy/v3-a01-mechanism`
- **Locked Baseline HEAD (`Gen-22-PRE01`)**: `eb46feccbac7dcef551060aa72bdd08a3b2da8d7`
- **Prior Study (Read-Only)**: `rounds/gen21-r3/mechanism/gen22_pre01/`（`SHA256SUMS` 100% 完好）
- **Exclusive Writable Directory**: `rounds/gen21-r3/mechanism/gen22_p01/`（历史文件及 `Ω-LPM-R2` 源码零修改）
- **Final Status**: **`PROTOTYPE_READY`**（附 `FB1` 极紧预算高风险预警与 `A02 v1.1 G4` 门禁前置阻塞声明）
- **Preregistered Dev Revisions Used**: **`1 / 1`**（`rev0` 与 `rev1` 原始数据全部留档，无后续修订额度）
- **Remote Push Status**: **`PUSH_PENDING_AUTH`**（WSL2 非交互 `GIT_TERMINAL_PROMPT=0 git push` 返回 exit `128` [SSL 超时 / 缺少远端认证]；完整本地 Commit 已保留于 `agy/v3-a01-mechanism`，未直推 `main`、未强推）

---

## 1. 原型核心实现与不变量验证结果

1. **最小可运行 `M3 LM-EGBS` 原型**（[egraph_sleep.py](./src/egraph_sleep.py)、[lm_egbs.py](./src/lm_egbs.py)、[arms_and_baselines.py](./src/arms_and_baselines.py)）：
   - **离线 E-Graph 知识压缩（Sleep）**：实现并查集 + Hashcons + 同余闭包 + 交换律感知匹配 + 完整仿射非冗余门禁（自动折叠 `add($0,$0)==mul(2,$0)` 并拒绝 `mul($0,3)`）+ 整数/模 $p$ 线性部分逆证自动合成；在 `wake_seed=2026`（`10/10` 解出）上仅耗 `898` 次离线评估操作（均摊至 79 题仅 `11.37` work units/ep），提炼出最小规范库 $\mathcal{L}_1 = \{\text{mul}(\$0,\$0)\}$ 与 $\mathcal{L}_2^{\text{ro}} = \{3 u_1 + u_2\}$。
   - **代价分桶基础搜索（Track 0 $\pi_0$）**：精确 `0.1 bit` 量化整数分桶，移除 `elem_cap=32` / `b_cap=8` 硬截断悬崖；纯基于数据签名的规范排序实现严格**变量置换不变性**；内置 `D1` 修复、精确 MDL 门禁（`>= 4.5 bits`）、碰撞变量不可辨识拒识与外部协作中断回调 `should_stop()`。
   - **双轨物理隔离与工作量加权 Levin 混合调度**：Track 0 与 Track L 持有完全隔离银行 $(\mathcal{B}_0, \mathcal{B}_{\mathcal{L}})$，结合分块让权（`ro_probe_chunk=4`）与工作量加权赤字轮转（`wL*(1-lam) < w0*lam`），确保即使注入 `100` 个对抗损坏宏（50 一元 + 50 RO 二元），Track 0 银行零污染且真实工作量比严格守住 $(1-\lambda)^{-1}$ 上界。
   - **完整预注册臂位接口**：实现 `A0_NoLib_R2`（只读封装）、`D_Omega_LPM_R2`（只读封装）、`A1_Bee_Pi0`、`M3_RO_Only`、`M3_Full_lam020`（$\lambda=0.20$）、`M3_Full_lam035`（$\lambda=0.35$）。

2. **确定性不变量与负向测试（`10 / 10 PASS`）**（[test_lm_egbs_invariants_and_falsification.py](./tests/test_lm_egbs_invariants_and_falsification.py) · [test_lm_egbs_invariants.log](./logs/test_lm_egbs_invariants.log)）：
   - `T01` E-Graph 等价饱和合并 `add(x,x)==mul(2,x)` 与 `add(add(x,x),add(x,y))==add(mul(3,x),y)`；
   - `T02` Wake Sleep 拒绝 `mul($0,3)`，准入 `sq($0)` 与 `3*u1+u2`；
   - `T03` Track 0 候选完整性求解 `k2_add2_v1` (`307` ops)、`k2_add3_v1` (`313` ops)、`k3_add3_v2` (`926` ops)、`k4_add3_v3` (`1732` ops)；
   - `T04` 变量置换不变性：`36 / 36` 跨排列测试（$k=2, 3, 5$，4 个臂位）状态、预测、操作数、工作量、哈希查找数与 MDL 零漂移；
   - `T05` / `T07` 碰撞列不可辨识、少样本、元数失配、随机噪声、低 MDL（`ABSTAIN_LOW_MDL_GAIN`）及 `should_stop()` 外部中断（`14 ticks`）全部正确拒识；
   - `T06` 严格单调递增量化代价搜索顺序 `[20, 25, 68, 73, 78, 116, 121]`；
   - `T08` 100 损坏宏下 `bank0` 零改动（`208 == 208`），实测工作比 `1.2580`（$\lambda=0.20$）与 `1.5525`（$\lambda=0.35$）；
   - `T09` RO-Macro-MITM 银行零二元宏写入（`ro_in_bank=0`），$k=5$ 仅 `56 / 63` ops（`A1` 在 `1800` ops 失败），`mod17` 仅 `34` ops；
   - `T10` 显式复现失败边界 `FB1`（`W=27738` 临界悬崖）、`FB2`（$k=5$ 非共享）、`FB3`（深层不可逆）。

3. **既有 Dev 集确定性操作数与工作量验证（`N = 79` 题，`0` 误答；严禁冒充真实 CPU 时间！）**（[COMPLEXITY_AND_FALSIFICATION.md](./COMPLEXITY_AND_FALSIFICATION.md) · [p01_dev_summary.json](./data/p01_dev_summary.json)）：
   - `op_budget = 1800` 总正确率：`A0 = 55.70%`、`A1 = 58.23%`、`M3_RO_Only = 70.89%`（`S1=100%`）、`D = 82.28%`、`M3_Full_lam020 = 83.54%`（净工作量较 `A1` 含均摊 Sleep 降 **`-28.87%`**）、`M3_Full_lam035 = 84.81%`（`S1=100%`，净工作量较 `A1` 降 **`-29.70%`**）。
   - `S3` 非共享负迁移与 100 损坏宏检查：`op_budget >= 600` 全程退化 **`0.0 pp`** 且损坏宏漂移 **`0.0 pp`**；等工作量 `W >= 40,000`（`lam020`）与 `W >= 80,000`（`lam035`）退化 **`0.0 pp`** 且损坏宏漂移 **`0.0 pp`**。
   - **高风险诚实披露（`FB1` 极紧预算悬崖）**：在极紧 `op_budget = 300`（`A0=50%`, `A1=25%`, `M3=0%`）与 `W = 25,000`（`A1=25%`, `M3_lam020=6.25%`, `M3_lam035=0%`）下，静态 $\lambda$ 与精确分桶先遍历 `C=116` 的开销导致显著退化；若未来真机 `2 ms` CPU 落入该区间，`M3` 将触发 `FP2` 硬淘汰。

---

## 2. 修订实验契约与科研隔离红线确认

- **修订后实验契约**：[NEXT_EXPERIMENT_P01.json](./NEXT_EXPERIMENT_P01.json) 明确声明 **`A02 v1.1` 尚未通过 `G4`**、**新运行时尚未验收**、**`Gen-22-P01` 操作数结果绝不冒充真实时间性能**。
- **全部红线零触碰**：未修改正式 `Ω-LPM-R2` 源码，未读取 `A03` 盲测标签，未调整 `2/4/8/12/20 ms` / `0.2 ms` / `2.5 pp` 原科研阈值，未执行正式盲测或大规模计时实验，未重新研究 Candidate E / M1 / M2，测试前均核查共享资源锁为 `IDLE`（零干扰 `A03`），未自动启动下一轮。
