# PROJECT Ω-H / H00-ORACLE-01 — STATE

- **任务编号与执行窗口**：`H00-ORACLE-01`（自主计算引擎语义与工程复用研究）｜执行窗口：`A04`
- **工作流与路线**：技术路线 `V2.0`｜多 Agent 工作流 `V3.1-PRE`（四窗口并行研发，已批准直接执行）
- **完成日期**：`2026-12-04`
- **专属分支与唯一新增写入目录**：`agy/v3-a04-oracle`｜`hardware/h00-03-r3-v2/oracle01/`
- **固定工程基线**：
  - `main`：`ce279d2560811275d3dceede29020d95a53fccff`
  - `A04`（继承 `H00-03-R3-V2` 原始交付证据）：`e38dfcbe48e7edb36e8de497900fd8751f248ca9`
  - `A05`（只读 `Ω-LPM-R2` Workload IR V6 输入）：`e986c67268ee62e1ea1143fc205fdc3fee3c7051`

---

## 1. 本轮执行边界与合规自检

- **零算力争用**：全程仅开展源码静态分析、文档提取、接口契约定义与轻量确定性校验（CSV/JSON Schema、行号边界、SHA256 一致性）；**未重跑完整 Oracle 回归、未重新编译任何 C++ 工程、未开展任何性能测试**（性能计时资源严格留给 `A03` 独占）。
- **零历史污染**：`rounds/gen18/`、`rounds/gen21-r2/`、`hardware/h00-03-r3/`、`hardware/h00-03-r3-v1/`、父目录 `hardware/h00-03-r3-v2/` 既有 26 个文件及全部根目录公共文件保持字节不变。
- **职责不越界**：本窗口仅定义计算语义、正确性、确定性、生命周期与等价验收契约；不重复 `A05` 的工作负载剖析、成本模型与优化 CPU 基线规划；不重新开发 Gen-18，不启动 `H00-03-R4`，不开发正式新引擎。

---

## 2. T01–T04 核心研究结论

1. **T01（继承 `H00-03-R3-V2` 有效证据，不替代 GPT 最终独立验收）**：
   - 直接继承 `e38dfcbe` 下 `29,978` 步状态轨迹（最大 `|Δp_out| = 7.327e-15`）、`1,370/1,370` 实时离散推演与 `13,618/13,618` 生成步 `mech/slot` 精确一致、`16×256` 维分布与检查点重载（`L1 = 0.0`）、GCC 13.3.0 严格构建 / ASan 10/10 / G3 7/7、FP32 第 9 步负对照探针及 Gen-18 同语义性能实验。
2. **T02（Gen-18 静态解构关键发现）**：
   - 明确剥离 Gen-18 强绑定字节级概率模型组件（`FastStrongPPMD`、`CASM`、`StabilizerRoleQuotient`、`ExactSuffixAnchor`、`MDL-Bayes Gate`、`CoherentPhaseMix`）与独立可复用通用工程能力（版本化 C ABI 骨架、`ExactLRU`、`BinWriter/BinReader + FNV-1a64` 及有效校验和畸形检查点 ASan 测试法、`const Engine + thread-local State` 批处理并发模式、SHA256 锁定验证框架与严格构建门禁）。
   - 暴露出既有 C++17 V2.2 引擎的 4 项静态工程缺口：`OmegaR2RunStats` 六项分阶段耗时字段声明但恒未赋值；`estimate_mem_bytes()` 仅用固定常数估算；超时检查仅用墙钟且无 CPU 时钟计量；`OmegaUQMGen18` 未接线文档提及的 `ModularArithmeticChannel`。
3. **T03（与 `Ω-LPM-R2` 及 A05 Workload IR V6 四类复用边界，完整 27 项见 `ENGINE_REUSE_MATRIX.csv`）**：
   - **`DIRECT_REUSE`（6 项：`C01–C06`）**：版本化不透明句柄 C ABI 骨架、`BinWriter/BinReader + FNV-1a64` 安全编解码与 ASan 畸形检查点测试法、只读共享批处理并发模式、SHA256 锁定等价验证与负对照框架、`ExactLRU` 容器、GCC `-Werror` + ASan/UBSan 门禁。
   - **`MUST_READAPT`（8 项：`C07–C14`）**：`BoundedATQState -> CycleSafeBoundedATQR2`（补齐 `visited` 环检测与 64 跳/预算检查）、双时钟 CPU+Wall 与 UTF-8 安全输出预算守卫、提取 `__int128` 溢出检测并补齐 Python 欧氏取模、宏库检查点载荷 Schema（含宏依赖无环性校验）、多类型结构化拒识协议、无死字段 `SynthStatsR2`、替换 `OrderedCounts` 为保留插入序的 O(1) `int64[m]` 扁平签名银行、去除 `cpython311_tuple_hash` 改用显式确定性签名哈希。
   - **`NOT_APPLICABLE`（7 项：`C15–C21`）**：`FastStrongPPMD`、`CASM`、`StabilizerRoleQuotient`、`ExactSuffixAnchor`、字节级指针 `alpha` 门控与 `CoherentPhaseMix`、字节流 `train/eval_bpc/predict_dist` 及 FP32/BF16 概率量化、FWHT 缩并 API 本体。
   - **`INSUFFICIENT_EVIDENCE`（6 项：`C22–C27`）**：长远是否重新统一字节级 LM 与 LPM、未来是否需超越 `int64/__int128` 的 `base-2^64` BigInt AST、`Gen-21-R3` 动态 `elem_cap(k, B_rem)` 与 A02 最终 OS 子进程 CPU 计量、完整 CPython UCD Unicode `\w+` 语义范围、`online_feedback=True` 生产并发定位、以及 `G5/H01` 物理能效与专用硬件必要性。
   - **关键静态确定性隐患**：指出 `omega_lpm_r2.py:L616/L663` 中 `cands: Set[KNode]` 在平局时受 `PYTHONHASHSEED` 影响，以及 `L1219-L1220` 时间相关 `b_cap` 导致跨语言搜索前沿分歧，并在契约与验收计划中给出精确工程化解法。
4. **T04（最小硬件无关接口契约与验收计划）**：
   - `ENGINE_SEMANTIC_CONTRACT.md` 定义运算 I/O、`int64 + __int128` 防 UB 溢出与欧氏取模语义、双层状态与安全宏库持久化、Mode E1/E2 双模式确定性、ABI 错误 vs 结构化拒识分离，以及对接 A05 `omega_h_workload_ir_lpm_r2_v6` 的版本化工作负载接口。
   - `EQUIVALENCE_ACCEPTANCE_PLAN.json` 定义 `EQ_0`–`EQ_7` 八项等价验收门禁、4 类强制故障注入负对照及首差异停止协议。

---

## 3. 门禁与治理声明（未自行提升任何门禁）

- **`H01`**：严格维持 **`HOLD`**
- **`G5`**：严格维持 **`HOLD`**
- **物理功耗 / 能效**：**`UNMEASURED`**
- **正式计算体系结构**：**未冻结（`NOT FROZEN`）**
- **性能口径铁律**：严禁把 Gen-18 C++ 引擎已有性能数据（`H00-03-R3-V2`）视为或折算为 `Ω-LPM-R2` 性能；本轮结论作为研究与接口契约交付，不替代 GPT 最终独立审核。

---

## 4. 交付物清单（`hardware/h00-03-r3-v2/oracle01/`）

- `STATE.md`（本文件）
- `ENGINE_REUSE_MATRIX.csv`（27 项组件四分类映射表，逐项精确溯源至源码行号）
- `GEN18_LPM_R2_MAPPING.md`（T01 证据继承、T02 Gen-18 静态解构与 T03 联合语义映射）
- `ENGINE_SEMANTIC_CONTRACT.md`（T04 最小硬件无关计算引擎语义与接口契约）
- `EQUIVALENCE_ACCEPTANCE_PLAN.json`（T04 机器可读逐例等价验收计划与负对照规范）
- `SHA256SUMS`（上述 5 份交付物完整 SHA256 校验清单）
- **远端同步状态**：**`PUSH_PENDING_AUTH_AND_TLS`**（在 WSL2 内执行 `GIT_TERMINAL_PROMPT=0 git push -u origin agy/v3-a04-oracle` 返回退出码 `128`：`fatal: unable to access 'https://github.com/yfei7131-source/-.git/': GnuTLS recv error (-110): The TLS connection was non-properly terminated.`，且 WSL2 会话未配置 GitHub 写入凭据；本地 `agy/v3-a04-oracle` 已保留精确提交，严禁直推 `main` 或 force push，请在已配置代理与 GitHub 凭据的宿主机终端推送 `agy/v3-a04-oracle` 并核查远端 Commit）。
