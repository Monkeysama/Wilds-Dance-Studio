# 贡献指南

从 `dev` 创建短期分支，例如 `feat/camera` 或 `fix/import`。合并请求说明问题、行为变化、验证方式和仍未验证的部分。通过验证的版本进入 `main`。不要直接提交游戏目录内容。

每个独立改动使用一条 Conventional Commit，提交标题例如 `fix(camera): 保留暂停时的机位`。冒号和空格使用 ASCII 字符。运行 `git config --local core.hooksPath .githooks` 可启用提交标题检查。

提交前查看 `git diff --cached`，执行 `git diff --cached --check` 和 `python scripts/audit_repository.py --staged`。按[开发说明](docs/development.md)运行相关测试。游戏内画面和多人联机需要单独验证。

仅提交基础包清单中的舞台、Kawaii 姿势和《Kawaikute Gomen - Full》。保留原始署名和使用说明。不要提交项目记忆、私有样本、实机记录、个人路径、其他曲目或插件二进制。涉及本机样本的回归请注明条件和结果。
