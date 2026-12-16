# Wilds Dance Studio

《怪物猎人：荒野》的 REFramework 播放器，支持 VMD、Unity 人形舞蹈和定格姿势。可以让猎人、随从和其他舞者合演，搭配音乐、表情、运镜和独立舞台。

## 使用

1. 在 Windows x64 安装适配当前游戏的 REFramework。退出游戏，解压播放器到游戏目录。
2. 将单曲放在 `reframework/data/WildsDanceStudio/Songs` 的 `VMD`、`Unity` 或 `Poses` 下。
3. 进入单人模式，在 **Script Generated UI → Wilds Dance Studio → 曲库** 刷新、选曲、播放。先用「当前场景」检查基础播放。

核心包包含 Lua、两个原生插件和校准配置。音乐需要另装 REFAudio，高空舞台需要本地舞台资源。仓库不包含游戏文件、第三方曲库或个人设置。

从 MHWS VMD Player 升级时请先按[迁移说明](docs/usage.md#旧版迁移)保留曲库和收藏，避免加载两套脚本。

[曲库和播放器](docs/usage.md) · [联机使用](docs/link.md) · [开发](docs/development.md) · [架构](docs/architecture.md) · [发布](docs/releasing.md) · [贡献](CONTRIBUTING.md)
