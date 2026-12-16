# 开发与验证

使用 Windows x64、Python 3.12、CMake 3.20 以上和带 C++ 桌面工具的 Visual Studio。请在项目根目录使用 PowerShell。

```powershell
python -m pip install -r requirements-dev.txt
git clone https://github.com/praydog/REFramework.git .deps/ref
git -C .deps/ref checkout c4b1314820d20255febf7834903e8cedb669b49c
git clone https://github.com/ValveSoftware/GameNetworkingSockets.git .deps/gns
git -C .deps/gns checkout 27706bd740db333167f4c6b7f7bf7723479f8aaa
./scripts/check.ps1 -RefRoot "$PWD/.deps/ref" -GnsInclude "$PWD/.deps/gns/include"
```

脚本构建插件与独立宿主，检查同伴身份，运行测试，再生成可独立构建的核心包。联机头文件需匹配 SteamNetworkingSockets012。运行时不要求安装 Python 或 CMake。

单独检查曲库可运行 `python -B -m unittest tests.test_player_library`。基础包资源由 `tools/package_player.py` 的 `base_assets()` 统一列出，仓库检查使用同一份清单。测试运行时可通过 `WDS_SONGS` 指定本地 Songs 目录，通过 `WDS_IMPORT_TEST` 指定宿主路径。无样本环境中的 skip 不计为通过。

舞台生成器位于 `tools/build_*.py`。离线生成还需要 NumPy、Pillow、RE Mesh Editor、材质模板及本机纹理转换工具，具体通道约定见对应脚本。游戏安装与素材目录不参与 CI。
