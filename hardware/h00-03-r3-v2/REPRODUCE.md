# PROJECT Ω-H / H00-03-R3-V2 — Reproduction Guide

本复现指南在 **WSL2 Ubuntu 24.04** 下使用已有 Conda 环境 `omega-rd`（`Python 3.11.2`、`NumPy 2.1.3`）与系统本地 `GCC/G++ 13.3.0` 完整重现 `H00-03-R3-V2` 全部等价性与同语义性能数据，且零污染仓库历史目录。

## 1. 校验本目录归档完整性
```bash
cd /mnt/d/ai新架构及算力硬件开发/OMEGA_A04/hardware/h00-03-r3-v2
sha256sum -c SHA256SUMS
```

## 2. 准备隔离 ext4 镜像与锁定公共语料快照
```bash
source /home/zyd/miniforge3/etc/profile.d/conda.sh
conda activate omega-rd

export OMP_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export MKL_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1

REPO="/mnt/d/ai新架构及算力硬件开发/OMEGA_A04"
SCRATCH="/tmp/omega_v3_scratch/A04"
MIRROR="$SCRATCH/repo_mirror"
COMMON_SNAP="$SCRATCH/locked_common_snapshot"
REPRO_OUT="$SCRATCH/repro_out"
SHARED="/tmp/omega_v3_shared"

mkdir -p "$SHARED/coord" "$REPRO_OUT"
rm -rf "$MIRROR" "$COMMON_SNAP"
mkdir -p "$MIRROR/rounds" "$MIRROR/hardware" "$COMMON_SNAP"

cp -a "$REPO/rounds/gen18" "$MIRROR/rounds/gen18"
cp -a "$REPO/research-support" "$MIRROR/research-support"
cp -a "$REPO/hardware/h00-03-r3" "$MIRROR/hardware/h00-03-r3"
cp -a "$REPO/hardware/h00-03-r3-v1" "$MIRROR/hardware/h00-03-r3-v1"

python3 -c "import zipfile, sys; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])" \
  "$MIRROR/research-support/OMEGA_GEMINI_COMMON_INPUTS.zip" "$COMMON_SNAP"
```

## 3. 核验原始源码与锁定语料 SHA256 及真实导入路径
```bash
(cd "$MIRROR" && sha256sum -c - << 'EOF'
78567c152ca47fce2e18bd35c2f2d43ab5fc3dc1fba1e26ca4b71cd0ed18f639  rounds/gen18/src/omega_uqm_gen18.py
6e8a4d526b62ed364092d4a71ba6778ed78da22c420a298d073bc9d31a99b8db  rounds/gen18/src/resource_guard_gen18.py
4032dbbaf1a1d1918b8e8491453db71333ff208b71edc8c364e426f820cafb46  research-support/OMEGA_LOCKED_ORIGINAL_SOURCES.zip
d6151df60c91e5bf94c3325dfbfd6797b9aa4958b620ed74e7f42a61a70780a5  research-support/OMEGA_GEMINI_COMMON_INPUTS.zip
EOF
)
(cd "$COMMON_SNAP" && sha256sum -c SHA256SUMS)
(cd "$MIRROR/hardware/h00-03-r3" && sha256sum -c SHA256SUMS)
(cd "$MIRROR/hardware/h00-03-r3-v1" && sha256sum -c SHA256SUMS)

PYTHONPATH="$MIRROR/rounds/gen18/src" python3 -c \
  "import omega_uqm_gen18; print(omega_uqm_gen18.__file__)"
```

## 4. 在排他锁下运行 Step 2 实时等价性验证与探针
```bash
(
  flock -x 200
  echo "A04-repro" > "$SHARED/heavy_bench.holder"
  trap 'rm -f "$SHARED/heavy_bench.holder"' EXIT

  # 4.1 原始 R3 一键严格验证（编译 + ASan/UBSan 10/10 + G3 7/7 + 原始 Gen-18 严格校验）
  cd "$MIRROR/hardware/h00-03-r3"
  make clean
  python3 src/run_all.py --gen18-root ../../rounds/gen18 --strict

  # 4.2 原 V1 补充验证脚本（指向锁定语料快照）与 FP64/FP32 首差异探针
  cd "$MIRROR/hardware/h00-03-r3-v1"
  python3 tests/test_h00_03_r3_v1_oracle_parity.py \
    --gen18-root ../../rounds/gen18 \
    --r3-root ../h00-03-r3 \
    --common-root "$COMMON_SNAP" \
    --out-dir "$REPRO_OUT/v1"

  python3 tests/repro_minimal_first_divergence_probe.py \
    --gen18-root ../../rounds/gen18 --r3-root ../h00-03-r3

  python3 tests/repro_minimal_first_divergence_probe.py \
    --gen18-root ../../rounds/gen18 --r3-root ../h00-03-r3 --inject-fp32-control

  # 4.3 V2 全量 1,370 离散推演与逐步 mech/slot 核验
  python3 "$REPO/hardware/h00-03-r3-v2/scripts/run_h00_03_r3_v2_full_audit.py" \
    --gen18-root "$MIRROR/rounds/gen18" \
    --r3-root "$MIRROR/hardware/h00-03-r3" \
    --common-root "$COMMON_SNAP" \
    --out-dir "$REPRO_OUT/v2" \
    --skip-bench
) 200>"$SHARED/heavy_bench.lock"
```

## 5. 仅在 Step 4 全部退出码 `0` 后执行 Step 3 独占同语义性能复验
```bash
(
  flock -x 200
  echo "A04-repro-bench" > "$SHARED/heavy_bench.holder"
  trap 'rm -f "$SHARED/heavy_bench.holder"' EXIT

  python3 "$REPO/hardware/h00-03-r3-v2/scripts/run_h00_03_r3_v2_full_audit.py" \
    --gen18-root "$MIRROR/rounds/gen18" \
    --r3-root "$MIRROR/hardware/h00-03-r3" \
    --common-root "$COMMON_SNAP" \
    --out-dir "$REPRO_OUT/v2" \
    --bench-only \
    --warmup 1 \
    --repeats-r3 9 \
    --repeats-bilingual 7
) 200>"$SHARED/heavy_bench.lock"
```

所有数值与离散结果需满足：`|Δp_out| ≤ 1e-11`、`|Δα| ≤ 1e-11`、`|ΔBPC| ≤ 1e-10`、`L1 ≤ 1e-10`、低概率尾部相对误差 `≤ 1e-8`、`1,370/1,370` 离散输出与 `13,618/13,618` 生成步 `mech/slot` 零失配、`FP32` 负对照在第 9 步检出偏差。
