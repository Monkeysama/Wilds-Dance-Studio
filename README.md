# Wilds Dance Studio

《怪物猎人：荒野》的 REFramework 播放器，支持 VMD、Unity 人形舞蹈和定格姿势。可以让猎人、随从和其他舞者合演，搭配音乐、表情、运镜和独立舞台。

## 使用

1. 在 Windows x64 安装适配当前游戏的 REFramework。退出游戏，将基础包内的 `reframework` 和 `natives` 合并到游戏目录。
2. 可以直接试播《Kawaikute Gomen - Full》。要添加其他曲目或姿势，放在 `reframework/data/WildsDanceStudio/Songs` 的 `VMD`、`Unity` 或 `Poses` 下。
3. 进入单人模式，在 **Script Generated UI → Wilds Dance Studio → 曲库** 刷新、选曲、播放。先用「当前场景」检查基础播放。

[基础包](docs/releasing.md)包含播放器、REFAudio、11 座舞台、85 个 Kawaii 姿势和《Kawaikute Gomen - Full》。独立的 K-pop 舞蹈包另装。《Kawaikute Gomen - Full》的[原始说明](release/reframework/data/WildsDanceStudio/Songs/VMD/Kawaikute%20Gomen%20-%20Full/ReadMe.txt)禁止再分发，请勿转发基础包。

从 MHWS VMD Player 升级时请先按[迁移说明](docs/usage.md#旧版迁移)保留曲库和收藏，避免加载两套脚本。

[曲库和播放器](docs/usage.md) · [联机使用](docs/link.md) · [开发](docs/development.md) · [架构](docs/architecture.md) · [发布](docs/releasing.md) · [贡献](CONTRIBUTING.md)
