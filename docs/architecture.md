# 播放器架构

- `autorun/WildsDanceStudio.lua` 装载播放器。相邻同名目录包含曲库、界面和播放会话，模块应在启动时解析依赖。
- `web/` 是可选的 REFF 隔离页面。构建时只引入 REFF SDK 和图标，Vue 与主题由宿主提供。`reff_player.lua` 通过 `reff.sdk` 注册状态读取和操作接口，复用原面板的播放会话。隐藏时跳过快照，曲库列表仅在筛选结果变化后重新传输。
- `native/import.cpp` 扫描三类动作。VMD 走 `reader.cpp` 和 `motion.cpp`，Unity 人形曲线走 `unity.cpp`。工作线程只处理文件和数值，Lua 状态与游戏对象留在游戏线程。缓存由输入内容寻址。
- `implementer_player.lua` 协调载入、接管、时间采样、姿势写入、停止和恢复。脚底、手指、人物表情和镜头使用相同时间基准。
- `virtual_dancer.lua` 管理临时舞者和舞台对象，`stage_sets.lua` 管理布景与光效。相机、临时灯光和动作控制在退场时释放。
- `native/link.cpp` 与 `link_*.lua` 协作处理同伴身份、房间和进度同步。曲目文件留在各自电脑上。

发布清单从入口递归收集运行时模块。新增动态引用时要核对打包结果，第三方组件及其说明单独管理。
