# 构建与发布

`scripts/check.ps1` 在 Windows 上生成 `dist/Wilds-Dance-Studio-v版本号-core.zip`。核心包包含本仓库构建的导入插件、联机插件、Lua 及校准资料，不含音乐后端、舞台和示例曲目。提交和 PR 会运行检查；手动运行 Player checks 可下载同样的构建产物。

正式发布前同步 `player_panel.lua` 中的版本号，确认 main 上的检查通过。推送匹配的 `v主版本.次版本.修订号` 标签才会触发 Tag release，版本与 ZIP 名不匹配时不会发布。不要移动已发布的标签。

本机完整安装包使用 `python -B -m tools.package_player`。它需要本地 `natives/`、`release/` 及 Halloween Devil 背景目录。可用首个位置参数和 `--link` 指定新构建的两个插件。原始样本另有再分发限制，完整包不进入 CI 或 GitHub Release。
