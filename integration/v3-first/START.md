# Antigravity 首轮启动说明
1. 在已授权 GitHub 的本地仓库执行 git fetch origin；确认 main 当前发布提交，工作区干净。不要覆盖本地未提交变更。
2. 在 Antigravity 选择项目仓库根目录，分别以 New Worktree 模式启动6个独立窗口；若当前版本没有该功能，可用 git worktree add -b <branch> <new-directory> <release-commit> 手动建立，分别打开各目录。不要混用同一工作树。项目规则 AGENTS.md 自动加载支持情况见官方文档：https://antigravity.google/docs/rules/
3. 每个窗口读取 AGENTS.md、TASK_MATRIX.md、FILE_OWNERSHIP.md、GATE_MATRIX.md 和自己唯一任务卡 .agents/tasks/0N-*.md。任务卡不是自动注册的自定义Agent定义。
4. A06先检查环境及计时协调；A01/A02/A03/A04/A05可同时开展静态工作。测量按排程逐个执行，等待依赖时提交准备成果并停止，不空转。每个窗口只推自己的分支，给出commit；不直接push main。GPT审核后统一合入。
5. 若电脑内存或CPU不足，先启A02/A04/A06，后启A01/A03/A05；并行窗口不等于同时满负荷运行。
本文件只是启动说明，尚未验证用户电脑上的 Antigravity、WSL、Git授权及资源情况。
