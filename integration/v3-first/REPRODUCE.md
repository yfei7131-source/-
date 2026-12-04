# PROJECT Ω / Ω-H V3.0 — A06 工程集成与环境核验复现指南 (`REPRODUCE.md`)

所有命令均在 **WSL2 Ubuntu 24.04** 下执行（因六个 Worktree `.git` 指向 WSL POSIX 路径，Windows 宿主机 `git.exe` 不可直接用于操作 Worktree）。

---

## 1. 激活锁定 Conda 环境（不安装或修改任何包）

```bash
source /home/zyd/miniforge3/etc/profile.d/conda.sh
conda activate omega-rd
which python3 && python3 -V
python3 -c "import numpy; print('numpy:', numpy.__version__)"
```

预期输出：
- `/home/zyd/miniforge3/envs/omega-rd/bin/python3`
- `Python 3.11.2`
- `numpy: 2.1.3`

---

## 2. 校验 `integration/v3-first/` 全部交付物 SHA256

```bash
cd /mnt/d/ai新架构及算力硬件开发/OMEGA_A06/integration/v3-first
sha256sum -c SHA256SUMS
```

预期退出码：`0`，所有条目均输出 `OK`（包含保留原样未改动的 `START.md`）。

---

## 3. 核验 `agy/v3-a06-integration` 单目录所有权边界

```bash
cd /mnt/d/ai新架构及算力硬件开发/OMEGA_A06
git diff --name-only ce279d2560811275d3dceede29020d95a53fccff..HEAD
```

预期结果：所有输出路径均严格以 `integration/v3-first/` 开头，且不包含对根目录 `AGENTS.md` 或任何历史目录的修改，且 `integration/v3-first/START.md` 保持零改动：

```bash
git diff ce279d2560811275d3dceede29020d95a53fccff..HEAD -- integration/v3-first/START.md
```

---

## 4. 复跑环境、工具链与历史指纹校验

```bash
cd /mnt/d/ai新架构及算力硬件开发/OMEGA_A06

# 4.1 硬件与工具链
uname -a && lscpu && free -h && df -h /tmp /mnt/d
gcc --version | head -n 1 && g++ --version | head -n 1
make --version | head -n 1 && git --version && flock --version

# 4.2 历史五份 SHA256SUMS 清单校验（预期 101/101 OK）
for d in rounds/gen18 rounds/gen20 rounds/gen21-r2 hardware/h00-03-r3 hardware/h00-03-r3-v1; do
  echo "=== $d ==="
  (cd "$d" && sha256sum -c SHA256SUMS | tail -n 3)
done

# 4.3 五份锁定 Gen-18/Gen-20 源码与三份归档 ZIP 校验
sha256sum \
  rounds/gen18/src/omega_uqm_gen18.py \
  rounds/gen18/src/resource_guard_gen18.py \
  rounds/gen20/src/omega_lpm_gen20.py \
  rounds/gen20/src/preregistered_blind_suite_gen20.py \
  rounds/gen20/src/resource_guard_gen20.py \
  research-support/OMEGA_LOCKED_ORIGINAL_SOURCES.zip \
  research-support/OMEGA_GEMINI_COMMON_INPUTS.zip \
  research-archives/PROJECT_OMEGA_FULL_ARCHIVE_GEN21_R2_H00_03_R3_V1.zip
```

---

## 5. 复跑 A06 最小能力烟测（ext4 `/tmp/omega_v3_scratch/A06/`）

```bash
mkdir -p /tmp/omega_v3_scratch/A06
cd /tmp/omega_v3_scratch/A06

# 5.1 Python + NumPy
/home/zyd/miniforge3/envs/omega-rd/bin/python3 -c '
import numpy as np, time
t0 = time.clock_gettime(time.CLOCK_MONOTONIC)
rng = np.random.default_rng(20261204)
c = rng.standard_normal((64, 64)) @ rng.standard_normal((64, 64))
t1 = time.clock_gettime(time.CLOCK_MONOTONIC)
print(f"sum={c.sum():.12f} fro={np.linalg.norm(c):.12f} ms={(t1-t0)*1e3:.3f}")
'

# 5.2 C++17 严格编译 (-Wall -Wextra -Werror) + clock_gettime
cat <<'EOF' > smoke_cpp17.cpp
#include <cstdint>
#include <ctime>
#include <iostream>
#include <numeric>
#include <vector>
int main() {
    struct timespec m{}, c{};
    if (clock_gettime(CLOCK_MONOTONIC, &m) != 0) return 1;
    if (clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &c) != 0) return 2;
    std::vector<std::int64_t> v(1024);
    std::iota(v.begin(), v.end(), 1);
    std::int64_t s = std::accumulate(v.begin(), v.end(), std::int64_t{0});
    std::cout << "cpp17_sum=" << s << " mono_sec=" << m.tv_sec << "\n";
    return s == 524800 ? 0 : 3;
}
EOF
g++ -std=c++17 -O2 -Wall -Wextra -Werror smoke_cpp17.cpp -o smoke_cpp17 && ./smoke_cpp17

# 5.3 POSIX os.wait4 / clock_gettime / 私有 flock 校验（不干扰共享重负载锁）
/home/zyd/miniforge3/envs/omega-rd/bin/python3 -c '
import fcntl, os, subprocess, time
pid = os.fork()
if pid == 0:
    acc = sum((i * 3) ^ (i >> 1) for i in range(200000))
    os._exit(0 if acc else 1)
wpid, st, ru = os.wait4(pid, 0)
assert wpid == pid and os.waitstatus_to_exitcode(st) == 0
fd = os.open("/tmp/omega_v3_scratch/A06/smoke_flock.lock", os.O_CREAT | os.O_RDWR, 0o664)
fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
rc_busy = subprocess.run(["flock", "-n", "/tmp/omega_v3_scratch/A06/smoke_flock.lock", "true"]).returncode
fcntl.flock(fd, fcntl.LOCK_UN); os.close(fd)
rc_free = subprocess.run(["flock", "-n", "/tmp/omega_v3_scratch/A06/smoke_flock.lock", "true"]).returncode
assert rc_busy != 0 and rc_free == 0
print(f"PASS wait4 ru_utime={ru.ru_utime:.6f}s ru_maxrss={ru.ru_maxrss}KiB flock_busy={rc_busy} flock_free={rc_free}")
'
```

---

## 6. 一键运行六分支所有权、指纹与盲态时序审计（第一/二阶段通用）

```bash
cd /mnt/d/ai新架构及算力硬件开发/OMEGA_A06
/home/zyd/miniforge3/envs/omega-rd/bin/python3 \
  integration/v3-first/scripts/audit_v3_branches.py \
  --repo /mnt/d/ai新架构及算力硬件开发/OMEGA_A06 \
  --json-out /tmp/omega_v3_scratch/A06/branch_audit_latest.json
```

---

## 7. 同步协调看板至 ext4 主控与 D 盘只读镜像

```bash
mkdir -p /tmp/omega_v3_shared/coord /mnt/d/ai新架构及算力硬件开发/_omega_v3_coord
for f in STATE.md LOCK_PROTOCOL.md DEPENDENCY_STATE.json ENV_ADMISSION_AND_WORKTREE_AUDIT.md REPRODUCE.md SHA256SUMS; do
  cp "/mnt/d/ai新架构及算力硬件开发/OMEGA_A06/integration/v3-first/$f" /tmp/omega_v3_shared/coord/
  cp "/mnt/d/ai新架构及算力硬件开发/OMEGA_A06/integration/v3-first/$f" /mnt/d/ai新架构及算力硬件开发/_omega_v3_coord/
done
```

---

## 8. `Gen-21-R3-IC01` 跨窗口接口契约与冻结指纹只读复核（盲态安全）

```bash
cd /mnt/d/ai新架构及算力硬件开发/OMEGA_A06

# 8.1 核验全部 10 项锁定提交真实存在
for sha in \
  ce279d2560811275d3dceede29020d95a53fccff \
  d487f1d1a5e7c9c50b16d22563711aa1fb4defff \
  6c2614574acbd237eb550d40efaec8f1b86a8c1f \
  ced982d99aa706cdbc30cd511463a32e2c222bfe \
  eb5bf8b16d286205b0780a2752bdd71b647ca364 \
  b42cc3cb2c4e97e266965e1ae7229c3710daf7f6 \
  55dd9adbd71fe36fa02d444ad22b7577d60adb0c \
  a0622302327d5a0b1a807554ff4d9e032c838bdd \
  e38dfcbe48e7edb36e8de497900fd8751f248ca9 \
  e986c67268ee62e1ea1143fc205fdc3fee3c7051; do
  git cat-file -e "${sha}^{commit}" && echo "OK ${sha}"
done

# 8.2 盲态安全核对 A03 四项冻结文件在 55dd9ad 与 b42cc3c 之间 100% 字节一致（不读取盲测脚本正文）
git ls-tree -r 55dd9adbd71fe36fa02d444ad22b7577d60adb0c rounds/gen21-r3/validation/
git ls-tree -r b42cc3cb2c4e97e266965e1ae7229c3710daf7f6 rounds/gen21-r3/validation/

# 8.3 核验 IC01 相对首轮 ced982d 与主基线 ce279d2 的 100% 单目录所有权边界
git diff --name-only ced982d99aa706cdbc30cd511463a32e2c222bfe..HEAD
git diff --name-only ce279d2560811275d3dceede29020d95a53fccff..HEAD

# 8.4 校验最新 SHA256SUMS（含 IC01_INTERFACE_CONTRACT.md 与首轮零改动原始日志）
(cd integration/v3-first && sha256sum -c SHA256SUMS)

# 8.5 同步 IC01 契约与依赖锁至共享协调目录（严禁包含任何盲测题目或标签）
mkdir -p /tmp/omega_v3_shared/coord /mnt/d/ai新架构及算力硬件开发/_omega_v3_coord
for f in IC01_INTERFACE_CONTRACT.md DEPENDENCY_STATE.json STATE.md REPRODUCE.md SHA256SUMS LOCK_PROTOCOL.md ENV_ADMISSION_AND_WORKTREE_AUDIT.md; do
  cp "/mnt/d/ai新架构及算力硬件开发/OMEGA_A06/integration/v3-first/$f" /tmp/omega_v3_shared/coord/
  cp "/mnt/d/ai新架构及算力硬件开发/OMEGA_A06/integration/v3-first/$f" /mnt/d/ai新架构及算力硬件开发/_omega_v3_coord/
done
```

---

## 9. `Gen-21-R3-IC01-B`（方案 C）补充契约与不可篡改边界复核

```bash
cd /mnt/d/ai新架构及算力硬件开发/OMEGA_A06

# 9.1 验证原 IC01_INTERFACE_CONTRACT.md 相对 5ee825a8 为严格 0 字节改动
git diff 5ee825a8e964ed4b438495e6d2d0f7d9594f63af..HEAD -- integration/v3-first/IC01_INTERFACE_CONTRACT.md

# 9.2 核验 IC01-B 相对 5ee825a8 与主基线 ce279d2 的 100% 单目录所有权边界
git diff --name-only 5ee825a8e964ed4b438495e6d2d0f7d9594f63af..HEAD
git diff --name-only ce279d2560811275d3dceede29020d95a53fccff..HEAD

# 9.3 校验最新 SHA256SUMS（含 IC01_B_CONTRACT_ADDENDUM.md 及全部零改动历史文件）
(cd integration/v3-first && sha256sum -c SHA256SUMS)

# 9.4 幂等恢复 ext4 排他锁（绝不删除已有锁文件）并同步协调看板（严禁含盲测信息）
mkdir -p /tmp/omega_v3_shared/coord /tmp/omega_v3_scratch/{A01,A02,A03,A04,A05,A06} /mnt/d/ai新架构及算力硬件开发/_omega_v3_coord
[ -e /tmp/omega_v3_shared/heavy_bench.lock ] || : >> /tmp/omega_v3_shared/heavy_bench.lock
for f in IC01_B_CONTRACT_ADDENDUM.md IC01_INTERFACE_CONTRACT.md DEPENDENCY_STATE.json STATE.md REPRODUCE.md SHA256SUMS LOCK_PROTOCOL.md ENV_ADMISSION_AND_WORKTREE_AUDIT.md; do
  cp "/mnt/d/ai新架构及算力硬件开发/OMEGA_A06/integration/v3-first/$f" /tmp/omega_v3_shared/coord/
  cp "/mnt/d/ai新架构及算力硬件开发/OMEGA_A06/integration/v3-first/$f" /mnt/d/ai新架构及算力硬件开发/_omega_v3_coord/
done
```
