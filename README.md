# PosturePet 桌宠姿态守护

基于 MediaPipe 的桌面宠物，实时检测坐姿与用眼距离，结合番茄钟引导健康专注；新增无感知疲劳与情绪关怀模块，通过 FaceMesh 几何指标识别疲劳/焦虑状态并给出温和提醒。数据全部保存在本地 SQLite，不上传任何服务器。

## 功能特性

- **姿态实时检测**：MediaPipe Pose 计算头部前伸比例与脊柱倾斜角，滑动窗口平滑抖动。
- **坐姿状态机**：偏差持续超过阈值 2 秒才判定为 `WARNING`，避免误报；回落立即恢复。
- **离屏距离预警**：MediaPipe FaceMesh 以面部宽度占画面比例估算距离，连续 3 秒过近触发 `TOO_CLOSE`。
- **无感知疲劳与情绪关怀**：FaceMesh 计算眼睛纵横比（EAR）与皱眉指数（brow_furrow），滑动平均平滑后由 `EmotionStateMachine` 判定 `TIRED` / `ANXIOUS`，通过桌宠气泡进行关怀提醒；情绪关怀优先级低于坐姿警告。
- **桌宠反馈**：无边框置顶桌宠按状态切换 GIF（正常 / 警告 / 过近），并弹出气泡提醒，可鼠标拖拽；气泡会跟随桌宠移动。
- **气泡样式**：白色圆角 + 投影，使用全局「荆南麦圆体」30px，展示 5 秒后自动消失；气泡宽度不超过桌宠当前宽度（桌宠过小时保底 160px），超长文案自动换行。
- **番茄钟**：25 分钟专注 + 5 分钟休息，专注中被提醒姿态不良会自动暂停计时。
- **专注日志**：每次番茄钟结束后按「起止时间 + 目标 + 警告次数 + 情绪关怀次数 + 人性化评语」写入数据库，日志页可滚动查看。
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
│   ├── camera_thread.py     # QThread 后台采集，Pose + FaceMesh，姿态/情绪信号
│   ├── pose_detector.py     # 姿态关键点 -> 头部前伸 / 脊柱角度
│   ├── face_detector.py     # FaceMesh -> 面部宽度比例、EAR、皱眉指数
│   ├── posture_state.py     # 姿态状态机（NORMAL / WARNING）
│   ├── emotion_state.py     # 情绪状态机（NORMAL / TIRED / ANXIOUS）
│   └── pomodoro.py          # 番茄钟状态机（IDLE / FOCUSING / BREAKING）
├── ui/
│   ├── pet_widget.py        # 桌宠窗口：GIF、气泡（样式/换行/跟随）、右键菜单、拖拽
│   ├── main_window.py       # 主窗口：番茄钟 / 待办 / 设置 / 专注日志页
│   └── font_setup.py        # 全局字体加载与回退
├── utils/
│   ├── config.py            # 窗口、阈值、时长、字体、情绪阈值等常量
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

- 桌宠显示在屏幕右下角，可鼠标左键拖动；拖动时正在显示的气泡会同步跟随。
- **右键桌宠**打开主窗口：开始/暂停专注、提前结束、编辑目标、音量与桌宠大小、待办事项、查看日志。
- 主窗口关闭只会隐藏，程序继续在后台运行；请通过系统托盘菜单「退出」结束程序。

## 无感知疲劳与情绪关怀

### 指标计算（core/face_detector.py）

| 指标 | 关键点 | 计算方式 | 说明 |
| --- | --- | --- | --- |
| `ear` | 左右眼各 6 点 | 双眼 `(竖向上眼睑间距 + 下眼睑间距) / (2 × 眼角水平间距)` 的均值 | 值越低越接近闭眼/长时间不眨眼 |
| `brow_furrow` | 眉毛内侧 107/336、鼻梁中点 168 | 左右眉毛内侧到鼻梁中点的垂直距离均值 | 值越低表示眉头压得越低（皱眉） |

两个指标均复用 `utils/smoothing.py` 的 `MovingAverage`（窗口 `SMOOTHING_WINDOW_SIZE`）平滑，并在检测结果字典中返回 `ear`、`brow_furrow` 字段。

### 状态判定（core/emotion_state.py）

| 状态 | 触发条件 | 气泡文案 |
| --- | --- | --- |
| `NORMAL` | 未满足下述持续条件 | 无 |
| `TIRED` | `ear < EAR_THRESHOLD` 连续 ≥ `TIRED_DURATION`（默认 20 秒） | 眼睛累了吧？看看远方休息一下哦~ |
| `ANXIOUS` | `brow_furrow < BROW_THRESHOLD` 连续 ≥ `ANXIOUS_DURATION`（默认 15 秒） | 遇到难题了吗？深呼吸，慢慢来~ |

- 两个条件同时满足时优先判定 `TIRED`。
- 条件中断（恢复眨眼/舒展眉头）立即回到 `NORMAL`；未检测到人脸时清空连续计时。
- 状态切换才会发出 `emotion_changed` 信号，不会每帧重复弹气泡。
- **优先级**：桌宠处于 `WARNING` / `TOO_CLOSE` 时，情绪关怀气泡静默，也不计入本次专注的 `care_count`。
- **参数校准**：`BROW_THRESHOLD` 与摄像头分辨率、坐姿距离相关，可观察终端日志 `[检测] 情绪状态切换 -> ... (ear=..., brow=...)` 的实测值后在 `utils/config.py` 中微调。

### 专注统计

专注期间每成功弹出一款情绪关怀气泡，本次会话的 `care_count` 加 1；会话结束时写入 `focus_records.care_count`，并在评语后追加「期间提醒了 X 次注意休息」。

## 状态与资源对照表

| 状态名称 | 资源类型 | 资源调用路径/标识 | 资源用途说明 |
| --- | --- | --- | --- |
| `NORMAL`（姿态） | GIF 动画 | `assests/gifs/idle-1.GIF`（`GIF_PATHS["NORMAL"]`） | 桌宠待机循环动画 |
| `WARNING`（姿态） | GIF 动画 + 气泡文案 | `assests/gifs/warning.GIF`（`GIF_PATHS["WARNING"]`）+ `main.py` 固定文案「坐直一点哦，要驼背啦！」 | 坐姿不良时切换警告动画并弹出提醒气泡 |
| `TOO_CLOSE`（距离） | GIF 动画 + 气泡文案 | `assests/gifs/too_close.gif`（`GIF_PATHS["TOO_CLOSE"]`，当前素材缺失时自动回退 `warning.GIF`）+「离屏幕太近啦，退后一点！」 | 离屏幕过近时切换动画并弹出提醒气泡 |
| `TIRED`（情绪） | 气泡文案（无专属 GIF，沿用当前 GIF） | `EMOTION_BUBBLES["TIRED"]`（`ui/pet_widget.py`） | 疲劳/干眼关怀气泡「眼睛累了吧？看看远方休息一下哦~」 |
| `ANXIOUS`（情绪） | 气泡文案（无专属 GIF，沿用当前 GIF） | `EMOTION_BUBBLES["ANXIOUS"]`（`ui/pet_widget.py`） | 焦虑/困惑关怀气泡「遇到难题了吗？深呼吸，慢慢来~」 |
| `NORMAL`（情绪） | 无 | — | 不弹气泡，桌宠保持当前姿态动画 |
| 专注结束 | 气泡文案 | `build_comment()`（`main.py`） | 展示本次专注评语气泡，同时写入 `focus_records.comment` |
| 番茄钟 `IDLE` / `FOCUSING` / `BREAKING` | 无专属素材 | — | 仅影响计时与主界面文字，桌宠沿用当前姿态/情绪 GIF |
| 全局界面 | 字体文件 | `assests/fonts/荆南麦圆体KingnamMaiyuan.otf`（`FONT_FILE`） | 主界面与气泡文字字体（失败回退微软雅黑） |
| 全局界面 | 背景图 | `assests/images/bg_main.png`（`BACKGROUND_IMAGE`） | 主窗口背景图、系统托盘图标 |
| 全局数据 | SQLite 数据库 | `data/posture_pet.db` | 专注会话、姿态事件、专注总结、待办事项的本地持久化 |

> 扩展新状态时，在 `ui/pet_widget.py` 的 `GIF_PATHS` 或 `EMOTION_BUBBLES` 中注册资源，并同步在本表追加一行。

## 桌宠气泡使用说明

- 气泡为独立无边框置顶窗口，不抢焦点、不阻塞操作；显示 5 秒（`BUBBLE_DURATION_MS = 5000`）后自动消失，重复触发会重新计时。
- 气泡悬浮在桌宠正上方居中，与桌宠保持 10px 间距；桌宠移动或缩放时自动跟随/重新排版。
- 字体固定为全局荆南麦圆体 30px（`BUBBLE_FONT_PX = 30`），内边距 18px / 12px。
- 气泡宽度动态适配桌宠当前宽度，超长文案自动换行；桌宠宽度小于 160px 时保底 160px 以保证可读性。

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
| `focus_records` | 每次专注的总结 | `target`、`warning_count`、`care_count`、`comment` |
| `todos` | 待办事项 | `text`、`minutes`（可空）、`completed`、`created_at` |

> 旧版本数据库启动时会自动执行 `ALTER TABLE` 补齐 `focus_records.care_count`，历史记录默认补 0，无需手动迁移。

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
| `EAR_THRESHOLD` | 0.18 | 眼睛纵横比低于该值视为闭眼/长时间不眨眼 |
| `BROW_THRESHOLD` | 0.02 | 皱眉指数低于该值视为持续皱眉（建议实机校准） |
| `TIRED_DURATION` | 20.0 | 低 EAR 连续多久判定为 `TIRED`（秒） |
| `ANXIOUS_DURATION` | 15.0 | 持续皱眉多久判定为 `ANXIOUS`（秒） |

### 气泡参数（ui/pet_widget.py）

| 常量 | 默认值 | 说明 |
| --- | --- | --- |
| `BUBBLE_DURATION_MS` | 5000 | 气泡展示时长（毫秒） |
| `BUBBLE_FONT_PX` | 30 | 气泡字号（像素） |
| `BUBBLE_PADDING_X` / `BUBBLE_PADDING_Y` | 18 / 12 | 文字与气泡边框的水平/垂直间距 |
| `BUBBLE_GAP` | 10 | 气泡底部与桌宠顶部的间距 |
| `BUBBLE_MIN_WIDTH` | 160 | 桌宠过小时的气泡最小可读宽度 |
| `BUBBLE_SHADOW_MARGIN` | 18 | 气泡容器为投影预留的边距 |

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
- **气泡不可见并出现 `UpdateLayeredWindowIndirect failed ... (参数错误)`**：这是 Windows 分层窗口更新失败，通常由「在顶层透明窗口上直接使用投影效果」导致脏矩形超出窗口范围。当前实现为「透明容器窗口 + 内部文字 QLabel」，投影只作用于内部标签，请勿把 `QGraphicsDropShadowEffect` 直接加回顶层气泡窗口。
- **情绪气泡长时间不触发**：`TIRED` 需 EAR 连续低于阈值 20 秒、`ANXIOUS` 需皱眉指数连续低于阈值 15 秒；可查看终端 `[检测] 情绪状态切换 -> ...` 日志中的实测值，再调整 `EAR_THRESHOLD` / `BROW_THRESHOLD`。

## 数据与隐私

- 视频帧仅在内存中处理，不做录制和上传。
- 所有记录保存在本地 `data/posture_pet.db`（已加入 `.gitignore`）。
- 删除该文件即可清空全部历史数据。
