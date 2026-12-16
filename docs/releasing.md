# 构建与发布

分支推送和手动运行 **Player checks** 都会生成两个构建产物。下载后先解压 GitHub 的外层 ZIP。PR 只构建核心包。

- `player-base` 内的 `Wilds-Dance-Studio-v版本号-base.zip` 是安装用基础包，保留 7 天。包含核心包、11 座舞台、85 个 Kawaii 姿势、《Kawaikute Gomen - Full》和音频组件。
- `player-core` 包含播放器脚本、REFF 页面、导入和联机插件、校准资料与第三方声明。

各包均包含 `reframework/reff/plugins/monkeysama.wds/`，REFF 运行时由玩家自行安装。发布前将 `web/manifest.json` 的 `version` 与播放器版本对齐。

基础包从 [MHWS-Voice-Controller 发布页](https://github.com/Monkeysama/MHWS-Voice-Controller/releases) 下载指定版本，校验 SHA-256 后仅取 `reframework/plugins/REFAudio.dll` 和 `reframework/data/REFAudio/REFAudio_BASS.dll`。更新依赖时一起修改 `tools/package_player.py` 的 `VOICE_VERSION` 和 `VOICE_SHA256`。下载或校验失败会中止打包。

在私有仓库发布前同步 `player_panel.lua` 中的版本号，确认 main 上的检查通过。给同一提交推送匹配的 `v主版本.次版本.修订号` 标签会触发 **Tag release**。发布流程优先使用 main 推送检查成功后生成的 `player-base`，只接受与标签指向同一提交且未过期的包。找不到匹配的包时会重新运行 **Player checks**。两条路径都会核对包名中的版本号，只发布基础包。

不要移动已发布的标签。《Kawaikute Gomen - Full》原始 ReadMe 禁止再分发，未经授权请勿公开仓库或转发安装包。

## 本机打包

按[开发说明](development.md)执行 `scripts/check.ps1` 生成插件和核心包，再运行以下命令生成与 GitHub 相同内容的基础包。

```powershell
python -B -m tools.package_player native/build/Release/WDSImport.dll --link native/build/Release/WDSLink.dll --base
```

本机完整包沿用 `python -B -m tools.package_player`，还需要本地插件、《Halloween Devil》和配套背景。完整包和独立的 K-pop 舞蹈包均不进入 GitHub Release。
