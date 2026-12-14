---
trigger: always_on
description: 每次开发完成并验证通过后，自动执行 git commit 与 git push 同步至远端仓库。
---
# 自动 Commit & Push 规则

每次完成代码开发、问题修复、文档或配置更新并通过验证后，必须按以下流程自动收尾：

1. 检查 `git status` 与 `git diff`，确认仅包含本次任务预期改动，不提交密钥、数据库或临时产物。
2. 执行 `git add` 与语义化 `git commit`（Conventional Commits 风格）。
3. 立即执行 `git push` 将当前分支（及新增的发布 Tag，如有）推送至远端 `origin`。
4. 在回复中简要列出提交哈希与推送状态。
