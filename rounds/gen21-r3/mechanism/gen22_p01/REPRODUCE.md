# PROJECT Ω｜Gen-22-P01 (A01) — REPRODUCE

本说明用于单线程、零副作用、可完全复现 `Gen-22-P01` 的确定性不变量测试与既有 dev 集操作数验证。

## 1. 环境与隔离前提

- **工作树**: `/mnt/d/ai新架构及算力硬件开发/OMEGA_A01`（分支 `agy/v3-a01-mechanism`）
- **Python 环境**: WSL2 `Ubuntu-24.04` 下的 `omega-rd`（`/home/zyd/miniforge3/envs/omega-rd/bin/python`，Python `3.11.2`）
- **共享锁检查**: 执行前先确认 `/tmp/omega_v3_shared/heavy_bench.holder` 不存在或为 `IDLE`（禁止干扰 `A03`）。
- **零字节码污染**: 始终携带 `PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1` 与 `python -B`，防止在只读目录 `rounds/gen21-r2/` 生成 `__pycache__`。

## 2. 复现步骤

```bash
cd /mnt/d/ai新架构及算力硬件开发/OMEGA_A01

# 0. 检查共享资源锁
if [ -e /tmp/omega_v3_shared/heavy_bench.holder ]; then
  grep -Eq '^(IDLE|HOLDER=IDLE)' /tmp/omega_v3_shared/heavy_bench.holder || exit 1
fi

PYBIN="/home/zyd/miniforge3/envs/omega-rd/bin/python"

# 1. 运行 10 项确定性不变量、置换不变性、拒识语义、100损坏宏隔离与失败边界测试
PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 "$PYBIN" -B \
  rounds/gen21-r3/mechanism/gen22_p01/tests/test_lm_egbs_invariants_and_falsification.py

# 2. 运行既有 dev 集（wake_seed=2026, val_seed=9001, 合成 S1–S5）确定性操作数与工作量验证
#    注：仅输出操作数与工作量单位，严禁冒充真实 CPU 毫秒时间！
PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 "$PYBIN" -B \
  rounds/gen21-r3/mechanism/gen22_p01/scripts/run_p01_dev_verification.py

# 3. 核验 SHA256 清单与历史冻结目录零改动
(cd rounds/gen21-r3/mechanism/gen22_p01 && sha256sum -c SHA256SUMS)
(cd rounds/gen21-r3/mechanism/gen22_pre01 && sha256sum -c SHA256SUMS)
(cd rounds/gen21-r3/mechanism && sha256sum -c SHA256SUMS)
(cd rounds/gen21-r2 && sha256sum -c SHA256SUMS)
```

## 3. 预期输出核对

- `test_lm_egbs_invariants_and_falsification.py`：`ALL 10/10 DETERMINISTIC LM-EGBS INVARIANT & NEGATIVE TESTS PASSED`。
- `run_p01_dev_verification.py`：在 `op_budget = 1800` 上复现 `A0 = 55.70%`、`A1 = 58.23%`、`M3_RO_Only = 70.89%`、`M3_Full_lam020 = 83.54%`、`M3_Full_lam035 = 84.81%`、`D = 82.28%`（零误答），`sleep_eval_ops = 898`，`S3` 在 `op_budget >= 600` 退化 `0.0 pp`（而在极紧 `op_budget = 300` 暴露 `FB1` 悬崖 `-50.0 pp`）。
- 全部四份 `SHA256SUMS` 均 `100% OK`。
