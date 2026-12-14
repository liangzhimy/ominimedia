---
description: OmniMedia Studio 项目级开发规范：每次开发完成必须自动执行 git commit 与 git push。
---
# OmniMedia Studio 项目开发规范

## 1. 交付即提交并推送（Mandatory Git Commit & Push）
- **铁律**：每次完成功能开发、缺陷修复、重构或配置变更并通过对应测试/检查后，**必须自动执行 `git add`、`git commit` 与 `git push`（同步到远端 `origin` 对应分支）**，严禁将已验证的改动仅留在本地未推送。
- **提交前自检**：
  1. 运行 `git status` 确认未误纳入运行期临时文件（如 `data/*.db`、`data/media/`、`.env`、密钥文件等）；
  2. 运行相关单元测试 / 语法检查确保代码可运行且无回归；
  3. 使用清晰规范的 Commit Message（Conventional Commits，如 `feat(...)`、`fix(...)`、`chore(...)`）；
  4. 如创建了新版本 Tag（如 `v4.0.0`），同步执行 `git push --tags`；
  5. 若因网络或权限导致推送失败，必须明确向用户汇报失败原因及待推送的分支/提交。
