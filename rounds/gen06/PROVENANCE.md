# 原始文件与可复现性

来源：用户上传《新架构（第六轮输出）.zip》。原始文件的 SHA-256 已在本次同步时本地计算。以下是原始资产清单；其中 ricp_v6_pytorch.py 已原样入库（Git blob SHA-1 与本地原始文件一致：8c47961c6b070446415c5154cfaa8bb30d510f44），其他四项原始文件待完整归档。本目录的研究提炼及 CSV 不是原始文件的逐字副本。

| 原始文件 | 字节数 | SHA-256 |
| --- | ---: | --- |
| project_omega_gen6_report.md | 13484 | aeaab85405a25488311e695d03a9f6c9285342553404a2f614c11b54528f0126 |
| gen6_raw_logs.json | 52942 | afda1d9a0a99d8c595358a60f36fc9b8e345d5321a48712ec990ddc41970764f |
| ricp_v6_experiments.py | 57499 | 66567467e014acf1ed6635e02eb46ce20c4f856ccf85c66cc0bf321167eb1cc3 |
| ricp_v6_pytorch.py | 7096 | dcf9c3ef16f7192af5b0653de030bc1dbd8f93b7b6c1e33719234d3e82430270 |
| 835e6c0e-33ad-4d3d-acab-6bdc25df999c.png | 96477 | 019d61f2e2a1a270b50729ce0c91cd9cf3dea0f57898916443c119e19d07e42f |

原始报告将图称为 project_omega_gen6_results.png，实际 ZIP 中是 UUID 文件名。

日志环境 Python 3.11.2、NumPy 2.1.3、2 CPUs；NumPy 引擎依赖 matplotlib；原脚本 OUT_DIR 为 Gemini 工作环境绝对路径，移植时应参数化且保留原始文件。
缺少 gen5_open_corpus.txt（报告所列 SHA-256: 735b794c2bbbaf25f04feb0ca0f83b4744d39ccc4828832ba6759ff01c30c947）以及 gen6_parity_golden.npz；不能将其视为已提交或已复现。完整补录后执行原脚本并记录版本、环境、种子、日志和对比结果；PyTorch parity 命令为 python3 ricp_v6_pytorch.py --verify-parity gen6_parity_golden.npz。原始代码中的未初始化 torch.empty 参数需要加载 golden 权重或正确初始化才能用于训练。

第一至第五轮原始资料未纳入本次同步。
