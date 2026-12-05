# PROJECT Ω-H｜H00-CPU-P01 复现指南（REPRODUCE.md）

本指南用于在 WSL2 Ubuntu 24.04 (`omega-rd` Conda 环境，GCC/G++ 13.3.0，Python 3.11) 下完整复现 `H00-CPU-P01` 的基线校验、轻量化单线程编译、ASan/UBSan 单元测试及相对锁定 `omega_lpm_r2.py` 的 Python 参考差分验证。

> **约束提示**：本脚本严格服从 `A06 LOCK_PROTOCOL.md`（排他锁 `/tmp/omega_v3_shared/heavy_bench.lock`）与单线程限制，**不包含任何性能计时、吞吐压测或并行满核编译**；编译产物仅写入 `/tmp/omega_v3_scratch/A05/cpu_p01_build/`，不污染 Git 工作区。

---

## 1. 环境与基线核验

```bash
cd /mnt/d/ai新架构及算力硬件开发/OMEGA_A05

# 核验分支与锁定基线 SHA256SUMS（只读）
git rev-parse --abbrev-ref HEAD
git rev-parse HEAD
(cd rounds/gen21-r2 && sha256sum -c SHA256SUMS)
(cd hardware/h00-lpm-r2-workload && sha256sum -c SHA256SUMS)
(cd hardware/h00-lpm-r2-workload/pre02 && sha256sum -c SHA256SUMS)
(cd hardware/h00-lpm-r2-workload/cpu_p01 && sha256sum -c SHA256SUMS)
```

预期全部 `OK`（`rounds/gen21-r2`: 27/27；`h00-lpm-r2-workload`: 27/27；`pre02`: 9/9；`cpu_p01`: 全量 `OK`）。

---

## 2. 一键执行轻量化编译、C++ 单元测试与 Python 差分验证

```bash
cd /mnt/d/ai新架构及算力硬件开发/OMEGA_A05
bash hardware/h00-lpm-r2-workload/cpu_p01/scripts/build_and_test.sh
```

脚本按顺序执行以下 5 个确定性阶段（全部单线程、`< 10 s`）：

1. **头文件三标准语法检查**：`gcc -std=c11`、`g++ -std=c++17`、`g++ -std=c++20`（`-fsyntax-only -Wall -Wextra -Werror`）校验 `include/omega_lpm_r2_cpu_abi_v1.h`。
2. **共享库构建**：`g++ -std=c++17 -O2 -fno-fast-math -fPIC -shared -Wall -Wextra -Werror` 构建 `/tmp/omega_v3_scratch/A05/cpu_p01_build/libomega_lpm_r2_p01.so`，并逐源文件执行 `-std=c++20 -fsyntax-only` 验证双标准兼容。
3. **C++ 确定性单元测试（标准）**：编译并运行 `tests/test_wp01_wp02_unit.cpp`（预期 `5/5 PASS`）。
4. **C++ 确定性单元测试（ASan + UBSan）**：启用 `-fsanitize=address,undefined` 与 `ASAN_OPTIONS=detect_leaks=1:halt_on_error=1`、`UBSAN_OPTIONS=print_stacktrace=1:halt_on_error=1` 复跑全部 5 组测试（预期 `5/5 PASS`，零泄漏、零 UB）。
5. **Python 参考差分验证**：在 `omega-rd` 环境下运行 `tests/verify_wp01_wp02_vs_python.py`，通过 `ctypes` 将 `libomega_lpm_r2_p01.so` 与未修改的 `rounds/gen21-r2/src/omega_lpm_r2.py` 逐项比对（预期 `6/6 PASS`，零计时循环）。

---

## 3. 预期输出与日志位置

- 编译与 C++ 单元测试（含 ASan/UBSan）原始日志：`hardware/h00-lpm-r2-workload/cpu_p01/logs/build_and_cpp_unit.log`
- Python 参考差分验证原始日志：`hardware/h00-lpm-r2-workload/cpu_p01/logs/python_diff_verify.log`
- 基线与锁定清单校验日志：`hardware/h00-lpm-r2-workload/cpu_p01/logs/step0_baselines_and_sha256.log`
