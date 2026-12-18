# 构建与发布

分支推送和手动运行 **Player checks** 都会生成两个构建产物。下载后先解压 GitHub 的外层 ZIP。PR 只构建核心包。

- `player-base` 内的 `Wilds-Dance-Studio-v版本号-base.zip` 是安装用基础包，保留 7 天。包含核心包、11 座舞台、85 个 Kawaii 姿势、《Kawaikute Gomen - Full》和音频组件。
- `player-core` 包含播放器脚本、REFF 页面、导入和联机插件、校准资料与第三方声明。

各包均包含 `reframework/reff/plugins/monkeysama.wds/`，REFF 运行时由玩家自行安装。发布前将 `web/manifest.json` 的 `version` 与播放器版本对齐。

基础包从 [MHWS-Voice-Controller 发布页](https://github.com/Monkeysama/MHWS-Voice-Controller/releases) 下载指定版本，校验 SHA-256 后仅取 `reframework/plugins/REFAudio.dll` 和 `reframework/data/REFAudio/REFAudio_BASS.dll`。更新依赖时一起修改 `tools/package_player.py` 的 `VOICE_VERSION` 和 `VOICE_SHA256`。下载或校验失败会中止打包。

发布前同步 `player_panel.lua` 中的版本号，确认 main 上的检查通过。给同一提交推送匹配的 `v主版本.次版本.修订号` 标签会触发 **Tag release**。发布流程优先使用 main 推送检查成功后生成的 `player-base`，只接受与标签指向同一提交且未过期的包。找不到匹配的包时会重新运行 **Player checks**。两条路径都会核对包名中的版本号，只发布基础包。

不要移动已发布的标签。《Kawaikute Gomen - Full》原始 ReadMe 禁止再分发，未经授权请勿公开仓库或转发安装包。

## Nexus Mods 同步

**Tag release** 创建 GitHub Release 后直接调用 [Sync Nexus Mods](../.github/workflows/nexus.yml)。通过 GitHub 网页发布正式版时，请在发布前附上同名基础包。同步任务根据标签下载 `Wilds-Dance-Studio-v版本号-base.zip`，核对 GitHub 提供的 SHA-256，再更新 [Nexus Mods 主文件](https://www.nexusmods.com/monsterhunterwilds/mods/5629?tab=files)及页面版本号。草稿、预发行版、相同或更旧的版本不会上传。保留旧版下载和独立的 K-pop 包，页面介绍和镜像由作者维护。

在 GitHub 发布说明中用单独一行 `## English` 标记英文部分。同步范围到下一个同级或更高级标题为止，包含英文小节和安装说明，略过含中文的行和双语导航。建议每条变更单独一行，不要引用中文部分的表格。

新文件发布成功后，工作流把英文内容写入对应版本的 Nexus 更新日志。自动生成的说明没有英文小节时会跳过，之后编辑当前 GitHub 正式版并保存即可补同步，无需重新上传安装包。Nexus 接口只支持追加，同版已有日志时保留原文，后续修订请在 Nexus 编辑。

上传使用 `nexus` 环境的 `NEXUS_API_KEY`，仅允许 `main` 分支和 `v*.*.*` 标签使用该环境。目标是基础包的固定文件 ID `8629041`，各版本的下载 ID 会变化。

如果 GitHub 已发布但尚未传输文件，或只需补英文日志，在 **Actions → Sync Nexus Mods → Run workflow** 选择 `main`，即可补同步 GitHub 标为 Latest 的正式版。

如果日志显示 `Multipart upload completed`，但确认上传或创建版本失败，使用 **Actions → Tag release → Run workflow**，选择 `main`，填写已发布的标签和同一次运行中 `Created multipart upload` 后的上传 ID。核对两者属于同一安装包，Nexus 查询上传状态时不返回文件名或摘要。手动运行仅续发 Nexus 文件和同步英文日志，不会新建 GitHub Release 或再次传输文件。若 Nexus 仍在处理，等状态变为 `available` 后用原 ID 重试。

## 本机打包

按[开发说明](development.md)执行 `scripts/check.ps1` 生成插件和核心包，再运行以下命令生成与 GitHub 相同内容的基础包。

```powershell
python -B -m tools.package_player native/build/Release/WDSImport.dll --link native/build/Release/WDSLink.dll --base
```

本机完整包沿用 `python -B -m tools.package_player`，还需要本地插件、《Halloween Devil》和配套背景。完整包和独立的 K-pop 舞蹈包均不进入 GitHub Release。
