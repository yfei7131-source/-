# PROJECT Ω｜Gen-22-PRE01 (A01) — 新型智能计算机制第一性原理预研报告

- **执行窗口**: `A01`（机制理论与算法预研）
- **基线锁定**: `main = ce279d2560811275d3dceede29020d95a53fccff` ｜ `A01 = a0622302327d5a0b1a807554ff4d9e032c838bdd` ｜ `A02 = 3af4d9027465843081bcf205e14ac95c87e32b86`
- **科研隔离状态**: 本文件所有结论均由解析推导、确定性代数反例及精确操作数计数（[verify_analytical_counterexamples.py](./scripts/verify_analytical_counterexamples.py) -> [analytical_counterexamples_and_op_counts.json](./data/analytical_counterexamples_and_op_counts.json)）得出。**零 CPU 性能基准、零 Monte Carlo 大规模采样、零批量求解实验、零修改 `Ω-LPM-R2` 生产代码、零读取 `A03` 盲测标签。**
- **最终结论**: **`CANDIDATE_PROPOSED`** —— 淘汰独立候选 `M1` 与 `M2`，仅推荐单一组合机制候选 **`M3: LM-EGBS`（双轨代价索引 Levin 混合底向上搜索 + 离线 E-Graph 抽象 + 只读部分逆宏 MITM）** 进入未来等实际成本预注册验证（见 [NEXT_EXPERIMENT.json](./NEXT_EXPERIMENT.json)）。不启动正式 Gen-22，不宣称优于 Transformer。

---

## 1. T01：继承已有研究与实质性逻辑审计

### 1.1 历史实证基线继承（`Gen-21-R3 / A01` 只读继承）

本预研直接继承 `a0622302327d5a0b1a807554ff4d9e032c838bdd` 冻结的 `rounds/gen21-r3/mechanism/` 原始数据与推导，不重跑既有完整实验：

- **代价缩放经验律**（`data/r2_stage_and_cost_law.json`）：新签名注册单步耗时 $\tau_{\text{new}}(M_{\text{mod}}) \approx 3.8 + 1.15\,M_{\text{mod}}\,\mu\text{s}$（`3.725 -> 8.414 µs`），较规范去重命中（$\tau_{\text{dup}} = 0.390\,\mu\text{s}$）慢 `9.6×–21.6×`。
- **Candidate E 三版反证结论**（`data/candidate_e_falsification_dev_results.csv`）：`E_init`、`E_rev1`、`E_rev2` 在 dev `S1`（$k=4,5$）提速显著（`8/12 -> 12/12`），但均在非共享 `S3` 退化（`E_rev2` 在 `20 ms` 仅 `5/16` vs `A/D 8/16`），已正式撤回（`WITHDRAWN_FALSIFIED_IN_DEV_2_OF_2`）。本轮**不重启 Candidate E**，不微调其搜索顺序或预算参数。

### 1.2 四类根因严格区分（Taxonomy of Failure Modes）

对 `Ω-LPM-R2`（`Model D`）和 `Candidate E` 中暴露的全部失效现象，必须严格区分为以下四个正交维度，避免将工程缺陷误诊为第一性原理障碍，或用启发式补丁掩盖表示/统计局限：

| 类别 | 具体问题（继承自 `Gen-21-R3`） | 物理/数学根源 | 能否仅靠局部补丁彻底解决？ |
| :--- | :--- | :--- | :--- |
| **1. 算法实现缺陷** | `D1`（`omega_lpm_r2.py:1135` `if solutions: break` 误截断 `13/36` `N3`、`17/45` `B2`）；`D2`（`_stratified_frontier` 保留未压缩过期代价且 `f_e + f_m` 尾追加）；`D4a`（VOC 未中心化扫描 `elem_bank` 致 `0.18–0.45 ms` 尖峰）；`D4c`（`checked >= 6` 导致 $k \ge 4$ 变量位置偏置）；`D4e`（Depth-3 无条件执行在 `N3` 泄漏 `1.05 ms/ep`） | 编码逻辑与原定理假设不一致，或在固定数据结构上叠加补丁 | **是**（纯实现修复即可消除），但修复 `D1–D4` **不能**解决下方第 2–4 类结构性问题 |
| **2. 搜索空间组合爆炸** | 固定截断 `elem_cap = 32` 引发 Theorem 4 维度坍塌（$k \ge 4$ 无碰撞时 `(var, const)` 归零）；`b_cap = 8` 导致一元宏槽位随 $k$ 坍缩（`D3`）；Depth-2 笛卡尔积以 $\Theta(W^2)$ 膨胀，而有限预算 $B \in \{2, 4, 8, 12\}\,\text{ms}$ 下单次新签名需 `3.7–8.4 µs`（最多仅能执行 `~240–3,200` 次新注册）；高元数 $k \ge 5$ 纯基础 Depth-2 仍按 $\Theta(k^3)$ 增长 | 有限计算预算下组合树宽度的指数/多项式增长与硬截断悬崖 | **部分可缓解**（通过精确代价分桶 + 只读逆映射折叠可消除截断悬崖与共享任务指数深度，但不能消除任意深非共享目标的组合下界） |
| **3. 小样本统计不可辨识问题** | $m = 6$ 观测样本下：`B7`/`H6` 类同余/多项式存在多解等价；VOC 探针相关性与负阈值 $\Delta R^2 \ge -0.12$ 引发高假阳性（`N3` 上 `15/36`）；`mod` 与 `xor` 在 $m=6$ 上具有相同的值域、非单调性与满阶非零差分（见 §3.2） | 自由度 $m - 1 = 5$ 下的信息论与统计辨识下界（无法从 6 个整点区分高自由度函数族） | **否**（不可通过更换单点打分函数或探针阈值消除；机制设计必须**不依赖**小样本高精度任务分类器） |
| **4. 知识表示与学习机制的结构性局限** | 仅支持固定 arity-1/arity-2 语法子树压缩（反统一盲于 `x+x == 2*x`、`LIB_0($0)=2*$0` 与基础原语冗余）；无法表达多参数可变元（variadic/fold）及代数等价类；最致命的是**将学到的宏直接注入共享底向上搜索库 $\mathcal{B}$**，使每个不适用宏都以二次方 $\Theta((W+\Delta W)^2)$ 污染所有下游任务的搜索空间 | 知识表示缺乏语义等价规范化与参数抽象；推理机制缺乏「学习库」与「基础搜索」的资源隔离 | **必须通过新型智能计算机制解决**（本轮 T02 的核心目标） |

---

### 1.3 既有数学定理的实质性逻辑审计与纠偏

经逐条核查 `rounds/gen21-r3/mechanism/MATH_MECHANISM_AND_FALSIFICATIONS.md` 的假设、量词与推导链，发现以下**两处实质性逻辑漏洞**及**四处量词/适用范围收紧项**，现予以严格纠正：

#### 实质性纠偏 1：Theorem 3（独立零假设探针 vs. 实际相关确定性探针及 $\Delta R^2$ 门控差异）

- **原定理问题**：原 Theorem 3 证明假设 $P$ 个探针下的 $R^2_p \stackrel{\text{i.i.d.}}{\sim} \text{Beta}(1/2, (m-2)/2)$，并用乘积尾概率 $1 - (1 - S(r))^P$ 给出 $m = 6, P = 12\text{–}20$ 时高达 `77.3%–91.5%`（$r=0.50$）和 `37.1%–53.8%`（$r=0.70$）的假阳性概率。该推导存在**三处实质性假设违背**：
  1. **相关探针坍缩至低维子空间**：实际输入 $\mathbf{X} \in \mathbb{Z}^{m \times k}$ 固定，$P$ 个候选探针（`2v_i`, `3v_i+v_j`, `v_i^2`, ...）并非彼此独立的球对称随机向量，而是同一 $k$ 个输入列的确定性函数。特别地，对于落在列空间 $\text{span}(\mathbf{1}, v_0, \dots, v_{k-1})$ 内的**任意多**线性探针（哪怕 $P = \infty$！），在球对称零假设 $\mathbf{y} \perp \mathbf{X}$ 下，其最大 $R^2$ 被普通最小二乘（OLS）多重决定系数严格上界控制：
     $$\sup_{\mathbf{u} \in \text{span}(\mathbf{1}, v_0, \dots, v_{k-1})} R^2(\mathbf{u}, \mathbf{y}) \sim \text{Beta}\!\left(\frac{d}{2},\, \frac{m - 1 - d}{2}\right), \quad d = \text{rank}([\mathbf{1}, \mathbf{X}]) - 1 \le \min(k, m - 1).$$
     在 $k = 2, m = 6$（$d = 2$）时，$\text{Beta}(1, 3/2)$ 的精确尾概率为 $P(\sup R^2 \ge r) = (1 - r)^{3/2}$。由 [analytical_counterexamples_and_op_counts.json](./data/analytical_counterexamples_and_op_counts.json) 验证：

     | 阈值 $r$ | 单探针 $\text{Beta}(1/2, 2)$ | 原文 i.i.d. $P=12$（高估） | 原文 i.i.d. $P=20$（高估） | 精确 $d=2$ 线性子空间上确界 $\text{Beta}(1, 3/2)$ | i.i.d. $P=20$ 高估倍数 |
     | :---: | :---: | :---: | :---: | :---: | :---: |
     | `0.50` | `0.116117` | `0.772626` | `0.915297` | **`0.353553`** | **`2.589×`** |
     | `0.70` | `0.037841` | `0.370548` | `0.537686` | **`0.164317`** | **`3.272×`** |
     | `0.80` | `0.016130` | `0.177280` | `0.277640` | **`0.089443`** | **`3.104×`** |

     若加入非线性探针（如 $v_i^2$），有效子空间维度升至 $d_{\text{eff}} = \min(d_{\text{poly}}, m-1)$（但绝不超过 $m-1 = 5$），其真实零假设尾概率由 $\text{Beta}(d_{\text{eff}}/2, (m-1-d_{\text{eff}})/2)$ 控制，而非 i.i.d. 指数放大 $1 - (1 - S(r))^P$。
  2. **离散确定性函数违背球对称独立零假设**：目标 $y_i = f(\mathbf{x}_i)$（如 `xor`/`max`）是 $\mathbf{x}_i$ 的确定性非线性函数，与线性/二次探针存在非零正相关性，而非独立噪声。
  3. **统计量不匹配（$\Delta R^2$ 差值门控而非边际 $\max R^2$）**：`Model D` 实际判据为 $\Delta R^2 = \max_{p \in \mathcal{P}_{\text{lib}}} R^2_p - \max_{e \in \mathcal{E}_1} R^2_e \ge -0.12$。实测 `N3` 的 `15/36` 假阳性主要由四者叠加引起：(i) 负阈值 `-0.12`（即使库探针比基础表达式更差 0.12 仍放行）；(ii) Proposition 1 的 `LIB_0($0)=2*$0` 仿射不变性导致 $\Delta R^2 \ge 0$ 恒成立；(iii) 无条件 `mod_regime` 覆盖（占 `6/36`）；(iv) 真实非线性目标与二次探针在 $m=6$ 下的确定性伪相关。
- **纠偏后的严格陈述（Theorem 3-Revised）**：在 $m$ 个样本上，对张成 $d_{\text{eff}} < m - 1$ 维中心化子空间的任意相关探针集合 $\mathcal{P}$，球对称独立零假设下 $\max_{p \in \mathcal{P}} R^2_p$ 被 $\text{Beta}(d_{\text{eff}}/2, (m-1-d_{\text{eff}})/2)$ 随机占优；原 i.i.d. 公式仅是完全正交/独立探针的宽松上界，**不可**直接等同于相关探针的精确假阳性率。尽管如此，即使在 $d=2, m=6$ 下 $P(\sup R^2 \ge 0.50) = 35.36\%$ 依然过高（且在非零相关性 + `-0.12` 容忍下进一步恶化），因此「小样本 $m=6$ 相关性探针无法作为低误报硬门控」的定性机制结论仍然成立，但必须基于子空间自由度与 $\Delta R^2$ 结构而非 i.i.d. 乘积。

#### 实质性纠偏 2：Theorem 4（不等式方向逻辑倒置：候选数上界推不出保留数上界！）

- **原定理实质性逻辑错误**：原 Theorem 4 证明写到：
  > "$N_{<7.3}(k) \le 3k^2 + 3$. Consequently, the maximum number of `(var, const)` signatures surviving into `elem_bank[:32]` is $\max(0, 29 - 3k^2)$."
  
  **这是一个典型的不等式方向倒置（Logical Direction Inversion）！** 令 `elem_cap = 32` 下实际保留的 `cost = 7.3` `(var, const)` 槽位数为 $\text{Slots}_{=7.3}(k) = \max(0, 32 - N_{<7.3}(k))$。因为 $\text{Slots}_{=7.3}(k)$ 关于 $N_{<7.3}(k)$ **单调递减**：
  - 已知上界 $N_{<7.3}(k) \le 3k^2 + 3$，只能推出**下界**：$\text{Slots}_{=7.3}(k) \ge \max(0, 29 - 3k^2)$（对 $k \ge 4$ 仅为平凡下界 $\ge 0$）！
  - **绝对推不出**「最大保留数 = $\max(0, 29 - 3k^2)$」或「$k \ge 4$ 必然归零」！事实上，既有原始数据 `data/theorem4_arity_retention_and_ties.csv` 第 5 行在 $k=4$ 时已出现 `entries_cost_lt_7_3 = 50 < 51`（存在 1 次碰撞）。
- **构造性反例验证**（[verify_analytical_counterexamples.py](./scripts/verify_analytical_counterexamples.py)）：我们在 $k = 4$ 构造了两个严格非退化反例，直接推翻原「最大值 = 0」的论断：
  1. **反例 A（满列秩 4 非负布尔链，$m = 5$ 行全互异，4 列线性无关且允许 `xor`）**：输入行取 $(0,0,0,0), (0,0,0,1), (0,0,1,1), (0,1,1,1), (1,1,1,1)$。因 $0 \le v_0 \le v_1 \le v_2 \le v_3 \le 1$，`mul`、`max` 全部碰撞回原子变量，`xor` 碰撞至 `sub`，结果 $N_{<7.3}^{\text{actual}}(4) = 29 < 32$，**实际有 `3` 个 `(var, const)` 签名**（`add(1, v0)`, `sub(v0, 1)`, `xor(1, v0)`）存活进入 `Top_32`！
  2. **反例 B（$m = 6$ 行全互异负整数列）**：输入行取 $(-t, -2t, -3t, -4t)$（$t = 0,\dots,5$），禁用 `xor` 且线性碰撞，结果 $N_{<7.3}^{\text{actual}}(4) = 23 < 32$，**实际有 `9` 个 `(var, const)` 签名**存活进入 `Top_32`！
- **纠偏后的严格陈述（Theorem 4-Revised）**：令 $C_{\text{coll}}(\mathbf{X}) \ge 0$ 为所有 `cost < 7.3` 候选在样本矩阵 $\mathbf{X}$ 上的签名碰撞数，则精确恒等式为：
  $$N_{<7.3}^{\text{actual}}(k, \mathbf{X}) = 3k^2 + 3 - \mathbb{I}[\exists x_{ij} < 0]\binom{k}{2} - C_{\text{coll}}(\mathbf{X}), \qquad \text{Slots}_{=7.3}(k, \mathbf{X}) = \max\!\left(0,\, 32 - N_{<7.3}^{\text{actual}}(k, \mathbf{X})\right).$$
  **推论（需显式低碰撞假设）**：**当且仅当**输入矩阵 $\mathbf{X}$ 满足低碰撞下界 $C_{\text{coll}}(\mathbf{X}) + \mathbb{I}[\exists x_{ij} < 0]\binom{k}{2} \le 3k^2 - 29$（例如所有 $k$ 个输入列在一般位置 / 通用整数采样下 $C_{\text{coll}} \approx 0$ 且非负），才有 $N_{<7.3}^{\text{actual}}(k, \mathbf{X}) \ge 32$ 且 `(var, const)` 在 $k \ge 4$ 时完全淘汰。这一修补使 Theorem 4 逻辑完全闭环，同时解释了为何通用整数基准（`N1`/`H2`）确实发生 $k \ge 4$ 淘汰。

#### 其余四处量词与适用范围收紧

1. **Defect D3 公式适用条件**：`U_admitted = min(2k, max(0, 5 - k))` 仅在以下三个显式前提下成立：(i) 库中恰好含 $L_1 = 2$ 个一元宏且其提升代价 $< 4.8$；(ii) $k$ 个变量与 3 个常数签名两两互异（$A_0^{\text{eff}} = k + 3$）；(iii) 一元宏提升与已有原子零碰撞。反例已验证（`t01_defect_d3_collision_counterexample`）：在 $k=2$ 且 $v_0 \in \{0,1\}, v_1 = 2 v_0$ 时，`sq(v0) = v0`、`2*v0 = v1` 发生碰撞，实际新颖一元提升仅 `2 < 3`。
2. **Proposition 1（`LIB_0` 仿射不变性）边界条件**：需要 $v_i$ 与 $\mathbf{y}$ 均非常数向量，且 $2 v_i$ 未触发 `|val| > 1e8` 溢出截断；同时 $e^* \in \mathcal{E}_0$ 是 $\Delta R^2(\text{LIB\_0}) \ge 0$ 的**充分**条件而非唯一途径（线性组合亦可满足）。
3. **Defect D1 作用域**：`omega_lpm_r2.py:1135` 的 `if solutions: break` 仅存在于 `Model D` 的扩展分支，`Model A/B/C` 不受该行影响。
4. **R2 Theorem 1 渐近性边界**：原 R2 Theorem 1（搜索空间包含性 $\mathcal{S}_D \supseteq \mathcal{S}_A$）是**渐近预算 $B \to \infty$ 下的可达性不变量**，**不能**推出有限预算 $B \in \{2, 4, 8, 12\}\,\text{ms}$ 下的求解率占优；恰恰相反，将共享前沿从 $W=32$ 膨胀至 $W=38$ 会增加 `+41.5%` Depth-2 操作数，使有限预算内实际可达集严格收缩。

---

## 2. T02：新型智能计算机制的第一性原理形式化

### 2.1 统一形式化问题与核心权衡不等式

给定归纳程序合成 / 符号推理任务流 $\mathcal{T} = (\mathcal{D}_1, \dots, \mathcal{D}_N)$，每个任务由有限观测 $\mathcal{D} = \{(\mathbf{x}_i, y_i)\}_{i=1}^m$（$\mathbf{x}_i \in \mathbb{Z}^k, y_i \in \mathbb{Z}$）和严格实际计算预算 $B > 0$（以原子操作数或实测 CPU 时间度量）定义。系统拥有基础语言原语集 $\mathcal{P}_0$、可演化知识状态 $\mathcal{K}_t$（含记忆库与路由策略），以及推理算子 $\mathcal{I}(\mathcal{D}; \mathcal{K}_t, B) \to p \cup \{\bot\}$。

围绕三个核心第一性原理问题，系统实现**跨任务净正向智能加速**的必要条件由**计算代价压缩不等式（Computational-Cost Compression Inequality）**给出：

$$\underbrace{\frac{1}{N} C_{\text{learn}}(\mathcal{T})}_{\text{均摊抽象与维护代价}} + \mathbb{E}_{\mathcal{D}}\!\Big[\underbrace{C_{\text{ret}}(\mathcal{D}, \mathcal{K})}_{\text{检索/路由开销}} + \underbrace{T_{\text{solve}}(\mathcal{D}; \mathcal{K})}_{\text{含知识求解开销}}\Big] < \mathbb{E}_{\mathcal{D}}\!\Big[\underbrace{T_{\text{solve}}(\mathcal{D}; \varnothing)}_{\text{纯基础无知识开销}}\Big]$$

同时满足**非退化安全约束（Bounded Negative-Transfer Constraint）**：对任意与当前知识 $\mathcal{K}$ 无关的新分布任务 $\mathcal{D}_{\text{ood}}$，

$$\forall \mathcal{D}_{\text{ood}}, \quad T_{\text{solve}}(\mathcal{D}_{\text{ood}}; \mathcal{K}) \le \gamma \cdot T_{\text{solve}}(\mathcal{D}_{\text{ood}}; \varnothing) + c_0,$$

其中 $\gamma > 1$ 为**与知识库规模 $|\mathcal{K}|$ 无关的常数因子**（最好 $\gamma \approx 1.25\text{–}1.50$），且 $c_0 \ll B$。

**为什么共享库底向上注入（`Model D` 与 `Candidate E`）必然违背上述两条不等式？**
设基础搜索前沿宽度为 $W$，向共享银行注入 $\Delta W$ 个宏签名：
- **正向深度折叠收益**：当宏将目标有效深度从 $d$ 折叠至 $d - \Delta d$ 时，搜索量缩减 $\text{Gain}_{\text{pos}} \approx \Theta(W^{\Delta d})$（指数级）。
- **负向分支膨胀惩罚**：在二元组合层，前沿扩展开销增长 $\text{Inflation}_{\text{neg}} = \frac{(W + \Delta W)^2}{W^2} \approx 1 + \frac{2\Delta W}{W} + \frac{\Delta W^2}{W^2}$；一旦叠加硬截断 $W_{\max} = 32$，注入的 $\Delta W$ 个宏直接**驱逐**基础原语，导致非共享任务的 $\gamma = \infty$（永久不可达，而非常数倍变慢！）。

由此得出三个核心问题的第一性原理答案：
1. **Q1（如何从有限经验获得跨任务可迁移抽象）**：抽象必须作用在**语义等价类（E-Graph）**而非原始语法树（AST）上，以消除 `x+x` 与 `2*x`、`LIB_0` 等冗余重复，同时用**参数抽象（反统一 / arity-polymorphic fold）**替代固定元数硬编码，并以 **MDL 净压缩增益**（涵盖库编码长度与下游描述长度缩减）作为离线 Sleep 准入门槛。
2. **Q2（如何使搜索空间缩减超过学习+检索+调用成本）**：
   - 将高成本 E-Graph 压缩与库重构严格置于**离线 Sleep 阶段**（在线检索开销 $C_{\text{ret}} = O(1)$ 哈希查找，消除在线 VOC 扫描尖峰）；
   - 在线推理使用**精确代价分桶底向上搜索（Bee Search 原理）**彻底消除硬截断悬崖（`elem_cap = 32`, `b_cap = 8`）；
   - 对可逆或部分可逆的二元/多参宏采用**只读逆证宏双向查表（Read-Only Partial-Inverse Macro-MITM）**，将二元宏从 $O(W^2)$ 银行膨胀折叠为 $O(W)$ 哈希查询，实现**零银行污染**。
3. **Q3（如何在新任务上判断适用性，减少负迁移且不损基础求解能力）**：
   - 由 T01（Theorem 3-Revised 与 `mod`/`xor` 不可辨识性）可知，在 $m = 6$ 小样本下不存在零误报的静态先验分类器；
   - 因此，适用性判断必须从「事前猜测式硬门控（事前押注开/关库）」转向**「在线计算资源分配（双轨独立银行 + 防御性 Levin 混合调度）」**：纯基础轨 $\pi_0$ 与知识增强轨 $\pi_{\mathcal{L}}$ 拥有**严格隔离的签名银行** $(\mathcal{B}_0, \mathcal{B}_{\mathcal{L}})$，通过确定性步长交错以权重 $(1 - \lambda, \lambda)$ 共享算力，并以**已求解验证**（精确拟合 + MDL 校验）作为唯一终止判据。由此严格保证 $\gamma = \frac{1}{1-\lambda}$ 与知识库大小 $|\mathcal{L}|$ 完全无关！

---

### 2.2 三个新型智能计算机制候选的形式化定义

不预设 Transformer、程序合成、神经网络或符号计算路线必须保留或必须淘汰，从学习、记忆、推理与计算资源的耦合关系出发，提出以下三个代表不同计算范式的机制候选：

#### 候选 M1：`EIBD`（等价类抽象 + 逆证双向演绎，Equivalence-Class Abstraction + Inverse-Witness Bidirectional Deduction）

- **范式定位**：纯符号双向演绎 + 语义等价类重写（结合 `egg`/`babble` E-Graph 与 `FlashMeta`/`Duet` 逆证函数）。
- **数学对象与状态表示**：
  - 知识记忆 $\mathcal{K} = (\mathcal{L}_{\text{eq}}, \mathcal{W}^{-1})$：$\mathcal{L}_{\text{eq}}$ 为经 E-Graph 饱和压缩得到的抽象库；$\mathcal{W}^{-1}$ 为每个基础算子与库宏 $g(\cdot)$ 关联的**逆证函数（witness function）**集合 $w_g^{(j)}(y, u_{-j}) \subseteq \mathbb{Z}^m$，给定目标输出签名 $y$ 及其他参数 $u_{-j}$ 返回第 $j$ 个参数的合法逆像集。
  - 推理状态 $\mathcal{S} = (\mathcal{G}_{\text{eq}}, \mathcal{Q}_{\text{goal}})$：在线 E-Graph $\mathcal{G}_{\text{eq}}$（表示所有已枚举语义等价类）与顶向下子目标队列 $\mathcal{Q}_{\text{goal}}$。
- **学习、推理与更新规则**：
  - *学习（Sleep）*：将历史已解程序注入 E-Graph，在代数恒等式 $\mathcal{R}$（交换律、结合律、分配律、`x+x=2*x`）下执行等价饱和，抽取最大化 MDL 压缩比 $\Delta L_{\text{MDL}}(\mathcal{G}, m) > \tau$ 的公共抽象模式写入 $\mathcal{L}_{\text{eq}}$，并自动符号求导/合成其逆证函数 $w_m^{-1}$。
  - *推理（Wake）*：交替执行 (a) 底向上在 $\mathcal{G}_{\text{eq}}$ 上按代价扩展等价类并做同余闭包（congruence closure）；(b) 顶向下从 $y$ 出发应用 $\mathcal{W}^{-1}$ 分解子目标，直至与 $\mathcal{G}_{\text{eq}}$ 交汇（Meet-in-the-Middle）。
  - *更新*：仅当新宏满足跨 $\ge 2$ 任务压缩收益且逆证分支因子有界时入库。
- **时间、空间与维护成本**：
  - 离线学习：$O(|\mathcal{G}_{\text{hist}}|\log|\mathcal{G}_{\text{hist}}| \cdot |\mathcal{R}|)$（受 e-node 上限约束）。
  - 在线推理：每步同余闭包均摊 $O(\alpha(V)\log V)$（实际常数系数大，涉及哈希表重建与并查集）；顶向下分解在不可逆算子（如 `max`、`mul`）上产生分支因子 $b_{\text{inv}}$，深度 $d$ 耗时 $O(b_{\text{inv}}^{d})$。
  - 空间：$O(|\mathcal{G}_{\text{eq}}| + |\mathcal{Q}_{\text{goal}}|)$。

#### 候选 M2：`CN-BUS`（上下文神经引导底向上搜索，Contextual Neural-Guided Bottom-Up Search）

- **范式定位**：神经-符号混合机制（`DeepCoder`/`BUSTLE`/`CrossBeam` + Wake-Sleep 神经识别模型路线）。
- **数学对象与状态表示**：
  - 知识记忆 $\mathcal{K} = (\mathcal{L}, \theta_\phi)$：符号库 $\mathcal{L}$ 与参数化神经打分/先验网络 $q_\phi(a \mid \psi(\mathcal{D}), h_e)$，其中 $\psi(\mathcal{D}) \in \mathbb{R}^{d_c}$ 为任务 I/O 特征嵌入（值域、单调性、有限差分、模余数分布或置换不变 DeepSets/小型 Transformer 编码器），$h_e$ 为子表达式特征。
  - 推理状态 $\mathcal{S} = (\mathcal{B}, \mathcal{H}_{\text{prio}})$：签名银行 $\mathcal{B}$ 与按条件负对数概率代价 $c_\phi(e) = -\log_2 q_\phi(e \mid \psi(\mathcal{D}))$ 排序的优先队列 $\mathcal{H}_{\text{prio}}$。
- **学习、推理与更新规则**：
  - *学习（Wake-Sleep / Dream）*：Sleep-抽象阶段扩充 $\mathcal{L}$；Sleep-梦境阶段从先验 $p(e \mid \mathcal{L})$ 采样合成 $(e_{\text{dream}}, \mathcal{D}_{\text{dream}})$，通过交叉熵最大化 $\max_\phi \mathbb{E}[\log q_\phi(e \mid \psi(\mathcal{D}))]$ 训练识别模型 $q_\phi$。
  - *推理（Wake）*：首先单次前向计算 $\psi(\mathcal{D})$ 和算子/宏条件分布 $q_\phi(\cdot \mid \psi(\mathcal{D}))$，然后以 $c_\phi$ 作为权重运行最佳优先（或加权代价分桶）底向上搜索。
  - *更新*：通过经验回放池增量微调 $\phi$，防止旧任务灾难性遗忘。
- **时间、空间与维护成本**：
  - 离线学习：$O(N_{\text{dream}} \cdot C_{\text{fwd+bwd}}(\phi))$。
  - 在线推理：单次任务编码 $C_{\text{enc}}(\phi)$ + 每候选签名评分 $C_{\text{score}}(\phi)$ + 优先队列操作 $O(\log |\mathcal{H}|)$。
  - 空间：$O(|\phi| + |\mathcal{B}|)$，持续维护需回放缓冲与 OOD 校准监控。

#### 候选 M3：`LM-EGBS`（双轨代价索引 Levin 混合底向上搜索 + 离线 E-Graph 抽象 + 只读部分逆宏 MITM）

- **范式定位**：资源受限元推理（`LevinTS` / 防御性组合调度） + 精确代价分桶枚举（`Bee Search`） + 离线语义等价抽象（`Stitch`/`babble`） + 局部只读逆证（借鉴 `M1` 可行子结构）。
- **数学对象与状态表示**：
  - 知识记忆 $\mathcal{K} = (\mathcal{L}_1, \mathcal{L}_2^{\text{ro}}, \mathcal{L}_{\text{var}}, \pi_{\text{prior}})$：
    1. $\mathcal{L}_1$：经离线 E-Graph 等价去冗余的**规范一元宏**（如 `$0^2`，显式排除与基础算子线性/仿射等价的 `2*$0`）；
    2. $\mathcal{L}_2^{\text{ro}}$：**只读部分可逆二元宏**及其解析逆证对 $(g(u_1, u_2), w_g^{(1)}, w_g^{(2)})$（如 `3*u1 + u2` 及其整数/模 $p$ 精确逆 $u_2 = y - 3 u_1$, $u_1 = (y - u_2)/3$）；**永不向搜索银行写入二元宏签名**；
    3. $\mathcal{L}_{\text{var}}$：受控**可变元归约模式**（如 `sum_k`, `dot_const`），用于解决高元数多参数组合泛化；
    4. $\pi_{\text{prior}}$：基于历史频率的正则化离散先验（平滑后下界有正保证）。
  - 推理状态（**严格双轨银行隔离**）：
    $$\mathcal{S} = \Big(\underbrace{(\mathcal{B}_0, \{Q_0[c]\}_{c \ge 0}, \mathcal{M}_0)}_{\text{Track 0：纯基础完整轨道 } \pi_0},\; \underbrace{(\mathcal{B}_{\mathcal{L}}, \{Q_{\mathcal{L}}[c]\}_{c \ge 0}, \mathcal{M}_{\mathcal{L}})}_{\text{Track L：知识加速轨道 } \pi_{\mathcal{L}}},\; \text{clk}\Big),$$
    其中 $Q_0[c], Q_{\mathcal{L}}[c]$ 为按量化整数代价 $c \in \mathbb{N}$ 精确分桶的签名表（**无硬性 `elem_cap = 32` 或 `b_cap = 8` 截断**），$\mathcal{M}_0, \mathcal{M}_{\mathcal{L}}$ 为按需触发的模 $p$ 哈希表。
- **学习、推理与更新规则**：
  - *离线学习（Sleep）*：对已解程序集合执行离线 E-Graph 等价饱和与 `Stitch` 式顶向下压缩，以**严格双门禁**接纳新宏：(a) $\Delta L_{\text{MDL}} > \tau_{\text{mdl}}$ 且在 $\ge 2$ 个独立任务族出现；(b) **语义非冗余检查**：拒绝与已有原语仿射等价的宏（自动消除 `LIB_0($0)=2*$0`）；(c) **操作数收益检验**：仅当二元宏存在 $O(1)$ 部分逆证（进入 $\mathcal{L}_2^{\text{ro}}$）或一元宏位于 $\mathcal{B}_{\mathcal{L}}$ 独立轨道时入库。
  - *在线推理（Wake — 确定性交错 Levin 混合调度）*：给定防御性混合比例 $\lambda \in (0, 0.5)$（例如 $\lambda = 0.25$，即精确 Bresenham / 步长调度：每 4 步微操作中 3 步分配给 Track 0，1 步分配给 Track L）：
    - **Track 0（$\pi_0$）**：纯基础原语精确代价分桶枚举（Bee Search：`target_c = c_1 + c_2 + c_{\text{op}}`），配合标准基础 MITM（`add`, `sub`, `xor`, 按需 `mod`）；**绝不读取 $\mathcal{K}$，绝不受任何库宏污染**。
    - **Track L（$\pi_{\mathcal{L}}$）**：以独立银行 $\mathcal{B}_{\mathcal{L}}$ 运行代价分桶枚举，允许 $\mathcal{L}_1$ 一元提升与 $\mathcal{L}_{\text{var}}$ 可变元模式；每次新签名 $s$ 写入 $\mathcal{B}_{\mathcal{L}}$ 时，执行 $O(|\mathcal{L}_2^{\text{ro}}|)$ 次**只读部分逆宏 MITM 哈希查表**（同时覆盖整数域与模 $p$ 域），将二元宏的二次膨胀降维至线性查表。
    - **唯一终止条件**：任一轨道找到零误差解且通过精确 MDL 门禁（`solved_ok()`）即刻返回，彻底放弃脆弱的小样本 $R^2$ 事前硬门控。
  - *更新*：仅在任务以低于阈值 MDL 求解后将规范程序记入历史缓冲，待离线 Sleep 周期批处理；知识维护开销完全从在线 Wake 路径剥离。
- **时间、空间与维护成本**：
  - 离线学习：$O(|\mathcal{G}_{\text{hist}}|\log|\mathcal{G}_{\text{hist}}|)$，每轮 Sleep 摊销至 $N$ 个任务（不在 $2\text{–}20\,\text{ms}$ 在线关键路径内）。
  - 在线检索成本：$C_{\text{ret}} = O(|\mathcal{L}_2^{\text{ro}}|)$ 次整数元组哈希查表（当 $|\mathcal{L}_2^{\text{ro}}| \le 4$ 时为 $O(1)$，零前置扫描尖峰）。
  - 在线单步推理：精确分桶按代价单调枚举，**零堆排序开销（$O(1)$ 入桶/遍历）**；Track 0 与 Track L 严格线性操作数配额。
  - 空间：$O(|\mathcal{B}_0| + |\mathcal{B}_{\mathcal{L}}|)$（由于预算 $B \le 20\,\text{ms}$ 下两轨总唯一签名数合计 $< 6,000$，内存占用 $< 2\,\text{MB}$）。

---

## 3. T04：定向理论反证、最小反例与机制淘汰

所有反例与精确操作数均由 [verify_analytical_counterexamples.py](./scripts/verify_analytical_counterexamples.py) 确定性复现并记录于 [analytical_counterexamples_and_op_counts.json](./data/analytical_counterexamples_and_op_counts.json)。

### 3.1 旁证淘汰：`Probe` 式部分样例精确匹配在加法算术域的完全失效

在评估文献方法时，首先检验了引导底向上搜索代表方法 **Probe**（Barke et al., OOPSLA 2020）是否可用于解决 Q3（在线自适应升权）。Probe 通过「子表达式在部分训练样例上精确等于目标 $y_i$」来更新 PCFG 权重。

- **最小反例**：考虑最简单的二元正整数加法多项式 $y = x^2 + 3z + 2$，取 6 个正整数样本 $(1,2), (2,1), (3,4), (4,2), (5,3), (2,5)$。
- **确定性结果**：6 个严格真子表达式（`x`, `z`, `x^2`, `3*z`, `x^2+3*z`, `3*z+2`）在 6 个样本上与目标 $y$ 的**精确部分匹配数全部为 `0 / 6`**！原因是正数加法单调严格抬高总和，任何真子表达式的值均严格小于 $y_i$。因此 Probe 机制在算术组合域退化为盲目先验，无法迁移。

### 3.2 淘汰候选 M1（独立 `EIBD`）与候选 M2（`CN-BUS`）

#### M1（独立 `EIBD`）的定向反证 —— **淘汰（仅保留只读部分逆宏 MITM 子结构）**

1. **不可逆算子逆证指数爆炸（最小反例）**：对 `max(u, v) = y`，在每个样本 $i \in \{1,\dots,m\}$ 上，等式成立至少对应两种支路（$u_i = y_i \land v_i \le y_i$ 或 $v_i = y_i \land u_i \le y_i$）。仅单层 `max` 在 $m = 6$ 上即产生 **$2^6 = 64$ 个等式分支**（且每个分支还留有不等式约束自由度）；若目标含 $d$ 层不可逆嵌套（如 `max` 与 `mul`、`mod` 复合），分支因子达 $O(2^{dm})$，远超底向上枚举代价。
2. **在线 E-Graph 同余闭包常数因子违背微秒级预算**：在 $2\text{–}4\,\text{ms}$ CPU 预算下，基础签名评估仅耗 `3.7 µs`，整个预算仅允许 `~500–1,000` 次签名注册。在线维护 E-Graph 的 e-class 合并、parent-list 重建与 rewrite 匹配会引入数量级更高的单步常数开销，无法在 2 ms 内覆盖等价搜索量。
3. **结论**：**淘汰 `EIBD` 作为独立在线推理架构**；但将其**离线 E-Graph 等价压缩**与**仅针对 $O(1)$ 可逆/部分可逆二元宏的只读逆证查表**（Read-Only Partial-Inverse Macro-MITM）剥离并吸收进 `M3`。

#### M2（`CN-BUS`）的定向反证 —— **淘汰（不适用于 CPU-First `2–12 ms` 零负迁移场景）**

1. **无最坏情况 OOD 负迁移上界（解析证明）**：在 `CN-BUS` 的单一神经加权优先队列中，每个原语/子式的搜索代价为 $c_\phi(e) = -\log_2 q_\phi(e \mid \psi(\mathcal{D}))$。当遇到训练分布外（OOD）算子（例如在纯多项式训练后遇到含 `xor` 的 `N3` 任务）且神经先验校准失误给出 $q_\phi(\text{xor} \mid \psi(\mathcal{D})) = 10^{-4}$ 时，单次 `xor` 算子即被施加 **`+13.288 bits`** 惩罚，相当于将其推迟超过 $2^{13.288} \approx 10,000\times$ 步，在 $2\text{–}20\,\text{ms}$ 预算内直接归零（$\gamma = \infty$）。若强行用混合先验 $(1-\lambda)p_0 + \lambda q_\phi$ 托底，则其负迁移安全保证完全退化为 `M3` 的 Levin 混合机制，而保留了神经网络的额外推理延迟。
2. **小样本 $m = 6$ 上 `mod` 与 `xor` 的特征不可辨识最小反例**：在同一组 6 个二维输入点 `[(2,5), (3,7), (4,6), (5,9), (6,4), (7,8)]` 上，模多项式目标 $y_{\text{mod}} = (x^2 + 3y) \bmod 17 = [2, 13, 0, 1, 14, 5]$ 与位运算目标 $y_{\text{xor}} = ((x+1) \oplus y) + 1 = [7, 4, 4, 16, 4, 1]$ 具有：
   - 几乎完全一致的有界小整数值域：`[0, 14]` vs `[1, 16]`；
   - 完全相同的非单调性：`False` vs `False`；
   - 完全相同的全阶非零有限差分：`5 / 5` vs `5 / 5`。
   任何仅依赖这 6 个点的轻量特征编码器 $\psi(\mathcal{D})$ 都面临极高的类间重叠；而若改用大型神经编码器提取深层特征，其单次 CPU 前向推理延迟即吞噬 `2 ms`（甚至 `4 ms`）预算的大部分。
3. **结论**：**在 CPU-First `2–12 ms` 严格预算且无额外 GPU 算力的前提下，淘汰 `CN-BUS`**（注：该结论限定于微秒/毫秒级 CPU 约束，不否认神经引导在秒级/GPU 资源下的有效性）。

---

### 3.3 唯一幸存候选 `M3`（`LM-EGBS`）的解析定理与精确操作数验证

#### 定理 M3-1（与知识库规模无关的最坏情况负迁移上界）

**陈述**：设 `LM-EGBS` 采用严格隔离的双轨状态 $(\mathcal{B}_0, \mathcal{B}_{\mathcal{L}})$ 与确定性步长/Bresenham 交错调度（Track 0 占操作份额 $1 - \lambda$，Track L 占 $\lambda \in (0, 1)$）。对**任意**目标任务 $\mathcal{D}$ 及**任意**知识库 $\mathcal{L}$（无论 $|\mathcal{L}| = 10$ 或 $|\mathcal{L}| = 10^6$，也无论库中宏是否 100% 损坏/对抗性污染），只要纯基础轨道 $\pi_0$ 在操作数 $T_0^\star(\mathcal{D})$ 内求解，则双轨混合算法必在以下操作数上界内求解：

$$\text{Ops}_{\text{mix}}(\mathcal{D}; \mathcal{L}) \le \left\lceil \frac{T_0^\star(\mathcal{D})}{1 - \lambda} \right\rceil.$$

**证明**：因为 $\mathcal{B}_0$ 与 $\mathcal{B}_{\mathcal{L}}$ 内存与状态完全隔离，Track L 的任意操作（无论生成多少无效宏或碰撞签名）对 Track 0 的状态转移序列零影响。在确定性步长调度下，前 $S$ 步全局操作中分配给 Track 0 的步数满足 $S_0(S) \ge \lfloor (1 - \lambda) S \rfloor$。令 $S = \lceil T_0^\star / (1 - \lambda) \rceil$，则 $S_0(S) \ge T_0^\star$，Track 0 必然已找到并验证解。$\square$

**确定性数值验证**（`analytical_counterexamples_and_op_counts.json`）：
- 在向 Track L 注入 **100 个完全失效/对抗性污染宏**、且取 $\lambda = 0.25$ 时，非共享 `N3` 目标 `(v0 ^ (v1 + 2)) + 1` 的 Track 0 耗时为 `299` ops，交错混合总步数为 **`398` ops** $\le \lceil 299 / 0.75 \rceil = 399$（精确减速因子 **`1.3311×`**，完全不随污染宏数量恶化）。

#### 定理 M3-2（精确代价分桶消除 Theorem 4 截断悬崖）

**陈述**：在精确量化代价分桶 `Bee Search` 中，每个代价层 $C$ 严格按 $c_1 + c_2 + c_{\text{op}} = C$ 遍历桶对 $(Q[c_1], Q[c_2])$，不设固定容量截断 `elem_cap = 32` 或 `b_cap = 8`。因此，任意代价为 $c^\star$ 的 `(var, const)` 或基础组合在进入代价层 $C = c^\star$ 时**100% 可达**，不受插入顺序或维度 $k$ 的同代价排名淘汰影响。

**确定性操作数验证**：
- `S3`/`N3` 非共享任务 `(v0 ^ (v1 + 2)) + 1`（`Candidate E_rev2` 因 Theorem 4 丢失的用例）：`M3` 的 $\pi_0$ 在 **`299` ops** 内精确求得 `add(xor(v0,add(v1,2)), 1)`；
- `S3` 难题 `(v0 ^ (v1 + 3)) + 2`（连原 `Model A` 自身都因 `elem_cap = 32` 淘汰的用例）：$\pi_0$ 在 **`322` ops** 内精确求解；
- 更高元数 $k = 3$ 难题 `(v0 ^ (v2 + 3)) + 2`（原 `Model A` 在 $k=3$ 时 `cost=7.3` 仅剩 `2/43` 槽位）：$\pi_0$ 在 **`733` ops** 内精确求解！

#### 定理 M3-3（只读部分逆宏 MITM 实现零污染二次折叠）

**陈述**：对部分可逆二元宏 $g(u_1, u_2) = a u_1 + b u_2$（如 `LIB_1(u1, u2) = 3*u1 + u2`），每当新签名 $s$ 进入 $\mathcal{B}_{\mathcal{L}}$，只读逆证查表检查 $y - a s \in \mathcal{B}_{\mathcal{L}}$ 及 $(y - s)/a \in \mathcal{B}_{\mathcal{L}}$（及对应模 $p$ 逆 $a^{-1} \bmod p$），每次注册仅耗 $O(1 + M_{\text{mod}})$ 哈希查找，将含该二元宏的目标从深度 $d$ 的 $O(W^2)$ 枚举折叠至 $O(W)$，且向银行写入的二元宏数量为 **0**。

**确定性操作数对比验证**：

| 验证目标 | 纯无库 Bee Search (`nolib`) | `M3` Track L（`LIB_2` + RO-Macro-MITM） | 操作数压缩倍数 | 所得精确程序 |
| :--- | :---: | :---: | :---: | :--- |
| $k = 5$ 高元数复合 `3*v4^2 + v0 + v1` | **失败**（`> 4,000` ops） | **成功（`21` ops）** | **`> 190×`** | `LIB_1(LIB_2(v4), add(v0,v1))` |
| 深度模算术 `(3*x^2 + y) % 17` | 需深层展开 | **成功（`6` ops）** | 数量级折叠 | `mod(LIB_1(LIB_2(v0), v1), 17)` |

---

### 3.4 候选 `M3` 的显式失败边界（Failure Boundaries）与可证伪预测

为恪守第一性原理科研诚实性，必须明确写出 `M3: LM-EGBS` **会在哪些边界条件下必然失败**，以及哪些未来实验现象将**直接证伪 `M3`**：

#### 四个显式失败边界（最小反例已构造）

1. **`FB1`（静态混合比 $\lambda$ 的临界预算悬崖 — 已构造最小反例）**：
   - 定理 M3-1 的减速因子 $\frac{1}{1-\lambda}$ 虽为常数且严格有界，但在**有限硬预算 $B$** 下，对任意位于临界区间 $T_0^\star(\mathcal{D}) \in ((1-\lambda) B,\, B]$ 的纯非共享基础任务，纯基础基线可在 $B$ 内求得解，而静态 $\lambda$ 混合必在 $B$ 处超时！
   - **已验证最小反例**（`m3_failure_boundary_fb1_borderline_cliff`）：对 `(v0^(v1+2))+1`（$T_0^\star = 299$），当硬操作预算取 $E_{\max} = 343$（$1.15 \times T_0^\star$）时，Track 0 成功（`299 <= 343`），而静态 $\lambda = 0.25$ 混合耗时 `398 > 343` 超时。
   - *实证检验关键*：在真实 `N3` 分布上，`Bee Search` 消除 `elem_cap=32` 带来的收益能否抵消 $(1-\lambda)^{-1}$ 的常数分摊，使得在 `2/4/8/12/20 ms` 全预算点上 `N3` 退化 $\le 2.5\,\text{pp}$，这**不是定理能免费保证的**，必须是下一步等实际成本实验的头号证伪红线！
2. **`FB2`（高元数 $k \ge 5$ 纯基础非共享 Depth-2 依然 $\Theta(k^3)$ 爆炸）**：
   - 消除 `elem_cap = 32` 解决了截断悬崖，但当 $k \ge 5$ 且目标完全不匹配任何库宏或逆证时，Depth-2 基础桶本身规模仍按 $\Theta(k^3)$ 增长（在 $C=24$ 层超过 `2,100+` 次操作），在 `2/4 ms` 下仍将超时。若无独立变量相关性筛选（需确保小样本不误删），`M3` 无法在 2 ms 内覆盖 $k \ge 5$ 的任意深非共享表达式。
3. **`FB3`（深层不可逆 / 高次同余目标 `H5` 仍超出底向上视界）**：
   - 对于既无对应一元/可逆二元宏、又无法通过顶层 `add/sub/xor/mod` MITM 拆解的深层不可逆复合（例如 $k$-元嵌套 `max` 或高次模多项式 `H5`），`M3` 将在预算耗尽后干净返回 `<ABSTAIN>`，不产生超越组合下界的奇迹加速。
4. **`FB4`（领域范围边界 — 不统一连续序列语言建模）**：
   - `M3` 是面向离散结构化符号归纳与可验证推理的计算机制；它**不**替代或优于连续表征学习（如字节级语言模型 / Transformer / PPMD），亦不宣称在一般语言建模任务上优于 Transformer。

#### 五项可证伪预测（Falsifiable Predictions for Future Equal-Actual-Cost Verification）

若未来在 `A02` 实测计量与 `A03` 独立盲测（IC01-D 结束后）中验证 `M3`，须满足以下全部 5 项可证伪预测；任一核心安全项失败即淘汰 `M3`：

| 编号 | 可证伪预测 | 量化判定标准（以等实际 CPU 成本为准） |
| :--- | :--- | :--- |
| **`FP1`** | 消除 `elem_cap=32` 的纯基础 `Bee-Pi0`（`M3` 消融基线 `A1`）在非共享 `N3` 上严格不劣于 `Model A`，且在高元数/常数偏移类任务上提升 | `A1` 在 `2/4/8/12/20 ms` 各点 `N3` 求解率 $\ge \text{Model A} - 1.0\,\text{pp}$，且在 $k \ge 3$ 含 `(var, const)` 构造用例上显著高于 `Model A` |
| **`FP2`** | `M3-Full`（$\lambda \in \{0.20, 0.35\}$）在全预算点严格守住非负迁移门禁 | 相对于 `Model A`（`NoLib-R2`），`M3-Full` 在 `N3` 上任意预算点退化 $\le 2.5\,\text{pp}$（优先目标 $\le 0\,\text{pp}$），彻底消除 `Model D` 的 VOC 误触发与 `Candidate E` 的 `S3` 退化 |
| **`FP3`** | `M3-Full` 在共享知识与高元数复合任务（`B2`/`B5`/`H2`/`N1`）上以更低实际 CPU 成本显著超越 `Model A` 与 `Model D` | 在 `4 ms` 和 `8 ms` 预算下，相对 `Model A` 净增益 $\ge +15\,\text{pp}$，且 $k \in \{4, 5\}$ 高元数子集（`H2`/`N1`）较 `Model D` 提升 $\ge +20\,\text{pp}$ |
| **`FP4`** | 知识库膨胀鲁棒性（100 个对抗性污染宏压力测试） | 向 Track L 注入 `100` 个完全无关/损坏宏后，`M3-Full` 在 `N3` 上的求解率变化 $\le 1.0\,\text{pp}$（验证定理 M3-1 的 $|\mathcal{L}|$-无关性，而共享库架构在此测试下将灾难性崩溃） |
| **`FP5`** | 实际工程开销约束（含全人口计量、子进程 CPU 与内存 `VmRSS`） | `G4` 预算超限率 `0%`（严格在 `0.2 ms` 抖动容限内），离线 E-Graph Sleep 均摊成本公开计量且满足总成本压缩不等式 |

---

## 4. 三候选横向比较与最终推荐

| 维度 | 候选 M1：`EIBD`（独立） | 候选 M2：`CN-BUS` | 候选 M3：`LM-EGBS` |
| :--- | :---: | :---: | :---: |
| **Q1 跨任务抽象能力** | 强（E-Graph 语义等价抽象） | 中（依赖神经嵌入泛化） | 强（离线 E-Graph + `Stitch` 规范抽象 + 变元归约） |
| **Q2 搜索缩减 vs 额外成本** | 否（在线同余闭包开销高 + 不可逆 `max` $2^m$ 爆炸） | 否（CPU 前向/评分耗时与 `3.7 µs` 签名失配） | **是**（离线抽象 $C_{\text{ret}}=O(1)$；精确分桶无堆排序；RO-Macro-MITM `>190×` 折叠） |
| **Q3 负迁移上界（最坏情况）** | 弱（顶向下分支拖累预算） | **无界**（OOD 失校准 $\gamma = \infty$；$m=6$ `mod`/`xor` 不可辨识） | **严格常数上界** $\gamma = \frac{1}{1-\lambda}$（与 $|\mathcal{L}|$ 无关，100 污染宏验证通过） |
| **最小反例是否击穿核心假设** | **是**（`max` $64$ 分支 + 在线 E-Graph 超微秒预算） | **是**（`+13.29 bits` OOD 埋葬 + `mod/xor` 特征重叠） | 否（存在显式边界 `FB1–FB4`，均已纳入预注册实验门禁） |
| **T04 决策** | **ELIMINATED（淘汰；仅抽离 RO-Macro-MITM）** | **ELIMINATED（淘汰）** | **RECOMMENDED（唯一推荐候选）** |

**最终预研结论**：`CANDIDATE_PROPOSED` —— 仅推荐 **`M3: LM-EGBS`** 进入未来经中央批准后的等实际成本预注册实验（详见 [NEXT_EXPERIMENT.json](./NEXT_EXPERIMENT.json)）。本轮预研在此停止。
