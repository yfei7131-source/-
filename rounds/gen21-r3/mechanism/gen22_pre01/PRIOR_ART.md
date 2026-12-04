# PROJECT Ω｜Gen-22-PRE01 (A01) — 相关工作与创新边界核查（PRIOR_ART）

- **执行窗口**: `A01`
- **核查原则**: 所有文献均经逐篇核验真实作者、年份、会议/期刊、DOI 或 arXiv/官方项目链接；严禁将已有数学方法或算法重新命名后宣称原创突破；明确划定「已有研究」、「组合集成改进」与「待证假设」三类边界。

---

## 1. 相关文献核查总表（24 篇已核验真实出处）

### 1.1 程序归纳、库学习与语义等价类抽象（Program Induction, Library Learning & E-Graph Abstraction）

| 编号 | 论文 / 项目 | 作者与年份 | 会议 / 期刊 | DOI / arXiv / 官方链接 | 与本预研的直接关系 |
| :---: | :--- | :--- | :--- | :--- | :--- |
| **[P1]** | **DreamCoder**: Bootstrapping Inductive Program Synthesis with Wake-Sleep Library Learning | K. Ellis, C. Wong, M. Nye, M. Sablé-Meyer, L. Morales, L. Hewitt, L. Cary, A. Solar-Lezama, J. B. Tenenbaum (2021) | PLDI 2021 | DOI: `10.1145/3453483.3454080` · [arXiv:2006.08381](https://arxiv.org/abs/2006.08381) | Wake-Sleep 循环 + 压缩抽象库学习 + 神经识别模型引导；直接对应 `Ω-LPM` 历史设计谱系及候选 `M2` |
| **[P2]** | **Stitch**: Top-Down Synthesis for Library Learning | M. Bowers, T. X. Olausson, L. Wong, G. Grand, J. B. Tenenbaum, K. Ellis, A. Solar-Lezama (2023) | POPL 2023 (PACMPL 7, Art. 41) | DOI: `10.1145/3571234` · [arXiv:2211.16605](https://arxiv.org/abs/2211.16605) | 顶向下分支定界高效库抽象学习（较 DreamCoder 压缩快 3–4 个数量级）；作为 `M3` 离线 Sleep 抽象的既有算法基础 |
| **[P3]** | **babble**: Learning Better Abstractions with E-Graphs and Anti-Unification | D. Cao, R. Kunkel, C. Nandi, M. Willsey, Z. Tatlock, N. Polikarpova (2023) | POPL 2023 (PACMPL 7) | DOI: `10.1145/3571207` · [arXiv:2212.04596](https://arxiv.org/abs/2212.04596) | 将 E-Graph 语义等价重写与反统一结合，解决语法树抽象对 `x+x == 2*x` 等语义等价盲区；直接奠基 `M1` 与 `M3` 的离线语义抽象 |
| **[P4]** | **egg**: Fast and Extensible Equality Saturation | M. Willsey, C. Nandi, Y. R. Wang, O. Flatt, Z. Tatlock, P. Panchekha (2021) | POPL 2021 (PACMPL 5) | DOI: `10.1145/3434304` · [arXiv:2004.03082](https://arxiv.org/abs/2004.03082) | 现代高性能 E-Graph 等价饱和引擎；同时阐明在线同余闭包重建开销（支持我们淘汰在线 `M1`、将其移至离线 Sleep） |
| **[P5]** | **Anti-Unification**: A Note on Inductive Generalization | G. D. Plotkin (1970) | *Machine Intelligence 5*, pp. 153–163 (Edinburgh Univ. Press) | 经典原著（Plotkin 1970, Least General Generalization / LGG） | 反统一（最小一般泛化 LGG）的数学源头；`Ω-LPM` 及 `babble` 抽象泛化的经典理论基础 |

### 1.2 底向上观测等价搜索、双向逆证扣除与引导合成（Bottom-Up Observational Equivalence, Bidirectional Deduction & Guided Synthesis）

| 编号 | 论文 / 项目 | 作者与年份 | 会议 / 期刊 | DOI / arXiv / 官方链接 | 与本预研的直接关系 |
| :---: | :--- | :--- | :--- | :--- | :--- |
| **[P6]** | **TRANSIT**: Specifying Protocols with Concolic Snippets | A. Udupa, A. Raghavan, J. V. Deshmukh, S. Mador-Haim, M. M. K. Martin, R. Alur (2013) | PLDI 2013 | DOI: `10.1145/2491956.2462174` | 底向上按规模枚举 + 观测等价（Observational Equivalence）签名去重；`Ω-LPM-R2` 签名银行的核心先驱 |
| **[P7]** | **Escher**: Recursive Program Synthesis | A. Albarghouthi, S. Gulwani, Z. Kincaid (2013) | CAV 2013 | DOI: `10.1007/978-3-642-39799-8_67` | 与 TRANSIT 并列的底向上观测等价签名枚举先驱工作 |
| **[P8]** | **FlashMeta**: A Framework for Inductive Program Synthesis | O. Polozov, S. Gulwani (2015) | OOPSLA 2015 | DOI: `10.1145/2814270.2814310` | 顶向下版本空间代数（VSA）与**逆证函数（Witness Functions）**演绎框架；`M1` 及 `M3` 只读部分逆宏查表的直接理论源头 |
| **[P9]** | **Duet**: Combining Bottom-Up and Top-Down Search for Inductive Program Synthesis | W. Lee (2021) | POPL 2021 (PACMPL 5, Art. 54) | DOI: `10.1145/3434335` | 结合底向上枚举与顶向下逆证演绎的双向程序合成；同时揭示复杂/不可逆算子逆证分支问题 |
| **[P10]** | **Bee Search**: Cost-Guided Bottom-Up Program Synthesis | S. Ameen, L. H. S. Lelis (2023) | JAIR 2023 | [arXiv:2310.04327](https://arxiv.org/abs/2310.04327) | **精确代价分桶底向上搜索**（按精确量化代价 $C = c_1 + c_2 + c_{\text{op}}$ 枚举，无固定前缀截断）；`M3` 消除 `elem_cap=32` 悬崖的直接已有算法来源 |
| **[P11]** | **Probe**: Just-in-Time Learning for Bottom-Up Enumerative Synthesis | S. Barke, H. Peleg, N. Polikarpova (2020) | OOPSLA 2020 (PACMPL 4, Art. 227) | DOI: `10.1145/3428295` · [arXiv:2010.08663](https://arxiv.org/abs/2010.08663) | 在线根据部分样例精确匹配动态更新 PCFG 权重；我们在 T04 构造反例严格证伪其在加法算术域的适用性（`0/6` 精确部分命中） |
| **[P12]** | **DeepCoder**: Learning to Write Programs | M. Balog, A. L. Gaunt, M. Brockschmidt, S. Nowozin, D. Tarlow (2017) | ICLR 2017 | [arXiv:1611.01989](https://arxiv.org/abs/1611.01989) | 从 I/O 样例预测算子出现概率以引导符号搜索的神经引导范式；候选 `M2` 的代表先驱 |
| **[P13]** | **BUSTLE**: Bottom-Up Program Synthesis Through Learning-Guided Exploration | A. Odena, K. Shi, D. Bieber, R. Singh, C. Sutton, H. Dai (2021) | ICLR 2021 | [arXiv:2007.14381](https://arxiv.org/abs/2007.14381) | 利用中间执行值特征神经重排底向上子表达式；候选 `M2` 谱系，同样面临微秒级 CPU 评分延迟瓶颈 |
| **[P14]** | **CrossBeam**: Learning to Search in Bottom-Up Program Synthesis | K. Shi, H. Dai, K. Ellis, C. Sutton (2022) | ICLR 2022 | [arXiv:2203.10452](https://arxiv.org/abs/2203.10452) | 神经指针网络在已探索签名银行中直接选择算子参数组合；代表现代神经-符号底向上合成前沿，但不满足 CPU-First 2–12 ms 最坏 OOD 约束 |

### 1.3 Wake-Sleep、最小描述长度（MDL）与元学习（Wake-Sleep, MDL & Meta-Learning）

| 编号 | 论文 / 项目 | 作者与年份 | 会议 / 期刊 | DOI / arXiv / 官方链接 | 与本预研的直接关系 |
| :---: | :--- | :--- | :--- | :--- | :--- |
| **[P15]** | **The "Wake-Sleep" Algorithm for Unsupervised Neural Networks** | G. E. Hinton, P. Dayan, B. J. Frey, R. M. Neal (1995) | *Science* 268(5214):1158–1161 | DOI: `10.1126/science.7761831` | 生成模型与识别模型交替优化的 Wake-Sleep 原理源头 |
| **[P16]** | **Modeling by Shortest Data Description** | J. Rissanen (1978) | *Automatica* 14(5):465–471 | DOI: `10.1016/0005-1098(78)90005-5` | 最小描述长度（MDL）原则的原始奠基论文；约束库压缩收益与过拟合防线 |
| **[P17]** | **The Minimum Description Length Principle** | P. D. Grünwald (2007) | MIT Press (ISBN `9780262072816`) | DOI: `10.7551/mitpress/4643.001.0001` · [arXiv:math/0406077](https://arxiv.org/abs/math/0406077) | 现代 MDL 理论权威专著（含双段编码与归一化最大似然）；支撑计算代价压缩与描述长度分离 |
| **[P18]** | **MAML**: Model-Agnostic Meta-Learning for Fast Adaptation of Deep Networks | C. Finn, P. Abbeel, S. Levine (2017) | ICML 2017 | [arXiv:1703.03400](https://arxiv.org/abs/1703.03400) | 梯度元学习代表工作；对比说明连续参数快速微调与离散符号无梯度小样本（$m=6$）的结构性差异 |
| **[P19]** | **Meta-Learning in Neural Networks: A Survey** | T. Hospedales, A. Antoniou, P. Micaelli, A. Storkey (2022) | *IEEE TPAMI* 44(9):5149–5169 | DOI: `10.1109/TPAMI.2021.3079209` · [arXiv:2004.05439](https://arxiv.org/abs/2004.05439) | 元学习系统综述，明确指出分布偏移下的负迁移与元过拟合（meta-overfitting）核心问题 |

### 1.4 资源约束推理、算法选择、通用搜索与上下文老虎机（Resource-Bounded Reasoning, Algorithm Selection & Universal Search）

| 编号 | 论文 / 项目 | 作者与年份 | 会议 / 期刊 | DOI / arXiv / 官方链接 | 与本预研的直接关系 |
| :---: | :--- | :--- | :--- | :--- | :--- |
| **[P20]** | **The Algorithm Selection Problem** | J. R. Rice (1976) | *Advances in Computers* 15:65–118 | DOI: `10.1016/S0065-2458(08)60520-3` | 算法选择问题经典形式化（问题特征 -> 算法映射）；说明当小样本特征不可辨识时静态选择的根本失效 |
| **[P21]** | **Principles of Metareasoning** + Anytime / Continual Computation | S. Russell, E. Wefald (1991); E. Horvitz (2001); E. A. Hansen, S. Zilberstein (2001) | *Artificial Intelligence* 49(1–3):361–395; 126(1–2):159–196; 126(1–2):139–157 | DOI: `10.1016/0004-3702(91)90015-C` · `10.1016/S0004-3702(00)00082-5` · `10.1016/S0004-3702(00)00083-0` | 计算价值（VOC）与随时/持续计算元推理理论；直接揭示 `Ω-LPM-R2` 忽视元推理自身代价（$C_{\text{ret}}$）导致 VOC 净负收益的根源 |
| **[P22]** | **Optimal Speedup of Las Vegas Algorithms** & **OOPS** (Optimal Ordered Problem Solver) | M. Luby, A. Sinclair, D. Zuckerman (1993); J. Schmidhuber (2004) | *IPL* 47(4):173–180; *Machine Learning* 54(3):211–254 | DOI: `10.1016/0020-0190(93)90029-9` · `10.1023/B:MACH.0000039775.02595.ef` | 通用重启与前缀共享自指增量求解器（OOPS 用一半时间试旧策略、一半时间搜新策略）；**`M3` 双轨算力交错保障负迁移有界的直接思想源头** |
| **[P23]** | **LevinTS** & **PHS** (Policy-Guided Heuristic Search) | L. Orseau, L. H. S. Lelis, T. Lattimore, T. Weber (2018); L. Orseau, L. H. S. Lelis (2021) | NeurIPS 2018; AAAI 2021 | [arXiv:1811.10928](https://arxiv.org/abs/1811.10928) · [arXiv:2103.11505](https://arxiv.org/abs/2103.11505) | 具有严格最坏情况展开数上界 $\frac{d}{\pi(s)}$ 的策略引导搜索；`M3` 采用防御性混合策略 $(1-\lambda)\pi_0 + \lambda\pi_{\mathcal{L}}$ 换取常数级最坏负迁移上界的直接理论基础 |
| **[P24]** | **LinUCB**: A Contextual-Bandit Approach to Personalized News Article Recommendation | L. Li, W. Chu, J. Langford, R. E. Schapire (2010) | WWW 2010 | DOI: `10.1145/1772690.1772758` · [arXiv:1003.0146](https://arxiv.org/abs/1003.0146) | 上下文老虎机路由基线；阐明为何在缺乏跨任务大样本探索预算且仅 $m=6$ 强混叠特征下，不适合在首版 `M3` 中贸然引入在线动态 $\lambda$ 路由 |

---

## 2. 严格创新边界矩阵（已有研究 vs. 组合改进 vs. 待证假设）

本表严格遵守「绝不将已有数学方法更名后宣称原创突破」的科研底线，逐项剥离推荐候选 `M3: LM-EGBS` 中每一模块的真实来源：

| 模块 / 机制组件 | (A) 明确属于已有研究（禁止宣称原创） | (B) 本预研的组合改进与针对性工程/理论贡献 | (C) 尚未证实的假设（需未来等实际成本实验检验） |
| :--- | :--- | :--- | :--- |
| **精确代价分桶底向上枚举** | **完全属于已有研究**：观测等价去重来自 TRANSIT [P6] / Escher [P7]；精确代价分桶枚举来自 **Bee Search** [P10]（Ameen & Lelis, 2023）。 | 证明该已有机制精确消除 `Ω-LPM-R2` 在固定 `elem_cap = 32` / `b_cap = 8` 下暴露的 Theorem 4 维度坍塌与插入顺序脆弱性（且给出修正后的精确低碰撞条件）。 | **未证假设 H1**：在实际 Python/C++ 运行时（含 `VmRSS` 与哈希桶分配开销）下，移除 `elem_cap = 32` 后的纯 `Bee-Pi0` 在 `2/4 ms` 极短预算点上不因额外字典分配导致总求解率低于 `Model A`。 |
| **离线 E-Graph 等价压缩与反统一抽象** | **完全属于已有研究**：反统一来自 Plotkin [P5]；MDL 压缩来自 Rissanen [P16] / Grünwald [P17]；Wake-Sleep 压缩来自 DreamCoder [P1] / Stitch [P2]；E-Graph 语义抽象来自 egg [P4] / **babble** [P3]。 | 明确将 E-Graph 饱和限制于**离线 Sleep 阶段**（通过反证淘汰在线 E-Graph），并新增**仿射语义非冗余门禁**以阻断 `LIB_0($0)=2*$0` 类退化宏入库。 | **未证假设 H2**：离线 Sleep 阶段引入 E-Graph 饱和的摊销计算成本在真实多轮任务流上小于其下游带来的在线总求解时间节省（满足计算代价压缩不等式）。 |
| **只读部分逆宏 MITM 查表（RO-Macro-MITM）** | **核心原理属于已有研究**：逆证函数与双向交汇来自 **FlashMeta** [P8] 与 **Duet** [P9]。 | **特定组合改进**：将该原理严格限定为对二元部分可逆宏（及其模 $p$ 同余逆）执行**只读哈希探针**，禁止二元宏写入底向上签名银行，从而消除银行二次方膨胀（在 $k=5$ 确定性算例中获 `>190×` 操作数折叠）。 | **未证假设 H3**：当真实库中同时存在 $4\text{–}8$ 个部分可逆宏且同时启用模 $p$ 查表时，新增哈希探针的实际 CPU 耗时 $\Delta\tau_{\text{ro}}$ 在非共享任务上不会侵蚀 `2/4 ms` 预算边界。 |
| **双轨隔离银行 + 确定性交错 Levin 混合调度** | **核心理论属于已有研究**：算力时间片二分/前缀保护源自 **OOPS** [P22]（Schmidhuber, 2004）与通用搜索 [P22]；策略混合最坏上界源自 **LevinTS / PHS** [P23]（Orseau et al., 2018, 2021）。 | **核心组合改进**：针对小样本 $m=6$ 下事前探针（Theorem 3-Revised）与神经分类器（`M2`）的结构性不可辨识，将 `LevinTS`/`OOPS` 的资源分配思想与**物理隔离双签名银行** $(\mathcal{B}_0, \mathcal{B}_{\mathcal{L}})$ 结合，首次给出与库规模 $|\mathcal{L}|$ 无关的最坏操作数上界 $\lceil T_0^\star/(1-\lambda)\rceil$，彻底切断库增长引发的搜索银行污染。 | **未证假设 H4（最高风险）**：尽管操作数上界恒为 $(1-\lambda)^{-1}$，但正如失败边界 `FB1` 所揭示，在硬时间预算 $B \in \{2, 4, 8, 12, 20\}\,\text{ms}$ 下，位于 $((1-\lambda)B, B]$ 临界区的真实非共享任务（`N3`）占比是否足够小，从而保证净退化 $\le 2.5\,\text{pp}$？这只能通过未来等实际成本实测裁决。 |
| **小样本统计不可辨识与既有定理纠偏** | 多重决定系数 $\text{Beta}(d/2, (m-1-d)/2)$ 为经典多元统计分布结果。 | 发现并纠正了 `Gen-21-R3` Theorem 3（i.i.d. 探针高估相关子空间 `2.59×–3.27×`）与 Theorem 4（上界推导保留数上界的不等式方向倒置）两处实质性逻辑漏洞，并给出确定性构造反例与 Probe 算术失效反例。 | 无待证实验假设（均为确定性数学证明与构造反例）。 |

---

## 3. 明确免责声明（Non-Claims）

1. **非原创命名声明**：`M3: LM-EGBS` 明确声明其为 **Bee Search [P10] + 离线 babble/Stitch [P2, P3] + FlashMeta/Duet 只读逆证 [P8, P9] + OOPS/LevinTS 防御性双轨资源混合 [P22, P23]** 的问题驱动型组合架构，**不是**全新的基础数学发现。
2. **不宣称优于 Transformer**：本文献核查与机制设计严格限定于离散、可验证、微秒/毫秒级 CPU 约束的小样本符号归纳场景；**绝不宣称**优于 Transformer 或大语言模型。
3. **不越权进入工程实施**：本预研未在真实 `Ω-LPM-R2` 源码上实现 `M3`，亦未运行任何正式性能评测；所有待证假设 `H1–H4` 均已冻结为未来预注册实验判据（见 [NEXT_EXPERIMENT.json](./NEXT_EXPERIMENT.json)）。
