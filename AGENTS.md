# Wilds Dance Studio

2026-12-15

- `autorun/` 是 REFramework Lua 插件，入口为 `WildsDanceStudio.lua`。两个 C++ 插件在 `native/`，使用 CMake 构建。离线转换和打包在 `tools/`，Python 测试在 `tests/`。
- `profiles/` 存放配置，`fixtures/` 保存样本和历史实机记录，`probes/` 存放探针，`docs/` 和 `.learnings/` 记录历史决策。
- 按改动范围选择测试，可用 `python -m unittest discover -s tests -p "test_<模块>.py"`。区分离线数值、游戏内读回与视觉验收。
- 工作区与游戏安装目录分开。分析时保留原始报告，部署时核对脚本及其输入所属版本。

## 仓库协作

- 先读 README 和相关文档。开发以 dev 为基础，main 保留验证过的版本。用 Conventional Commits 提交独立改动，不自动创建议题或发布版本。
- 参照 docs/development.md 从源码构建并验证。提交前检查暂存差异，执行 `git diff --cached --check` 与 `python scripts/audit_repository.py --staged`。
- 资源只提交 tools/package_player.py 的 base_assets 清单内的舞台、Kawaii 姿势和 Kawaikute Gomen - Full。保留原始 ReadMe 和署名，禁止公开再分发。
- MEMORY.md、.learnings、个人配置、其他曲库和游戏资源、实机记录和编译产物只保留本地。tests/rigs 只存测试用的骨骼结构与变换，不含模型或会话数据。
