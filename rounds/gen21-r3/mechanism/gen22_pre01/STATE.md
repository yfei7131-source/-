# PROJECT Ω｜Gen-22-PRE01 (A01) — STATE

- **Window / Role**: `A01` — 第一性原理新型智能计算机制预研
- **Round / Workflow**: `V3.1-PRE` ｜ `Gen-22-PRE01`（GPT 中央管理直接下发，用户已批准）
- **Branch**: `agy/v3-a01-mechanism`
- **Fixed Engineering Baselines**:
  - `main`: `ce279d2560811275d3dceede29020d95a53fccff`
  - `A01` (prior frozen Gen-21-R3 HEAD): `a0622302327d5a0b1a807554ff4d9e032c838bdd`
  - `A02` (metering baseline): `3af4d9027465843081bcf205e14ac95c87e32b86`
- **Exclusive Writable Path**: `rounds/gen21-r3/mechanism/gen22_pre01/`（历史 `rounds/gen21-r3/mechanism/` 其余文件及其他窗口文件 `0` 修改）
- **Final Status**: **`CANDIDATE_PROPOSED`**
- **Recommended Follow-Up Candidate (Sole)**: **`M3: LM-EGBS`**（双轨代价索引 Levin 混合底向上搜索 + 离线 E-Graph 抽象 + 只读部分逆宏 MITM）；独立候选 `M1 (EIBD)` 与 `M2 (CN-BUS)` 已在 T04 理论反证中淘汰
- **Remote Push Status**: **`PUSH_PENDING_AUTH`**（非交互 `GIT_TERMINAL_PROMPT=0 git push` 因缺少远端认证返回 exit `128`；完整本地 Commit 保留于 `agy/v3-a01-mechanism`，未执行 force push、未推送 `main`、未擅自合并）

---

## 1. 任务完成总览（T01–T04）

| 任务 | 核心产出与结论 | 交付文件 |
| :--- | :--- | :--- |
| **T01 继承与逻辑审计** | 严格区分四类根因（实现缺陷 / 组合搜索爆炸 / $m=6$ 小样本统计不可辨识 / 知识表示与共享银行学习机制局限）。发现并纠正两处既有定理实质性逻辑漏洞：(1) **Theorem 3** 独立零假设 $P=20$ 将 $k=2, m=6$ 相关线性子空间精确尾概率 $\text{Beta}(1, 3/2) = (1-r)^{3/2}$ 高估 `2.59×–3.27×`，且真实门控为 $\Delta R^2 \ge -0.12$；(2) **Theorem 4** 存在不等式方向倒置（候选数上界推不出保留槽位上界），以 $k=4$ 满秩非负布尔链（$N_{<7.3}=29$, `3` 槽存活）和 $m=6$ 互异行反例（$N_{<7.3}=23$, `9` 槽存活）直接推翻原「最大为 0」推论，并补全显式低碰撞假设。同时收紧 Defect D3、Prop 1、D1 与 R2 Theorem 1 量词边界。 | [RESEARCH.md](./RESEARCH.md) §1 · [verify_analytical_counterexamples.py](./scripts/verify_analytical_counterexamples.py) · [analytical_counterexamples_and_op_counts.json](./data/analytical_counterexamples_and_op_counts.json) |
| **T02 机制形式化** | 建立统一计算代价压缩不等式与有界负迁移约束；从学习、记忆、推理与计算资源耦合关系出发，完整形式化 3 个机制候选：`M1 (EIBD)`、`M2 (CN-BUS)`、`M3 (LM-EGBS)`（含数学对象、状态表示、学习/推理/更新规则、时间/空间/维护成本）。 | [RESEARCH.md](./RESEARCH.md) §2 |
| **T03 相关工作与新颖性核查** | 逐篇核验 **24 篇**真实论文（完整作者、年份、会议/期刊、DOI/arXiv），涵盖 DreamCoder、Stitch、babble、egg、Plotkin 反统一、TRANSIT、Escher、FlashMeta、Duet、Bee Search、Probe、DeepCoder、BUSTLE、CrossBeam、Wake-Sleep、MDL、MAML、Rice 算法选择、Russell-Wefald VOC、OOPS、LevinTS/PHS、LinUCB；给出严格三栏边界矩阵，明确声明 `M3` 为问题驱动型组合集成，不更名已有方法宣称原创。 | [PRIOR_ART.md](./PRIOR_ART.md) |
| **T04 定向理论反证与预注册** | 证伪 `Probe` 算术部分匹配（`0/6`）；淘汰独立 `M1`（`max` 产生 $2^6=64$ 逆证分支 + 在线 E-Graph 超微秒预算）与 `M2`（OOD 失校准 `+13.29 bits` 无界负迁移 + $m=6$ `mod`/`xor` 特征不可辨识 + CPU 评分延迟）；确定性验证 `M3` 的三大定理（`N3` `add(2,v1)`/`add(3,v1)`/$k=3$ 全求解、$k=5$ RO-Macro-MITM `>190×` 操作数折叠、`100` 污染宏下精确满足 $\lceil T_0^\star/(1-\lambda)\rceil$ 上界），并诚实披露 `M3` 的 `FB1–FB4` 失败边界（含 `FB1` 临界预算反例 `E_max=343`）及 `FP1–FP5` 预注册实验门禁。 | [RESEARCH.md](./RESEARCH.md) §3–§4 · [NEXT_EXPERIMENT.json](./NEXT_EXPERIMENT.json) |

---

## 2. 科研隔离与红线合规确认

- **排他锁检查**：运行轻量确定性脚本（单线程 `< 0.2 s`）前检查 `/tmp/omega_v3_shared/heavy_bench.holder` 为 `HOLDER=IDLE`（`LAST_HOLDER=A03`, `LAST_TASK=Gen-21-R3-IC01-D`），以 `PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 python3 -B` 执行，零进程干扰、零 `__pycache__` 污染。
- **全部红线零触碰**：
  - 未运行任何 CPU 性能基准、Monte Carlo 大规模采样或批量求解实验；
  - 未读取任何 `A03` 盲测标签或盲测结果；
  - 未修改 `Ω-LPM-R2` 正式生产源码与历史 `Gen-21-R3` 冻结文件（原 `rounds/gen21-r3/mechanism/SHA256SUMS` 与 `rounds/gen21-r2/SHA256SUMS` 100% 完好）；
  - 未重启 `Candidate E`，未消耗正式整改额度；
  - 未改变 `G1–G4` 门禁或原 `2/4/8/12/20 ms` 预算协议（`Ω-LPM-R2` 维持 `NOT FROZEN`，`Ω-H` 维持 `H01 HOLD`）；
  - 未宣称优于 Transformer；
  - 未启动正式 `Gen-22`、未进入盲测、未自动开启下一轮。

---

## 3. 停止状态声明

`A01` 已在完成候选机制比较、相关工作核查、定向理论反证及预注册方案输出后立即停止，等待中央管理审核。最终状态锁定为 **`CANDIDATE_PROPOSED`**（仅推荐 `M3: LM-EGBS`）。
