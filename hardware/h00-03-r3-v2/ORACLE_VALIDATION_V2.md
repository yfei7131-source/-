# PROJECT Ω-H / H00-03-R3-V2 — 原始 Gen-18 Oracle 实时独立复验完整技术报告

## 1. 任务边界与基线指纹实核清单

本报告记录 `A04` 窗口对锁定原始 Gen-18 模型（`OmegaUQMGen18`）与 `H00-03-R3` C++17 V2.2 引擎（`omega_engine_v2_r2.cpp`）的实时等价性与同语义独占性能复验结果。全程严格遵守：零修改原始 Python 源码、零修改 C++ 引擎源码及 `Makefile` 编译选项、零修改仓库历史目录与根目录公共文件；全部构建与运行均在 WSL2 ext4 原生只读镜像 `/tmp/omega_v3_scratch/A04/repo_mirror/` 中隔离完成。

### 1.1 锁定原件与语料 SHA256 实核结果（详见 `logs/step1_env_sha256_and_import.log` 与 `data/v2_provenance_lock_manifest.json`）

| 类别 | 相对路径 | 期望 SHA256 | 实测 SHA256 | 结果 |
| :--- | :--- | :--- | :--- | :---: |
| 原始 Gen-18 主模型 | `rounds/gen18/src/omega_uqm_gen18.py` | `78567c152ca47fce2e18bd35c2f2d43ab5fc3dc1fba1e26ca4b71cd0ed18f639` | 同左 | **EXACT** |
| 原始 Gen-18 资源守卫 | `rounds/gen18/src/resource_guard_gen18.py` | `6e8a4d526b62ed364092d4a71ba6778ed78da22c420a298d073bc9d31a99b8db` | 同左 | **EXACT** |
| 锁定原始源码包 | `research-support/OMEGA_LOCKED_ORIGINAL_SOURCES.zip` | `4032dbbaf1a1d1918b8e8491453db71333ff208b71edc8c364e426f820cafb46` | 同左 | **EXACT** |
| 锁定公共基线包 | `research-support/OMEGA_GEMINI_COMMON_INPUTS.zip` | `d6151df60c91e5bf94c3325dfbfd6797b9aa4958b620ed74e7f42a61a70780a5` | 同左 | **EXACT** |
| 锁定语料快照（训练 1） | `locked_common_snapshot/PROJECT_STATUS.md`（6,088 B） | `e02ef0785729d9315882457b5c551783abddcc13eb6ad4b885fedcf729ee3138` | 同左 | **EXACT** |
| 锁定语料快照（训练 2） | `locked_common_snapshot/ROADMAP.md`（5,818 B） | `446fc62bdb6a382eed9b50f9334d1147fb37afc08e747ae16a2fc5face38925c` | 同左 | **EXACT** |
| 锁定语料快照（评估 1） | `locked_common_snapshot/audits/2026-12-04-gen21-r1-h00-03-r3/REVIEW.md`（1,895 B） | `1f1ddf1f55b5e7d1be09d129d97dc5e1971c2aae065563ba0394cc00f47ee371` | 同左 | **EXACT** |
| R3 评估文档（评估 2） | `hardware/h00-03-r3/WP01_COMPILE_AND_SECURITY_CLOSURE_R3.md` | `c435e7218001f52cf92cbac6d6a513cadbe4351182cb8333c75afb88740ca568` | 同左 | **EXACT** |
| R3 C++17 引擎源码 | `hardware/h00-03-r3/src/omega_engine_v2_r2.cpp` | `cbf10b5402f7891b72ffd031f7e237e51512289fdeb76edd8eefc3ee2dd24649` | 同左 | **EXACT** |
| R3 C ABI 头文件 | `hardware/h00-03-r3/include/omega_engine_abi_v2_r2.h` | `9f4cf4ee96ed0ecd4b3d3be94dcc3a0fbe0ffc032e12733923de4ca22af22592` | 同左 | **EXACT** |
| R3 Makefile | `hardware/h00-03-r3/Makefile` | `8afa11812ca4363473d4866339e545d69f5e8b18a5b03179fac7e79c7cc12024` | 同左 | **EXACT** |
| R3 原始验证器 | `hardware/h00-03-r3/src/verify_against_original_gen18.py` | `2bbc8b7521b99114f4dbcaf09422e7f8583c83741a09bfe58694745eb7538ee6` | 同左 | **EXACT** |
| R3 全部清单 / V1 全部清单 | `hardware/h00-03-r3/SHA256SUMS`（17/17）& `h00-03-r3-v1/SHA256SUMS`（16/16） | 全部通过 `sha256sum -c` | 全部 `OK` | **33/33** |

注：当前仓库根部 `PROJECT_STATUS.md`（`adc2d40e...`）与 `ROADMAP.md`（`e68cfe33...`）已在后续归档中更新，本次复验**严格禁止**使用根部新文档替代，统一使用从 `OMEGA_GEMINI_COMMON_INPUTS.zip` 原样解包的锁定快照。

### 1.2 真实运行导入与 GCC 13.3.0 编译产物
- 运行时真实导入：`omega_uqm_gen18.__file__ = /tmp/omega_v3_scratch/A04/repo_mirror/rounds/gen18/src/omega_uqm_gen18.py`
- 编译器：`g++ (Ubuntu 13.3.0-6ubuntu2~24.04.1) 13.3.0`
- 编译参数（未修改 `Makefile`）：
  - 主库：`g++ -O3 -march=native -std=c++17 -Wall -Wextra -Werror -fPIC -shared -pthread src/omega_engine_v2_r2.cpp -o src/libomega_engine_v2_r2.so`
  - ASan/UBSan：`g++ -O1 -g -std=c++17 -Wall -Wextra -Werror -fsanitize=address,undefined -fno-omit-frame-pointer -pthread src/omega_engine_v2_r2.cpp tests/test_ckpt_security_asan.cpp -o tests/test_ckpt_security_asan`
- 本次编译产物 `libomega_engine_v2_r2.so` SHA256：`31bf19f67c7c5a10e8a94b8e6b36e090ed30e1c742a66d9210f6e0e93bd4fc60`

## 2. 执行步骤与退出码汇总（`logs/exit_codes.json`）

| 阶段 | 执行命令摘要 | 退出码 | 对应日志 |
| :--- | :--- | :---: | :--- |
| Step 1 镜像与指纹核验 | `sha256sum -c` + `import omega_uqm_gen18` 路径核验 | `0` | `logs/step1_env_sha256_and_import.log` |
| Step 2.1 R3 一键严格验证 | `python3 src/run_all.py --gen18-root ../../rounds/gen18 --strict` | `0` | `logs/step2_run_all_strict.log` |
| Step 2.2 V1 补充全量脚本 | `python3 tests/test_h00_03_r3_v1_oracle_parity.py --common-root .../locked_common_snapshot ...` | `0` | `logs/step2_v1_supplementary_parity.log` |
| Step 2.3 FP64 首差异探针 | `python3 tests/repro_minimal_first_divergence_probe.py --gen18-root ../../rounds/gen18 --r3-root ../h00-03-r3` | `0` | `logs/step2_probe_fp64.log` |
| Step 2.4 FP32 负对照探针 | `... --inject-fp32-control` | `0` | `logs/step2_probe_fp32_negctrl.log` |
| Step 2.5 V2 全量 1,370 推演 | `python3 scripts/run_h00_03_r3_v2_full_audit.py ... --skip-bench` | `0` | `logs/step2_v2_full_1370_rollouts.log` |
| Step 3 独占同语义性能复验 | `python3 scripts/run_h00_03_r3_v2_full_audit.py ... --bench-only --warmup 1 --repeats-r3 9 --repeats-bilingual 7` | `0` | `logs/step3_exclusive_perf_bench.log` |

## 3. Step 2 实时数值与状态等价性全覆盖结果

### 3.1 四模式逐步概率、alpha 与内部状态轨迹对照
对应原始数据：`data/state_trajectories_r3_320x4.csv`（1,280 行）与 `data/state_trajectories_bilingual_summary.json`。

| 语料集 | 模式 | 步数 | Python BPC | C++ BPC | `|ΔBPC|` | 最大 `|Δp_out|` | 最大 `|Δα|` | `mech/slot` 匹配 | 首差异 |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :---: | :---: |
| R3 预注册语料 | `frozen_linear` | 320 | `1.7582124548140186` | `1.7582124548140186` | `0.0` | `1.110e-16` | `4.163e-17` | `320/320` | `null` |
| R3 预注册语料 | `frozen_coherent` | 320 | `1.7232130278628860` | `1.7232130278628859` | `2.220e-16` | `6.217e-15` | `4.163e-17` | `320/320` | `null` |
| R3 预注册语料 | `online_linear` | 320 | `1.6987255542060695` | `1.6987255542060695` | `0.0` | `3.331e-16` | `5.551e-16` | `320/320` | `null` |
| R3 预注册语料 | `online_coherent` | 320 | `1.6656940695821140` | `1.6656940695821139` | `2.220e-16` | `7.327e-15` | `7.772e-16` | `320/320` | `null` |
| 锁定双语语料（11,907 B 训练） | `frozen_linear` | 5,258 | `5.2926803678955290` | `5.2926803678955290` | `0.0` | `1.110e-16` | `1.388e-17` | `5,258/5,258` | `null` |
| 锁定双语语料（11,907 B 训练） | `frozen_coherent` | 5,258 | `5.1905357735947940` | `5.1905357735947940` | `0.0` | `2.887e-15` | `1.388e-17` | `5,258/5,258` | `null` |
| 锁定双语语料（11,907 B 训练） | `online_linear` | 5,258 | `3.8283458942090380` | `3.8283458942090380` | `0.0` | `1.110e-16` | `2.776e-17` | `5,258/5,258` | `null` |
| 锁定双语语料（11,907 B 训练） | `online_coherent` | 5,258 | `3.8079504650036440` | `3.8079504650036440` | `0.0` | `3.775e-15` | `2.567e-16` | `5,258/5,258` | `null` |
| 紧容量 LRU + CASM>64 溢出 | `online_coherent` | 7,666 | `0.8092440791801004` | `0.8092440791801004` | `0.0` | 门禁内 | `4.441e-16` | 驱逐 `26,756` 次 | `null` |

- **7 类路由机制全激活（双语 `online_coherent` 5,258 步）**：`role_trans` (1,385)、`exact_2` (1,278)、`none` (1,023)、`exact_4` (963)、`exact_3` (538)、`casm_span` (42)、`atq_graph` (29)。
- **IEEE-754 误差归因**：在 GCC 13.3.0 (`-O3 -march=native`) 与 CPython 3.11.2 / NumPy 2.1.3 之间，所有最大绝对偏差均 `≤ 7.327e-15`（约为双精度浮点单元 33 ULP 以内的融合乘加/归一化顺序底噪），远低于硬门禁 `1e-11`（概率/alpha）与 `1e-10`（BPC），无任何真实机制偏差。

### 3.2 16 组 256 维完整概率分布及低概率尾部误差表
对应原始数据：`data/probability_vectors_256d.json` 与 `data/probability_vectors_16x256_summary.csv`。

| `prompt_id` | 模式 | 激活机制 | `slot_key` | `L1` 误差（≤1e-10） | `L∞` 误差 | `<1e-4` 尾部数 | 尾部最大相对误差（≤1e-8） | 检查点重载 `L1` |
| :--- | :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| `p1_role_and_ppmd_code` | `linear` | `none` | `""` | `3.270e-15` | `2.998e-15` | 206 | `3.229e-15` | `0.0` |
| `p2_casm_span_copy` | `linear` | `casm_span` | `sb:53543a` | `6.182e-15` | `5.995e-15` | 0 | `0.0` | `0.0` |
| `p3_atq_graph_hop` | `linear` | `atq_graph` | `atq` | `6.761e-15` | `6.550e-15` | 0 | `0.0` | `0.0` |
| `p4_atq_ambiguity_abstain` | `linear` | `none` (`ambig=True`) | `""` | `0.0` | `0.0` | 0 | `0.0` | `0.0` |
| `p5_oov_unseen_tail` | `linear` | `none` | `""` | `3.269e-15` | `3.469e-16` | 206 | `3.306e-15` | `0.0` |
| `p6_casm_terminator` | `linear` | `casm_span` | `sb:53543a` | `8.468e-15` | `8.216e-15` | 0 | `0.0` | `0.0` |
| `p7_exact_suffix_anchor` | `linear` | `atq_graph` | `atq` | `2.155e-18` | `2.439e-19` | 0 | `0.0` | `0.0` |
| `p8_utf8_and_nul_prefix` | `linear` | `none` | `""` | `5.311e-15` | `1.332e-15` | 206 | `5.270e-15` | `0.0` |
| `p1_role_and_ppmd_code` | `coherent` | `none` | `""` | `3.270e-15` | `2.998e-15` | 206 | `3.229e-15` | `0.0` |
| `p2_casm_span_copy` | `coherent` | `casm_span` | `sb:53543a` | `5.380e-15` | `5.218e-15` | 0 | `0.0` | `0.0` |
| `p3_atq_graph_hop` | `coherent` | `atq_graph` | `atq` | `5.990e-15` | `5.773e-15` | 0 | `0.0` | `0.0` |
| `p4_atq_ambiguity_abstain` | `coherent` | `none` (`ambig=True`) | `""` | `0.0` | `0.0` | 0 | `0.0` | `0.0` |
| `p5_oov_unseen_tail` | `coherent` | `none` | `""` | `3.269e-15` | `3.469e-16` | 206 | `3.306e-15` | `0.0` |
| `p6_casm_terminator` | `coherent` | `casm_span` | `sb:53543a` | `6.862e-15` | `6.661e-15` | 0 | `0.0` | `0.0` |
| `p7_exact_suffix_anchor` | `coherent` | `atq_graph` | `atq` | `4.135e-15` | `3.997e-15` | 0 | `0.0` | `0.0` |
| `p8_utf8_and_nul_prefix` | `coherent` | `none` | `""` | `5.311e-15` | `1.332e-15` | 206 | `5.270e-15` | `0.0` |

### 3.3 1,370 次实时离散推演全量逐例与生成步 `mech/slot` 对照
对应原始数据：`data/discrete_rollouts_1370_full.csv`（**完整 1,370 例，非摘要采样**）与 `data/discrete_rollouts_1370_summary.json`。

| 套件 | 案例数/模式 | 线性 Py==C++ | 相干 Py==C++ | 每模式生成步核验 | `mech/slot/ambig` 精确一致 | 最大生成步 `|Δα|` | Python / C++ 准确率 |
| :--- | ---: | ---: | ---: | ---: | :---: | ---: | :---: |
| `OOD_1_1Hop` | 125 | `125/125` | `125/125` | 500 | `100%`（`atq_graph`: 500） | `0.0` | `100.0%` / `100.0%` |
| `OOD_2_6Hop` | 125 | `125/125` | `125/125` | 2,875 | `100%`（`atq_graph`: 2,875） | `0.0` | `100.0%` / `100.0%` |
| `OOD_3_LongCopy_CASM` | 125 | `125/125` | `125/125` | 1,424 | `100%`（`casm_span`: 1,424） | `0.0` | `100.0%` / `100.0%` |
| `OOD_7_Ambiguity_Abstain` | 125 | `125/125` | `125/125` | 125 | `100%`（`none`+`ambig`: 125） | `0.0` | `100.0%` / `100.0%` |
| `T5_3Hop_MultiStep` | 125 | `125/125` | `125/125` | 1,375 | `100%`（`atq_graph`: 1,375） | `0.0` | `100.0%` / `100.0%` |
| `OOD_6_Mod11_Historical20` | 20 | `20/20` | `20/20` | 40 | `100%`（`role_trans`:37, `casm_span`:2, `none`:1） | `0.0` | `10.0% (2/20)` / `10.0% (2/20)` |
| `Blind_40_Independent` | 40 | `40/40` | `40/40` | 470 | `100%`（`casm_span`:250, `atq_graph`:220） | `0.0` | `100.0%` / `100.0%` |
| **合计（2 模式）** | **685×2=1,370** | **`685/685`** | **`685/685`** | **6,809×2=13,618** | **`13,618 / 13,618`** | **`0.0`** | 逐字节零失配 |

### 3.4 首差异探针与 FP32 负对照记录
- **FP64 标准探针**（`logs/step2_probe_fp64.log`）：`{"fp64_semantic_equivalence": true, "first_divergence": null}`（退出码 `0`）。
- **FP32 精度退化负对照**（`logs/step2_probe_fp32_negctrl.log`）：显式注入 `precision_mode=1 (OMEGA_R2_PREC_FP32)`，探针在 `online=False, coherent_mix=False, step=9, input_byte=55 ('7'), mech="role_trans", slot_key="rt:1853"` 立即检出 `py_p_out=0.48465718478022835` vs `cpp_p_out=0.4846571852009323`（`|Δp_out| = 4.207039716597194e-10 > 1e-11`，退出码 `0`）。

## 4. Step 3 严格等价通过后的同语义独占性能复验

所有计时均在 Step 2 等价门禁 100% 通过后、持有排他锁 `/tmp/omega_v3_shared/heavy_bench.lock`、固定单线程环境变量（`OMP/OPENBLAS/MKL/NUMEXPR_NUM_THREADS=1`）、**关闭计时区日志 I/O**、预热 1 轮（丢弃）、每轮计时前手动 `gc.collect()` 且**每轮同步核验输出等价性**的条件下执行。原始逐轮数据见 `data/perf_exclusive_raw_runs.csv`（89 行原始记录）与 `data/perf_exclusive_summary.json`。

### 4.1 负载 A：`r3_scaled_4x`（与 V1 同款语料：`5,616 B` 训练 / `1,280 B` 评估 / `32 B` 生成，预热 1 轮 + 实测 9 轮）

| 阶段 | Py 中位数 (ms) | Py P95 (ms) | Py 极差 (ms) | C++ 中位数 (ms) | C++ P95 (ms) | C++ 极差 (ms) | 墙钟中位加速比 | CPU 中位加速比 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `train` | `159.3210` | `168.6213` | `12.3445` | `8.8136` | `9.2922` | `1.1056` | **`18.08x`** | `18.09x` |
| `frozen_linear_eval` | `28.4519` | `31.3995` | `4.4785` | `1.7831` | `2.1122` | `0.5206` | **`15.96x`** | `16.09x` |
| `frozen_coherent_eval` | `55.3219` | `61.3815` | `12.6215` | `2.8047` | `3.8560` | `1.7409` | **`19.72x`** | `19.73x` |
| `online_linear_eval` | `41.0953` | `42.9382` | `5.4653` | `2.3284` | `2.8600` | `0.7178` | **`17.65x`** | `17.68x` |
| `online_coherent_eval` | `70.4037` | `75.6641` | `10.9928` | `3.7532` | `3.9384` | `0.5583` | **`18.76x`** | `18.94x` |
| `autoregressive_generate_32b` | `0.7842` | `1.0701` | `0.3821` | `0.1967` | `0.3077` | `0.1755` | **`3.99x`** | `4.01x` |

### 4.2 负载 B：`locked_bilingual_doc`（真实锁定双语 Markdown：`11,907 B` 训练 / `5,258 B` 评估，预热 1 轮 + 实测 7 轮）

| 阶段 | Py 中位数 (ms) | Py P95 (ms) | Py 极差 (ms) | C++ 中位数 (ms) | C++ P95 (ms) | C++ 极差 (ms) | 墙钟中位加速比 | CPU 中位加速比 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `train` | `456.7703` | `491.8620` | `95.5695` | `75.6750` | `80.3954` | `33.5122` | **`6.04x`** | `6.08x` |
| `frozen_linear_eval` | `166.9137` | `184.7088` | `36.1742` | `25.0305` | `33.3094` | `14.1958` | **`6.67x`** | `6.69x` |
| `frozen_coherent_eval` | `290.9368` | `308.0846` | `60.4110` | `27.6879` | `38.2365` | `18.9990` | **`10.51x`** | `10.57x` |
| `online_linear_eval` | `236.8659` | `319.3269` | `112.3228` | `36.1860` | `47.1502` | `17.0728` | **`6.55x`** | `6.58x` |
| `online_coherent_eval` | `393.3993` | `417.6435` | `74.3114` | `48.3986` | `61.4728` | `26.6663` | **`8.13x`** | `8.10x` |

### 4.3 性能复验分析与口径边界说明
1. **对前序“训练约 17 倍”结论的核实**：在 V1 同款重复结构化语料 `r3_scaled_4x`（`5,616 B / 1,280 B`）上，本次独立独占 9 轮中位训练加速为 `18.08x`（内置 5 轮验证器为 `18.50x`，未改 V1 脚本 5 轮为 `19.02x`），核实了前序报告（`16.95x–17.56x`）在该特定语料上的可复现性。
2. **高熵真实双语语料的加速衰减**：在 `locked_bilingual_doc`（`11,907 B / 5,258 B`）上，训练中位加速降至 `6.04x`、评估降至 `6.55x–10.51x`。原因在于高熵 UTF-8 文本大幅提高了上下文与 `role_trans` 表的唯一键基数及桶内元素数量，而 C++ 引擎为严格复现 Python `dict` 插入序采用 `OrderedCounts`（基于 `std::vector` 线性扫描），在高基数场景下相对 Python C 层哈希字典的优势收窄。
3. **未改 V1 脚本输出字段注记**：`data/v1_script_equivalent_e2e_benchmarks.json` 为直接运行未修改的 V1 脚本所得原样文件，其内 `environment.note` 字段包含 V1 脚本硬编码的 `"Measured inside 2-vCPU KVM container..."` 字样；本次实际运行宿主机为 **WSL2 Ubuntu 24.04 + Intel Core 5 210H（12 逻辑 CPU）+ GCC 13.3.0**（真实环境元数据以 `data/perf_exclusive_summary.json` 与 `logs/step1_env_sha256_and_import.log` 为准）。
4. **严守口径**：本报告全部等价与性能结论**仅针对 Gen-18 参考计算模型（`OmegaUQMGen18`），不代表已适配 `Ω-LPM-R2`，严禁折算为 `Ω-LPM-R2` 硬件加速比**；物理功耗/能效明确标记 **`UNMEASURED`（`G5 HOLD`）**；`H01` 维持 **`HOLD`**。
