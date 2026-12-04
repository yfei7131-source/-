# PROJECT Ω-H / H00-03-R3-V1 — 原始 Gen-18 Oracle 补充验证报告

## 1. 原始源码来源、恢复路径与指纹核验

本次验证从用户提供的公共科研基线包 `OMEGA_GEMINI_COMMON_INPUTS.zip`（SHA256：`d6151df60c91e5bf94c3325dfbfd6797b9aa4958b620ed74e7f42a61a70780a5`）及上一轮硬件交付包 `PROJECT_OMEGA_H_H00_03_R3.zip`（SHA256：`2ef761708f96ef27d5a7aa4a292087999d1779eec22fe3b6b35e13bcb17e70eb`）原样解包至工作区 `/home/spark/omega_h00_03_r3_v1_workspace`，完整保留仓库目录层级，零修改任何原始源码或 C++ 引擎实现：

- **原始 Gen-18 主模型**：
  - 实际绝对路径：`/home/spark/omega_h00_03_r3_v1_workspace/rounds/gen18/src/omega_uqm_gen18.py`
  - 运行时 `mod.__file__`：`/home/spark/omega_h00_03_r3_v1_workspace/rounds/gen18/src/omega_uqm_gen18.py`
  - 期望 SHA256：`78567c152ca47fce2e18bd35c2f2d43ab5fc3dc1fba1e26ca4b71cd0ed18f639`
  - 实测 SHA256：`78567c152ca47fce2e18bd35c2f2d43ab5fc3dc1fba1e26ca4b71cd0ed18f639`（**EXACT MATCH**）
- **原始 Gen-18 资源守卫**：
  - 实际绝对路径：`/home/spark/omega_h00_03_r3_v1_workspace/rounds/gen18/src/resource_guard_gen18.py`
  - 期望 SHA256：`6e8a4d526b62ed364092d4a71ba6778ed78da22c420a298d073bc9d31a99b8db`
  - 实测 SHA256：`6e8a4d526b62ed364092d4a71ba6778ed78da22c420a298d073bc9d31a99b8db`（**EXACT MATCH**）
- **运行环境与依赖**：
  - 操作系统与内核：`Linux-6.12.105+-x86_64-with-glibc2.36`（2 vCPU `Intel(R) Xeon(R) Platinum 8481C`，KVM 容器）
  - Python 解释器：`/usr/bin/python3`（`Python 3.11.2 (main, Oct  7 2026, 12:35:07) [GCC 12.2.0]`）
  - 第三方 Python 依赖：仅 `numpy==2.1.3`（其余 `json`, `math`, `collections`, `pathlib`, `resource`, `tracemalloc` 等均为标准库）
  - C++ 编译器：`g++ (Debian 12.2.0-14+deb12u1) 12.2.0`（编译产物 `src/libomega_engine_v2_r2.so` SHA256：`145b4e8c67185316ae0538ad23ac7d73881d7c2a5e6ebe13256786e1ca9b0d3d`）

## 2. 实际调用命令与退出码

所有命令均在未修改 R3 `Makefile`、`src/omega_engine_v2_r2.cpp` 与 `src/verify_against_original_gen18.py` 的前提下直接执行（详见 `logs/`）：

| 阶段 | 工作目录 | 实际执行命令 | 退出码 | 日志文件 |
| :--- | :--- | :--- | :---: | :--- |
| 步骤一：指纹与环境核验 | `/home/spark/omega_h00_03_r3_v1_workspace` | `sha256sum -c SHA256SUMS`（公共包 5/5 + R3 包 17/17） | `0` | `logs/step1_sha256_and_env.log` |
| 步骤二：构建与 G3 必要回归 | `.../hardware/h00-03-r3` | `make clean && make all && make asan && python3 tests/test_h00_03_r3_suite.py` | `0` | `logs/step2_make_and_g3_regression.log` |
| 步骤二：直接运行现有验证器 | `.../hardware/h00-03-r3` | `python3 src/verify_against_original_gen18.py --gen18-root ../../rounds/gen18 --strict` | `0` | `logs/step2_verify_original_gen18_strict.log` |
| 步骤二：一键全流程复核 | `.../hardware/h00-03-r3` | `python3 src/run_all.py --gen18-root ../../rounds/gen18 --strict` | `0` | `logs/step2_run_all_strict.log` |
| 步骤三：补充全量数据导出与边界回归 | `.../hardware/h00-03-r3-v1` | `python3 tests/test_h00_03_r3_v1_oracle_parity.py --gen18-root ../../rounds/gen18 --r3-root ../h00-03-r3 --common-root ../.. --out-dir data` | `0` | `logs/step3_v1_supplementary_parity.log` |
| 步骤三：首差异探针（标准 FP64） | `.../hardware/h00-03-r3-v1` | `python3 tests/repro_minimal_first_divergence_probe.py --gen18-root ../../rounds/gen18 --r3-root ../h00-03-r3` | `0` | `logs/step3_v1_supplementary_parity.log` |
| 步骤三：首差异探针（FP32 负对照自检） | `.../hardware/h00-03-r3-v1` | `python3 tests/repro_minimal_first_divergence_probe.py --gen18-root ../../rounds/gen18 --r3-root ../h00-03-r3 --inject-fp32-control` | `0` | `logs/step3_v1_supplementary_parity.log` |

## 3. 预注册 FP64 容差与实际计算语义等价性结果

### 3.1 预注册 FP64 容差阈值
- 单步输出概率绝对误差上限 `step_prob_abs_tol`：`1e-11`
- 序列平均 BPC 绝对误差上限 `bpc_abs_tol`：`1e-10`
- MDL-Bayes 门控权重 `α` 绝对误差上限 `alpha_abs_tol`：`1e-11`
- 256 维全分布 L1 范数误差上限 `dist_l1_tol`：`1e-10`
- 低概率尾部（`p < 1e-4`）相对误差上限 `low_tail_rel_tol`：`1e-8`

### 3.2 四模式逐步概率与内部状态轨迹对照（`data/state_trajectories_r3_320x4.csv` & `data/state_trajectories_bilingual_summary.json`）

同时核验了 `OmegaUQMGen18.eval_bpc()` 公开接口返回值与非侵入式逐步追踪器的一致性（差值 `< 1e-15`），并与 C++ `omega_r2_eval_bpc` 逐步比对 `(mech, slot_key, alpha, h_ptr, p_lit, p_ptr, p_out)`：

| 语料集 | 模式 | 步数 | Python BPC | C++ BPC | `|ΔBPC|` | 最大单步 `|Δp_out|` | 最大单步 `|Δα|` | 首差异 |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| R3 预注册语料 | `frozen_linear` | 320 | `1.7582124548140186` | `1.7582124548140186` | `0.0` | `1.110e-16` | `4.163e-17` | `None` |
| R3 预注册语料 | `frozen_coherent` | 320 | `1.7232130278628860` | `1.7232130278628859` | `2.220e-16` | `6.217e-15` | `4.163e-17` | `None` |
| R3 预注册语料 | `online_linear` | 320 | `1.6987255542060695` | `1.6987255542060695` | `0.0` | `3.331e-16` | `5.551e-16` | `None` |
| R3 预注册语料 | `online_coherent` | 320 | `1.6656940695821140` | `1.6656940695821139` | `2.220e-16` | `7.327e-15` | `7.772e-16` | `None` |
| 真实双语技术文档 | `frozen_linear` | 5,258 | `5.2926803678955290` | `5.2926803678955290` | `0.0` | `1.110e-16` | `1.388e-17` | `None` |
| 真实双语技术文档 | `frozen_coherent` | 5,258 | `5.1905357735947940` | `5.1905357735947940` | `0.0` | `2.887e-15` | `1.388e-17` | `None` |
| 真实双语技术文档 | `online_linear` | 5,258 | `3.8283458942090380` | `3.8283458942090380` | `0.0` | `1.110e-16` | `5.551e-17` | `None` |
| 真实双语技术文档 | `online_coherent` | 5,258 | `3.8079504650036440` | `3.8079504650036440` | `0.0` | `3.775e-15` | `2.567e-16` | `None` |
| 紧容量 LRU + CASM>64 溢出 | `online_coherent` | 7,666 | `0.8092440791801004` | `0.8092440791801004` | `0.0` | `< 1e-14` | `< 1e-15` | `None` |

在真实双语技术文档 `online_coherent` 模式的 5,258 步中，全部 7 类路由机制均被实际激活并精确对齐：`exact_2`（1,278 步）、`role_trans`（1,385 步）、`none`（1,023 步）、`exact_4`（963 步）、`exact_3`（538 步）、`casm_span`（42 步）、`atq_graph`（29 步）。此外验证了 CPython 3.11 元组哈希 `hash(pat) & 0xFFFF`（含 `\x00` 对应的 `-1 -> -2` 特例）在不同 `PYTHONHASHSEED` 下完全确定且与 C++ `cpython311_tuple_hash` 完全一致。

### 3.3 256 维概率向量、低概率尾部与检查点重载（`data/probability_vectors_256d.json`）

对覆盖代码前缀、CASM 跨度复制、CASM 终止符、ATQ 多跳图、ATQ 歧义弃权、未登录词尾部、精确后缀锚点及中文 UTF-8/NUL 字节的 8 组提示词（线性与相干共 16 组 256 维分布）：
- 最大全分布 L1 误差：线性 `6.761e-15`，相干 `5.990e-15`（远低于 `1e-10`）。
- `< 1e-4` 低概率尾部最大相对误差：`3.306e-15`（远低于 `1e-8`）。
- 二进制检查点保存并重新加载后 256 维分布 L1 误差：`0.0`。

### 3.4 离散生成与拒识套件（`data/discrete_outputs_685x2.json`）

| 测试套件 | 案例数 | 线性模式 Py==C++ | 相干模式 Py==C++ | Python 准确率 | C++ 准确率 |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `OOD_1_1Hop` | 125 | `125/125` | `125/125` | `100.0%` | `100.0%` |
| `OOD_2_6Hop` | 125 | `125/125` | `125/125` | `100.0%` | `100.0%` |
| `OOD_3_LongCopy_CASM` | 125 | `125/125` | `125/125` | `100.0%` | `100.0%` |
| `OOD_7_Ambiguity_Abstain` | 125 | `125/125` | `125/125` | `100.0%` | `100.0%` |
| `T5_3Hop_MultiStep` | 125 | `125/125` | `125/125` | `100.0%` | `100.0%` |
| `OOD_6_Mod11_Historical20` | 20 | `20/20` | `20/20` | `10.0%` (`2/20`) | `10.0%` (`2/20`) |
| `Blind_40_Independent` | 40 | `40/40` | `40/40` | `100.0%` | `100.0%` |
| **合计** | **685** | **`685/685`** | **`685/685`** | — | — |

注：`OOD_6_Mod11_Historical20` 在原始 `OmegaUQMGen18` 类中本身未接入独立模算术搜索器，原始模型准确率为 `2/20 (10%)`，C++ 引擎在全部 20 例上逐字节复现相同的成功与错误输出（详见 `data/discrete_outputs_685x2.json`）。

## 4. 首差异核查与负对照探针验证

- **FP64 标准模式首差异**：`None`（零差异，无需进入情况 B 修复或启动 `H00-03-R4`）。
- **探针有效性负对照（`--inject-fp32-control`）**：为证明首差异探针并非恒真通过，显式将 C++ 评估精度切为 `OMEGA_R2_PREC_FP32 (1)` 时，`tests/repro_minimal_first_divergence_probe.py` 立即在第 `9` 步（字节 `55` `'7'`，`mech="role_trans"`, `slot_key="rt:1853"`）捕获首个超出 `1e-11` 容差的概率偏差（`py_p_out=0.48465718478022835` vs `cpp_p_out=0.4846571852009323`, `|Δp|=4.207e-10`）。

## 5. G1–G3 满足后的最小必要等价端到端性能验证（`data/equivalent_e2e_benchmarks.json`）

在 G1、G2、G3 均实测通过后，基于现有验证器内置基准与补充计时记录 5 轮中位耗时（训练 5,616 B / 评估 1,280 B，单线程端到端等价配置）：

| 阶段 | Python Gen-18 中位耗时 | C++ V2.2 中位耗时 | 补充脚本中位加速比 | 内置验证器中位加速比 |
| :--- | ---: | ---: | ---: | ---: |
| `train_bytes` / `omega_r2_train` | `212.7184 ms` | `12.1173 ms` | `17.56x` | `16.95x` |
| `eval_bpc`（冻结线性） | `39.9931 ms` | `2.2093 ms` | `18.10x` | `17.24x` |
| `eval_bpc`（冻结相干） | `70.4051 ms` | `3.7357 ms` | `18.85x` | `18.50x` |
| `eval_bpc`（在线相干） | `93.9695 ms` | `5.3275 ms` | `17.64x` | `17.57x` |
| `generate` / `rollout`（32 B） | `0.7879 ms` | `0.0987 ms` | `7.98x` | `4.52x` |

物理能耗在当前虚拟化容器内无硬件传感器支持，如实保持 **能耗尚未实测（G5 HOLD）**。
