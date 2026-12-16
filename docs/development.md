# 开发与验证

使用 Windows x64、Python 3.12、Node.js 24（含 npm）、CMake 3.20 以上和带 C++ 桌面工具的 Visual Studio。请在项目根目录使用 PowerShell。

```powershell
python -m pip install -r requirements-dev.txt
git clone https://github.com/Monkeysama/REFF.git .deps/reff
git -C .deps/reff checkout a26b53ab27d5afbb022cba6e0a0b148816939317
git clone https://github.com/praydog/REFramework.git .deps/ref
git -C .deps/ref checkout c4b1314820d20255febf7834903e8cedb669b49c
git clone https://github.com/ValveSoftware/GameNetworkingSockets.git .deps/gns
git -C .deps/gns checkout 27706bd740db333167f4c6b7f7bf7723479f8aaa
./scripts/check.ps1 -RefRoot "$PWD/.deps/ref" -GnsInclude "$PWD/.deps/gns/include"
```

脚本构建网页面板、插件与独立宿主，检查同伴身份，运行测试，再生成核心包。联机头文件需匹配 SteamNetworkingSockets012。游戏运行时无需安装 Node.js、Python 或 CMake。

本机默认使用 Visual Studio 并行编译。GitHub Actions 使用同一套 MSVC 工具链和 Ninja。原生源码、内嵌骨架、构建脚本、检查工作流（含固定的依赖版本）和 Windows 镜像版本都相同时，工作流可复用两个 DLL 和两个测试程序。命中缓存仍会构建网页、执行仓库审计和测试，并重新打包。

单独改动 REFF 页面时，首次运行 `npm ci --prefix web --ignore-scripts`，之后运行 `npm run build --prefix web` 完成类型检查并生成 `web/dist/`。打包前先构建页面。手动部署时将 `web/manifest.json` 和 `web/THIRD_PARTY_NOTICES.txt` 放入 `reframework/reff/plugins/monkeysama.wds/`，把 `web/dist/` 内的文件放入该目录下的 `ui/`。首次安装需重启游戏，后续修改网页可切到 REFF 设置再切回，Lua 改动需重新加载脚本。

单独检查曲库可运行 `python -B -m unittest tests.test_player_library`。基础包资源由 `tools/package_player.py` 的 `base_assets()` 统一列出，仓库检查使用同一份清单。测试运行时可通过 `WDS_SONGS` 指定本地 Songs 目录，通过 `WDS_IMPORT_TEST` 指定宿主路径。无样本环境中的 skip 不计为通过。

舞台生成器位于 `tools/build_*.py`。离线生成还需要 NumPy、Pillow、RE Mesh Editor、材质模板及本机纹理转换工具，具体通道约定见对应脚本。游戏安装与素材目录不参与 CI。
