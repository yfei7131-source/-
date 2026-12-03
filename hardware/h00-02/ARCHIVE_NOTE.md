# H00-02 归档说明
原始二进制检查点 15,205,560 B 的直传连接中断；仓库以 zlib 无损压缩文件 `checkpoints/omega_engine_gen17_python_code.bin.zlib` 保存（544,607 B）。
从仓库根目录执行：
```sh
python hardware/h00-02/restore_checkpoint.py
cd hardware/h00-02
sha256sum -c SHA256SUMS
```
恢复后按原 REPRODUCE.md 运行。压缩文件 Git Blob: `7bde3503d0ebfc7074503ab23690ce3b6824c17c`。原始 checkpoint Git Blob: `d81d980d89a76be51a20826f30c172a09a1a4abb`；原 SHA256: `77df371c6728d0cfc08cfea219ddff57e54a01e7d02357954738e9e2bd71f70a`。本地无损往返及压缩 Blob 一致性已核验。原始 manifest 和其他23个文件保持不变；原路径二进制需先恢复，不宣称原路径已直接入库。
