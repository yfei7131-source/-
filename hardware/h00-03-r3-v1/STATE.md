# PROJECT Ω-H / H00-03-R3-V1 — STATE

- **任务编号**：`H00-03-R3-V1`（原始 Oracle 补充验证专项，不启动 `H00-03-R4`）
- **验证日期**：2026-12-04（UTC）
- **研发路线**：`V2.0`（阶段 `H00`，当前引擎 `H00-03-R3 / C++17 ABI V2.2`，`H01` 维持 `HOLD`）
- **上游基线**：
  - GitHub：`https://github.com/yfei7131-source/-/tree/main/hardware`（最新已核实 `main`：`965671158ccbd8af0d5b5e1d1c0e7d181b35014b`）
  - 独立审核报告：`audits/2026-12-04-gen21-r1-h00-03-r3/REVIEW.md`（SHA256：`1f1ddf1f55b5e7d1be09d129d97dc5e1971c2aae065563ba0394cc00f47ee371`）
  - 公共科研基线包：`OMEGA_GEMINI_COMMON_INPUTS.zip`（SHA256：`d6151df60c91e5bf94c3325dfbfd6797b9aa4958b620ed74e7f42a61a70780a5`，5/5 锁定参考源码 `SHA256SUMS` 校验通过）
  - 上一轮硬件成果包：`PROJECT_OMEGA_H_H00_03_R3.zip`（SHA256：`2ef761708f96ef27d5a7aa4a292087999d1779eec22fe3b6b35e13bcb17e70eb`，17/17 文件 `SHA256SUMS` 校验通过）

## 1. 核心验证结论（对应任务书分类：情况 A）

原始 Gen-18 Python 源码（`omega_uqm_gen18.py` 与 `resource_guard_gen18.py`）经严格 SHA256 指纹核验后原样加载运行；未修改原始 Python 源码、未修改 H00-03-R3 C++17 引擎（`omega_engine_v2_r2.cpp`）及现有严格验证器（`verify_against_original_gen18.py`），直接执行全部退出码为 `0`：

1. **逐步概率与内部状态轨迹等价**：
   - R3 预注册评估语料（320 步 × 4 模式 = 1,280 步）：线性模式 `|ΔBPC| = 0.0`，相干混合模式 `|ΔBPC| = 2.220e-16`（容差 `1e-10`），单步最大概率绝对差 `7.327e-15`（容差 `1e-11`），单步最大门控 `α` 绝对差 `7.772e-16`（容差 `1e-11`），`first_divergence = None`。
   - 真实中英双语技术文档语料（`PROJECT_STATUS.md` + `ROADMAP.md` 训练 11,907 字节，`REVIEW.md` + `WP01_COMPILE_AND_SECURITY_CLOSURE_R3.md` 评估 5,258 步 × 4 模式 = 21,032 步，完整触发 `none`/`casm_span`/`atq_graph`/`role_trans`/`exact_4`/`exact_3`/`exact_2` 全部 7 类机制）：全部 4 模式 `|ΔBPC| = 0.0`，单步最大概率差 `3.775e-15`，单步最大 `α` 差 `2.567e-16`，机制与 `slot_key` 逐步 100% 一致，`first_divergence = None`。
   - 紧容量 LRU 驱逐与单行 >64 跨度 CASM 环缓溢出压力回归（触发 26,756 次表驱逐）：`|ΔBPC| = 0.0`。
2. **256 维完整概率分布、低概率尾部与检查点重载等价**：
   - 覆盖 8 组典型提示词 × 线性/相干双模式（共 16 组完整 256 维向量）：最大 L1 分布差 `6.761e-15`（容差 `1e-10`），`< 1e-4` 低概率尾部最大相对误差 `3.306e-15`（容差 `1e-8`），二进制检查点（`.omgr2`）保存重载前后 L1 差 `0.0`。
3. **离散生成与拒识输出等价**：
   - `625` 例五类结构套件 + `20` 例历史 `OOD_6_Mod11`（原样保留 Python/C++ 一致的 `2/20 = 10%` 准确率与失败输出，未添加任何专用规则）+ `40` 例独立盲测 = `685` 例，在线性与相干双模式共 `1,370` 次推演中 `1,370/1,370` 逐字节完全一致。

## 2. 门禁状态矩阵（G1—G5 及 H01）

| 门禁 | 当前裁决状态 | 实际执行证据与边界说明 |
| :--- | :--- | :--- |
| **G1**（原始 Oracle 指纹及实际运行） | **PASS** | `omega_uqm_gen18.py`（`78567c15...f639`）与 `resource_guard_gen18.py`（`6e8a4d52...b8db`）SHA256 精确匹配并直接导入执行；`verify_against_original_gen18.py --gen18-root ../../rounds/gen18 --strict` 退出码 `0`。 |
| **G2**（真实计算语义等价） | **PASS（针对锁定 Gen-18 UQM 全模式验证通过，待 GPT 独立复核）** | 覆盖 4 模式（冻结/在线 × 线性/相干）共 22,312+ 步逐步概率与内部状态追踪、16 组 256 维概率向量及 `<1e-4` 尾部、检查点重载、紧容量 LRU/CASM 驱逐边界及 `685×2` 离散生成测试，全部远低于预注册 FP64 容差且 `first_divergence = None`。范围边界：仅针对 `OmegaUQMGen18` 与 `C++ V2.2`（FP64），不包含软件线后续 `Gen-20/21` `OmegaLPM` 程序合成原型。 |
| **G3**（继承已验证工程成果及必要回归） | **PASS** | 继承独立审核报告（`REVIEW.md`）已通过的 GCC 14.2.0 `-Wall -Wextra -Werror` 构建结论；本环境（GCC 12.2.0）复跑严格构建、`make asan`（ASan+UBSan `10/10 PASS`）及 `test_h00_03_r3_suite.py`（`7/7 PASS`）全部退出码 `0`。保留审核边界说明：已知 `RolePat` 长度及受测检查点畸形输入风险已关闭，不宣称消除一切潜在未知安全问题。 |
| **G4**（等价端到端性能验证） | **PASS（容器最小必要等价实测完成，待独立宿主机复核）** | 在 G1、G2、G3 全部满足后，由现有基准框架实测 5 轮中位端到端加速比（C++ V2.2 对比原始 Python Gen-18）：训练 `16.95x`–`17.56x`、冻结线性评估 `17.24x`–`18.10x`、冻结相干评估 `18.50x`–`18.85x`、在线相干评估 `17.57x`–`17.64x`、32 字节自回归生成 `4.52x`–`7.98x`。受当前 2-vCPU KVM 共享容器环境限制，多核物理整机性能以 GPT 独立复核为准。 |
| **G5**（物理能耗与后 CPU 硬件必要性） | **HOLD（历史待验证）** | 维持历史待验证状态不变：当前容器环境无硬件 RAPL 或外接功率计，**物理能耗尚未实测**。 |
| **H01 准入** | **HOLD** | 严格维持 `HOLD`；不启动 `H00-03-R4`，不开展新型硬件架构、RTL、FPGA、PCB、ASIC、采购，不修改 GitHub `main`。 |

## 3. 未重复打包的历史源码及报告指纹引用

遵照精简交付规定，本次未修改的原始源码与上一轮已验证文件不重复打包，精确引用如下 SHA256 指纹：

| 类别 | 相对路径 | SHA256 指纹 |
| :--- | :--- | :--- |
| 原始 Gen-18 主模型 | `rounds/gen18/src/omega_uqm_gen18.py` | `78567c152ca47fce2e18bd35c2f2d43ab5fc3dc1fba1e26ca4b71cd0ed18f639` |
| 原始 Gen-18 资源守卫 | `rounds/gen18/src/resource_guard_gen18.py` | `6e8a4d526b62ed364092d4a71ba6778ed78da22c420a298d073bc9d31a99b8db` |
| 独立审核报告 | `audits/2026-12-04-gen21-r1-h00-03-r3/REVIEW.md` | `1f1ddf1f55b5e7d1be09d129d97dc5e1971c2aae065563ba0394cc00f47ee371` |
| 统一项目状态 | `PROJECT_STATUS.md` | `e02ef0785729d9315882457b5c551783abddcc13eb6ad4b885fedcf729ee3138` |
| 研发路线图 | `ROADMAP.md` | `446fc62bdb6a382eed9b50f9334d1147fb37afc08e747ae16a2fc5face38925c` |
| R3 C++17 引擎源码 | `hardware/h00-03-r3/src/omega_engine_v2_r2.cpp` | `cbf10b5402f7891b72ffd031f7e237e51512289fdeb76edd8eefc3ee2dd24649` |
| R3 C ABI 头文件 | `hardware/h00-03-r3/include/omega_engine_abi_v2_r2.h` | `9f4cf4ee96ed0ecd4b3d3be94dcc3a0fbe0ffc032e12733923de4ca22af22592` |
| R3 原始验证器 | `hardware/h00-03-r3/src/verify_against_original_gen18.py` | `2bbc8b7521b99114f4dbcaf09422e7f8583c83741a09bfe58694745eb7538ee6` |
| R3 ASan 安全测试 | `hardware/h00-03-r3/tests/test_ckpt_security_asan.cpp` | `f136702a64a0961493e5e6fafe9967d3730ed70716eabf0bde4c5f5ec1832600` |
| R3 G3 工程测试套件 | `hardware/h00-03-r3/tests/test_h00_03_r3_suite.py` | `211b940c6b760e4a337a66363960acd723d587b333006612cc85b2f8f1a48282` |
