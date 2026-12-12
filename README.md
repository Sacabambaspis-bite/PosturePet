# PosturePet 桌宠姿态守护

基于 MediaPipe 的桌面宠物，实时检测坐姿与用眼距离，结合番茄钟引导健康专注。数据全部保存在本地 SQLite，不上传任何服务器。

## 功能特性

- **姿态实时检测**：MediaPipe Pose 计算头部前伸比例与脊柱倾斜角，滑动窗口平滑抖动。
- **坐姿状态机**：偏差持续超过阈值 2 秒才判定为 `WARNING`，避免误报；回落立即恢复。
- **离屏距离预警**：MediaPipe FaceMesh 以面部宽度占画面比例估算距离，连续 3 秒过近触发 `TOO_CLOSE`。
- **桌宠反馈**：无边框置顶桌宠按状态切换 GIF（正常 / 警告 / 过近），并弹出气泡提醒，可鼠标拖拽。
- **番茄钟**：25 分钟专注 + 5 分钟休息，专注中被提醒姿态不良会自动暂停计时。
- **专注日志**：每次番茄钟结束后按「起止时间 + 目标 + 警告次数 + 人性化评语」写入数据库，日志页可滚动查看。
- **待办事项**：支持新增、编辑（内容 / 时长 / 完成状态）、删除（二次确认）与一键开始计时；数据持久化到 SQLite，重启后自动恢复。
- **统一字体与主题**：全局加载随项目分发的「荆南麦圆体」，加载失败自动回退系统字体；背景图 + 半透明白色遮罩。
- **隐私优先**：视频帧只在内存中处理，不落盘、不上传；数据库位于 `data/posture_pet.db`。

## 技术栈

- Python 3.11
- MediaPipe 0.10.21（Pose / FaceMesh）
- OpenCV 4.11
- PyQt5（桌宠窗口、番茄钟 UI、信号槽线程通信）
- SQLite（本地存储，WAL 模式）

## 项目结构

```
PosturePet/
├── main.py                  # 程序入口：装配各模块、连接信号、退出清理
├── requirements.txt
├── core/
│   ├── camera_thread.py     # QThread 后台采集，Pose + FaceMesh，状态信号
│   ├── pose_detector.py     # 姿态关键点 -> 头部前伸 / 脊柱角度
│   ├── face_detector.py     # FaceMesh -> 面部宽度比例
│   ├── posture_state.py     # 姿态状态机（NORMAL / WARNING）
│   └── pomodoro.py          # 番茄钟状态机（IDLE / FOCUSING / BREAKING）
├── ui/
│   ├── pet_widget.py        # 桌宠窗口：GIF、气泡、右键菜单、拖拽
│   ├── main_window.py       # 主窗口：番茄钟 / 待办 / 设置 / 专注日志页
│   └── font_setup.py        # 全局字体加载与回退
├── utils/
│   ├── config.py            # 窗口、阈值、时长、字体等常量
│   └── smoothing.py         # 滑动窗口移动平均
├── data/
│   └── db_manager.py        # SQLite 读写（会话、姿态事件、专注总结、待办 CRUD）
├── test/
│   ├── test_camera.py       # 摄像头 + Pose 关键点可视化自测
│   └── test_pose_metrics.py # 姿态指标 + 基线校准自测
└── assests/
    ├── gifs/                # 桌宠 GIF 素材
    ├── images/              # 背景图 bg_main.png
    └── fonts/               # 界面字体（otf）
```

## 安装

```powershell
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
```

> 注意：mediapipe 0.10.21 依赖 `numpy<2`，requirements.txt 已固定兼容版本。

## 运行

```powershell
.\venv\Scripts\python.exe main.py
```

- 桌宠显示在屏幕右下角，可鼠标左键拖动。
- **右键桌宠**打开主窗口：开始/暂停专注、提前结束、编辑目标、音量与桌宠大小、待办事项、查看日志。
- 主窗口关闭只会隐藏，程序继续在后台运行；请通过系统托盘菜单「退出」结束程序。

## 待办事项使用说明

1. 点击「添加待办事项」，输入内容；勾选「设置任务时长」可一并指定分钟数，不勾选则显示「未设置时长」。
2. 每条待办右侧提供三个按钮：
   - **编辑**：修改内容、时长与「已完成」状态；标记完成后条目标题显示删除线。
   - **删除**：弹出二次确认，确认后才删除数据库记录与界面条目。
   - **开始**：直接以该待办为目标启动专注计时；若未设置时长，会弹出时长设置窗口，确认后写入数据库并立即开始。
3. 待办数量超过可视区域时列表自动出现滚动条；所有变更实时写入 SQLite，重启程序后自动恢复。
4. 专注进行中点击「开始」会被提示先结束当前专注，避免计时冲突。

## 数据库表结构（data/posture_pet.db）

| 表 | 用途 | 主要字段 |
| --- | --- | --- |
| `focus_sessions` | 专注会话 | `start_time`、`end_time`、`duration_minutes` |
| `posture_events` | 不良姿态事件 | `session_id`、`event_time`、`event_type` |
| `focus_records` | 每次专注的总结 | `target`、`warning_count`、`comment` |
| `todos` | 待办事项 | `text`、`minutes`（可空）、`completed`、`created_at` |

## 配置说明（utils/config.py）

| 常量 | 默认值 | 说明 |
| --- | --- | --- |
| `SMOOTHING_WINDOW_SIZE` | 15 | 指标平滑窗口帧数 |
| `BASELINE_HEAD` | 0.28 | 头部前伸基线（校准流程会覆盖） |
| `BASELINE_SPINE` | 0.0 | 脊柱角度基线 |
| `THRESHOLD_HEAD` | 0.05 | 头部前伸偏差报警阈值 |
| `THRESHOLD_SPINE` | 1.5 | 脊柱角度偏差报警阈值（度） |
| `WARNING_DURATION` | 2.0 | 姿态不良持续多久触发警告（秒） |
| `POMODORO_FOCUS_MINUTES` | 25 | 专注时长（分钟） |
| `POMODORO_BREAK_MINUTES` | 5 | 休息时长（分钟） |
| `FACE_TOO_CLOSE_THRESHOLD` | 0.4 | 面部宽度占画面比例上限 |
| `FACE_TOO_CLOSE_DURATION` | 3.0 | 过近状态持续时间（秒） |

## 自测脚本

```powershell
.\venv\Scripts\python.exe test\test_camera.py        # 摄像头关键点可视化，按 q 退出
.\venv\Scripts\python.exe test\test_pose_metrics.py  # 指标 + 偏移，按 c 校准、q 退出
```

## 打包

```powershell
pyinstaller -F -w --add-data "assests;assests" main.py
```

## 常见问题

- **`ImportError: DLL load failed while importing _framework_bindings`**：本环境必须先导入 mediapipe 再导入 PyQt5，`main.py` 已按此顺序组织导入，请勿调整。
- **摄像头无法打开**：确认未被其他软件占用，程序会打印友好提示而不是崩溃。
- **界面字体回退**：优先加载 `assests/fonts/` 下的荆南麦圆体；文件缺失或注册失败时回退微软雅黑，仍不可用则使用系统默认字体，不会影响启动。
- **桌宠缺少 `too_close.gif`**：会自动复用 `warning.GIF`，放入同名素材后自动生效。

## 数据与隐私

- 视频帧仅在内存中处理，不做录制和上传。
- 所有记录保存在本地 `data/posture_pet.db`（已加入 `.gitignore`）。
- 删除该文件即可清空全部历史数据。
