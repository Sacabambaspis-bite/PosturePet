# PosturePet 桌宠姿态守护

基于 MediaPipe 的桌面宠物，实时检测坐姿、用眼距离与情绪状态，支持按个体校准基线，并结合番茄钟引导健康专注。数据全部保存在本地 SQLite，不上传任何服务器。

## 功能特性

- **姿态实时检测**：MediaPipe Pose 计算头部前伸比例与脊柱倾斜角，滑动窗口平滑抖动。
- **终端实时输出**：每秒打印一行 `[坐姿]` 状态，包含驼背指数（100 为阈值线）、头部 / 脊柱偏差、面部占比与距离判定、姿态与人脸有效性；状态切换时额外输出 `[提示]` 行，便于现场核对与排查。
- **无效帧保护**：摄像头被遮挡、画面过暗或无纹理、人员离开、头部/肩部关键点不可信或几何退化时，检测器输出 `valid=False` 且数值为 `None`，不再用 `0` 冒充真实测量值；桌面摄像头常见只拍到上半身，髋部允许合理外推，不会因此整帧失效。连续 3 秒无有效姿态自动复位到 `NORMAL` 并进入冷却，杜绝误报「驼背」。
- **坐姿与距离校准**：首次启动强制弹出校准向导（也可在主窗口设置区点「重新校准」），对话框提示「坐直、头部端正、正视屏幕」，摄像头连续检测到人脸时采集 3 秒原始指标（头部前伸 / 脊柱角度 / 面部宽度）并求均值写入 `user_baseline`；未检测到人时倒计时暂停并提示，取消则不覆盖旧基线。运行时的偏差以数据库基线为基准，适配穿衣厚度、耳机、摄像头角度等个体差异。
- **坐姿状态机**：仅在有效帧上累计偏差，持续超过阈值 2 秒才判定为 `WARNING`，避免误报；回落后强制回到 `NORMAL` 并进入冷却期。
- **警告冷却锁**：任一警告类状态（`WARNING` / `TOO_CLOSE`）消失后，桌宠强制回到 `NORMAL` 并锁定 `WARNING_COOLDOWN_SECONDS`（默认 10 秒）；冷却期内屏蔽距离提醒与姿态状态切换，但情绪累计独立运行、不清零，避免频繁坐姿警告把疲劳 / 焦虑判定"饿死"。冷却结束后再从零重新评估姿态条件，避免桌宠在警告与常态之间反复抽搐。
- **离屏距离预警**：MediaPipe FaceMesh 以面部宽度占画面比例估算距离，实时占比达到校准基线的 1.3 倍即触发 `TOO_CLOSE`（未校准时回退固定阈值 0.40）。
- **无感知疲劳与情绪关怀**：FaceMesh 计算眼睛纵横比（EAR）与皱眉比例（brow_ratio），滑动平均平滑后由 `EmotionStateMachine` 按"累计时长 + 衰减"判定 `TIRED` / `ANXIOUS`，切换专属动图、播放关怀音效并弹出气泡；眨眼等短暂恢复只回退不清零，情绪关怀优先级低于坐姿警告。
- **桌宠反馈**：无边框置顶桌宠按状态切换 GIF（正常 / 警告两组随机 / 过近两组随机），同时播放提示音并弹出气泡，可鼠标拖拽；气泡会跟随桌宠移动；未计时时**左键双击**在 `idle-1 → idle-2 → idle-3 → idle-4` 间循环切换待机动图，计时中双击不切换；**左键单击**在系统双击判定窗口结束后调出主窗口。
- **气泡样式**：白色圆角 + 投影，使用全局「荆南麦圆体」，默认 30px，展示 5 秒后自动消失；气泡宽度不超过桌宠当前宽度（桌宠过小时保底 160px），超长文案自动换行。
- **计时中气泡交互**：倒计时运行时，鼠标**悬停**或**左键双击**桌宠即在正上方弹出剩余时间气泡（50px，每秒实时刷新）；鼠标**移出**桌宠则随机弹出励志语气泡（与警告气泡同款样式、30px，不连续重复）；仅计时激活时触发，不影响原计时功能。
- **计时启动反馈**：启动专注瞬间同步播放 `start.GIF`（完整播一遍后回到常态）与 `start.mp3`，两者任一失败不影响另一项，音量统一受设置页滑块控制。
- **音效与完成庆祝**：坐姿警告、距离过近播放 `warning.mp3`，疲劳 / 焦虑分别播放 `tired.mp3` / `anxious.mp3`；正常完成任务时播放纯音频提示音 `finished_audio.m4a`，并在音频前半段展示 `Task_Completed1.GIF`、后半段切换 `Task_Completed2.GIF`；提前完成任务仅展示 `earlier.gif`，不播放任何音效。所有音效与完成提示音音量统一受设置页音量滑块控制。
- **番茄钟**：25 分钟专注 + 5 分钟休息，专注中被提醒姿态不良会自动暂停计时；该次警告气泡会额外提示「番茄钟已暂停，记得点击「继续」恢复计时哦！」，避免用户不知情而忘记重启计时。休息阶段可一键「跳过休息」直接回到待机。
- **离开自动暂停**：连续 15 秒检测不到有效人脸（面部宽度为 0）判定用户离开，自动暂停专注计时并弹气泡「看不到你啦，已为你自动暂停计时。」；重新检测到人脸后需连续稳定出现 10 秒（回归防抖）才弹「欢迎回来，别忘了点击「继续」恢复计时~」，**不会自动恢复计时**；短暂丢帧（≤ 1 秒）视为检测抖动，不打断连续性判定。
- **专注日志**：每次番茄钟结束后按「起止时间 + 目标 + 警告次数 + 情绪关怀次数 + 人性化评语」写入数据库；日志页支持「当天 / 本周 / 本月」时间维度切换，顶部展示专注次数、总时长与预警次数的统计总结（含与昨天 / 上周 / 上个月的对比和坐姿评价），下方滚动查看该时段内的详细记录。
- **待办事项**：支持新增、编辑（内容 / 时长 / 完成状态）、删除（二次确认）与一键开始计时；数据持久化到 SQLite，重启后自动恢复。
- **统一字体与主题**：全局加载随项目分发的「荆南麦圆体」，加载失败自动回退系统字体；背景图 + 半透明白色遮罩。
- **隐私优先**：视频帧只在内存中处理，不落盘、不上传；数据库位于 `data/posture_pet.db`。

## 技术栈

- Python 3.11
- MediaPipe 0.10.21（Pose / FaceMesh）
- OpenCV 4.11
- PyQt5（桌宠窗口、番茄钟 UI、信号槽线程通信）
- PyQt5 QtMultimedia（音效与完成提示音，Windows 下使用 WMF 后端）
- SQLite（本地存储，WAL 模式）
- 单元测试：纯 `assert` 脚本 + Qt offscreen 平台，无需 pytest、显示器或摄像头

## 项目结构

```
PosturePet/
├── main.py                  # 程序入口：装配各模块、连接信号、退出清理
├── requirements.txt
├── core/
│   ├── camera_thread.py     # QThread 后台采集，Pose + FaceMesh，姿态/情绪信号
│   ├── pose_detector.py     # 姿态关键点校验 -> 头部前伸 / 脊柱角度（无效帧返回 None）
│   ├── face_detector.py     # FaceMesh -> 面部宽度比例、EAR、皱眉指数
│   ├── posture_state.py     # 姿态状态机（NORMAL / WARNING / UNKNOWN）+ 输入有效性闸门
│   ├── emotion_state.py     # 情绪状态机（NORMAL / TIRED / ANXIOUS）
│   └── pomodoro.py          # 番茄钟状态机（IDLE / FOCUSING / BREAKING）
├── ui/
│   ├── pet_widget.py        # 桌宠窗口：GIF、气泡（样式/换行/跟随）、右键菜单、拖拽
│   ├── main_window.py       # 主窗口：番茄钟 / 待办 / 设置 / 专注日志页
│   ├── calibration_dialog.py # 坐姿与距离校准向导（3 秒采集求均值写入基线）
│   └── font_setup.py        # 全局字体加载与回退
├── utils/
│   ├── config.py            # 窗口、阈值、时长、字体、情绪阈值、默认基线等常量
│   ├── media.py             # 音效/完成提示音播放器，统一跟随全局音量
│   └── smoothing.py         # 滑动窗口移动平均
├── data/
│   └── db_manager.py        # SQLite 读写（会话、姿态事件、专注总结、待办、校准基线）
├── test/
│   ├── test_camera.py         # 摄像头 + Pose 关键点可视化自测
│   ├── test_pose_metrics.py   # 姿态指标 + 基线校准自测
│   ├── test_user_presence.py  # 离开 / 回归判定单元测试（纯逻辑，无需摄像头）
│   ├── test_pet_clicks.py     # 桌宠单击 / 双击交互单元测试（offscreen，无需摄像头）
│   ├── test_calibration.py    # 校准向导 / 基线读写 / 跨线程指标传输单元测试
│   ├── test_pomodoro.py       # 番茄钟跳过休息状态迁移单元测试
│   ├── test_posture_validity.py # 无效帧 / 几何退化 / 无数据超时 / 输入闸门单元测试
│   └── test_emotion.py        # 情绪累计 / 眨眼容忍 / 相对皱眉阈值单元测试
└── assests/
    ├── gifs/                # 桌宠 GIF 素材
    ├── images/              # 背景图 bg_main.png
    ├── bgms/                # 音效与完成提示音（mp3 / m4a）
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
- 首次启动（数据库无基线）会自动弹出校准向导，完成 3 秒采集后进入正常使用；详见「校准使用说明」。
- **左键桌宠**：未计时且处于常态时，**双击**在 `idle-1 → idle-2 → idle-3 → idle-4` 间循环切换待机动图；**单击**（等待系统双击间隔后）调出主窗口并回到番茄钟主页；计时中双击（或悬停）弹出剩余时间气泡，移出弹出随机励志语气泡。
- **右键桌宠**同样可打开主窗口：开始/暂停专注、提前结束或跳过休息、编辑目标、音量与桌宠大小、待办事项、查看日志。
- 主窗口关闭只会隐藏，程序继续在后台运行；请通过系统托盘菜单「退出」结束程序。

## 无感知疲劳与情绪关怀

### 指标计算（core/face_detector.py）

| 指标 | 关键点 | 计算方式 | 说明 |
| --- | --- | --- | --- |
| `ear` | 左右眼各 6 点 | 双眼 `(竖向上眼睑间距 + 下眼睑间距) / (2 × 眼角水平间距)` 的均值 | 值越低越接近眼睑下垂 / 疲劳 |
| `brow_furrow` | 眉毛内侧 107/336、鼻梁中点 168 | 左右眉毛内侧到鼻梁中点的垂直距离均值（原始值，仅调试） | 值越低表示眉头压得越低 |
| `brow_ratio` | 同上 | `brow_furrow × 画面高度 / (面部宽度比例 × 画面宽度)` | 按面部宽度归一化，抵消坐姿距离、分辨率与画面宽高比 |

两个指标均复用 `utils/smoothing.py` 的 `MovingAverage`（窗口 `SMOOTHING_WINDOW_SIZE`）平滑，检测结果字典返回 `ear`、`brow_furrow`（原始值）与 `brow_ratio`（判定值）。

### 状态判定（core/emotion_state.py）

| 状态 | 触发条件 | 气泡文案 |
| --- | --- | --- |
| `NORMAL` | 未满足下述累计条件 | 无 |
| `TIRED` | `ear < EAR_THRESHOLD`（默认 0.28）累计 ≥ `TIRED_DURATION`（默认 8 秒） | 眼睛累了吧？看看远方休息一下哦~ |
| `ANXIOUS` | `brow_ratio` 较本次会话参考值回落 ≥ 5% 累计 ≥ `ANXIOUS_DURATION`（默认 5 秒） | 遇到难题了吗？深呼吸，慢慢来~ |

- 两个条件同时满足时优先判定 `TIRED`。
- 条件满足时按帧间隔累计；条件解除时按 `EMOTION_DECAY_RATIO`（默认 0.5/秒）衰减，短暂睁眼或舒展眉头只回退、不清零，避免眨眼打断累计。
- 未检测到人脸时清空累计与皱眉参考值，重新出现后重新累计。
- 状态切换才会发出 `emotion_changed` 信号，不会每帧重复弹气泡。

### 使用方法与注意事项

- **自动运行**：无需单独开启，主界面勾选坐姿识别后情绪检测即随摄像头帧运行；每次状态切换只提醒一次，成功弹出的关怀会计入本次专注的 `care_count`。
- **优先级**：桌宠处于 `WARNING` / `TOO_CLOSE` 时，情绪关怀气泡静默；警告消失后的冷却期不再暂停情绪累计。
- **参数校准**：实测正脸睁眼 EAR 约 0.46、眯眼约 0.32；中性眉间距比例约 0.126、明显皱眉约 0.117。可观察终端 `[坐姿]` 行的 `ear=` / `brow=` 实测值后微调 `utils/config.py`。
- **已知限制**：皱眉关键点的位移幅度较小（实测明显皱眉仅回落约 7%），因此焦虑判定采用相对回落 + 累计时长，避免用固定绝对值造成漏报或误报；光线过暗或侧脸时建议以坐姿校准时的正脸取景为准。

### 专注统计

专注期间每成功弹出一款情绪关怀气泡，本次会话的 `care_count` 加 1；会话结束时写入 `focus_records.care_count`，并在评语后追加「期间提醒了 X 次注意休息」。

## 状态与资源对照表

| 状态名称 | 资源类型 | 资源调用路径/标识 | 资源用途说明 |
| --- | --- | --- | --- |
| `NORMAL`（姿态） | GIF 动画 | `assests/gifs/idle-1.GIF`（`GIF_PATHS["NORMAL"]`）；未计时左键双击循环 `idle-1~4.GIF`（`IDLE_GIFS`） | 桌宠待机循环动画 |
| `WARNING`（姿态） | GIF 动画（随机两组）+ 音效 + 气泡文案 | `assests/gifs/warning-1.GIF` / `warning-2.GIF`（`GIF_PATHS["WARNING"]`）+ `assests/bgms/warning.mp3` + `main.py` 固定文案「坐直一点哦，要驼背啦！」；若本次警告直接暂停了番茄钟，气泡追加「番茄钟已暂停，记得点击「继续」恢复计时哦！」 | 坐姿不良时随机切换警告动画、播放提示音并弹出提醒气泡 |
| `TOO_CLOSE`（距离） | GIF 动画（随机两组）+ 音效 + 气泡文案 | `assests/gifs/too_close-1.GIF` / `too_close-2.GIF`（`GIF_PATHS["TOO_CLOSE"]`）+ `assests/bgms/warning.mp3` +「离屏幕太近啦，退后一点！」 | 离屏幕过近时随机切换动画、播放提示音并弹出提醒气泡 |
| `TIRED`（情绪） | GIF 动画 + 音效 + 气泡文案 | `assests/gifs/tired.GIF`（`GIF_PATHS["TIRED"]`）+ `assests/bgms/tired.mp3` + `EMOTION_BUBBLES["TIRED"]` | 疲劳关怀动图、音效与气泡「眼睛累了吧？看看远方休息一下哦~」 |
| `ANXIOUS`（情绪） | GIF 动画 + 音效 + 气泡文案 | `assests/gifs/anxious.GIF`（`GIF_PATHS["ANXIOUS"]`）+ `assests/bgms/anxious.mp3` + `EMOTION_BUBBLES["ANXIOUS"]` | 焦虑关怀动图、音效与气泡「遇到难题了吗？深呼吸，慢慢来~」 |
| `NORMAL`（情绪） | 无 | — | 不弹气泡、不播音效，恢复到当前姿态动图 |
| 正常完成任务 | 两段 GIF 动画 + 完成提示音 | 前半段 `assests/gifs/Task_Completed1.GIF`、后半段 `Task_Completed2.GIF`（`GIF_PATHS["TASK_DONE_1"]` / `["TASK_DONE_2"]`）+ `assests/bgms/finished_audio.m4a` | 音频前半段展示第一段动图，后半段切换第二段；音频播完恢复常态，不创建任何视频窗口 |
| 提前完成任务 | GIF 动画（无音效） | `assests/gifs/earlier.GIF`（`GIF_PATHS["EARLIER"]`） | 仅展示提前完成动图 5 秒，不播放任何音效 |
| 计时启动 | GIF 动画 + 音效 | `assests/gifs/start.GIF`（`GIF_PATHS["START"]`）+ `assests/bgms/start.mp3` | 启动专注时完整播放一遍 `start.GIF` 并播放启动音效，播完自动回到常态（`focus_started` 信号驱动） |
| 专注结束 | 气泡文案 | `build_comment()`（`main.py`） | 展示本次专注评语气泡，同时写入 `focus_records.comment` |
| 番茄钟 `IDLE` / `FOCUSING` / `BREAKING` | 无专属素材 | — | 仅影响计时与主界面文字，桌宠沿用当前姿态/情绪 GIF |
| 全局界面 | 字体文件 | `assests/fonts/荆南麦圆体KingnamMaiyuan.otf`（`FONT_FILE`） | 主界面与气泡文字字体（失败回退微软雅黑） |
| 全局界面 | 背景图 | `assests/images/bg_main.png`（`BACKGROUND_IMAGE`） | 主窗口背景图、系统托盘图标 |
| 全局数据 | SQLite 数据库 | `data/posture_pet.db` | 专注会话、姿态事件、专注总结、待办事项、校准基线的本地持久化 |

> 所有音效与完成提示音由 `utils/media.py` 的 `MediaManager` 统一播放，音量（0-100）取自设置页滑块并实时同步；完成提示音使用提取后的纯音频 `finished_audio.m4a`（AAC，不含视频轨），无需 HEVC 扩展，也不会出现黑色视频方框。

> 扩展新状态时，在 `ui/pet_widget.py` 的 `GIF_PATHS` 或 `EMOTION_BUBBLES` 中注册资源，并同步在本表追加一行。

## 桌宠气泡使用说明

- 气泡为独立无边框置顶窗口，不抢焦点、不阻塞操作；显示 5 秒（`BUBBLE_DURATION_MS = 5000`）后自动消失，重复触发会重新计时。
- 气泡悬浮在桌宠正上方居中，与桌宠保持 10px 间距；桌宠移动或缩放时自动跟随/重新排版。
- 字体为全局荆南麦圆体：默认 30px（`BUBBLE_FONT_PX = 30`，警告 / 情绪 / 励志语气泡），计时中悬停 / 双击的剩余时间气泡为 50px（`BUBBLE_TIME_FONT_PX = 50`）；内边距 18px / 12px。
- **触发规则**：仅当倒计时已激活（`FOCUSING` / `BREAKING`）时——鼠标悬停或左键双击桌宠 → 正上方弹出剩余时间气泡（`MM:SS`，每秒 tick 实时刷新并重置 5s 计时）；鼠标移出桌宠区域 → 随机弹出一条励志语气泡（不与上一条连续重复）。未计时时悬停 / 移出 / 单击均不触发计时气泡（双击仍执行 idle 循环切换）。
- 气泡宽度动态适配桌宠当前宽度，超长文案自动换行；桌宠宽度小于 160px 时保底 160px 以保证可读性。

## 校准使用说明

1. 首次启动（`user_baseline` 无记录）会自动弹出校准向导，数据库已有基线则直接应用；主窗口设置区提供「重新校准」按钮可随时重校。
2. 保持坐直、头部端正、正视屏幕，摄像头检测到人脸后开始 3 秒采集（大字倒计时 + 进度条），期间请保持不动。
3. 未检测到人时倒计时暂停并提示、不采集样本；点「取消」不会覆盖已有基线，首次启动取消则暂用 `DEFAULT_BASELINE`，下次启动会再次提示。
4. 校准完成后求均值写入 `user_baseline`，检测线程下一帧即采用新基线，无需重启；状态机偏差全部基于该基线动态计算。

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
| `user_baseline` | 校准基线（单行，`id = 1`） | `head_forward`、`spine_angle`、`face_width`、`updated_at` |

> 旧版本数据库启动时会自动执行 `ALTER TABLE` 补齐 `focus_records.care_count`，历史记录默认补 0，无需手动迁移。

## 配置说明（utils/config.py）

| 常量 | 默认值 | 说明 |
| --- | --- | --- |
| `WINDOW_TITLE` / `WINDOW_WIDTH` / `WINDOW_HEIGHT` | `PosturePet` / 800 / 600 | 主窗口标题与默认尺寸 |
| `DEFAULT_TARGET` | 保持坐姿专注 | 未填写目标时的默认专注目标 |
| `VOLUME` | 50 | 默认全局音量（0-100，设置页可调） |
| `PET_SCALE` | 100 | 桌宠默认缩放百分比（设置页可调） |
| `SMOOTHING_WINDOW_SIZE` | 15 | 指标平滑窗口帧数 |
| `DEFAULT_BASELINE` | `0.28 / 0.0 / 0.0` | 校准基线的默认回退值（头部前伸 / 脊柱角度 / 面部宽度），数据库无记录时暂用 |
| `THRESHOLD_HEAD` | 0.05 | 头部前伸偏差报警阈值 |
| `THRESHOLD_SPINE` | 1.5 | 脊柱角度偏差报警阈值（度） |
| `WARNING_DURATION` | 2.0 | 姿态不良持续多久触发警告（秒） |
| `FRAME_MIN_BRIGHTNESS` | 15.0 | 画面亮度均值低于该值视为遮挡 / 过暗，判为无效帧 |
| `FRAME_MIN_STDDEV` | 6.0 | 画面灰度标准差低于该值视为无有效纹理（镜头遮挡） |
| `LANDMARK_MIN_VISIBILITY` | 0.5 | 耳 / 双肩 / 双髋可见度低于该值视为关键点不可信 |
| `LANDMARK_COORD_RANGE` | `(-0.15, 1.15)` | 耳 / 肩关键点归一化坐标允许范围，超出视为出框 |
| `HIP_COORD_RANGE` | `(-0.5, 1.8)` | 髋部外推坐标允许范围，兼容只拍上半身的桌面取景 |
| `FACE_DETECTION_CONFIDENCE` | 0.5 | FaceMesh 人脸检测置信度，光线较差时可适当降低 |
| `FACE_TRACKING_CONFIDENCE` | 0.5 | FaceMesh 跟踪置信度 |
| `CAMERA_FRAME_WIDTH` / `CAMERA_FRAME_HEIGHT` | 1280 / 720 | 请求的摄像头采集分辨率，避免人脸过小 |
| `CAMERA_DEBUG_LOG` | True | 是否输出画面质量 / 姿态 / 人脸诊断日志 |
| `POSTURE_LOG_INTERVAL` | 1.0 | 坐姿实时输出间隔；驼背指数与该行其余指标同帧打印 |
| `MIN_SHOULDER_WIDTH` | 0.02 | 左右肩水平跨度下限，低于该值视为关键点退化 |
| `MIN_TRUNK_HEIGHT` | 0.02 | 肩髋纵向跨度下限，低于该值无法计算可靠脊柱角 |
| `POSTURE_MIN_VALID_FRAMES` | 3 | 连续有效姿态帧数达到该值后才允许参与驼背判定 |
| `POSTURE_NO_DATA_TIMEOUT` | 3.0 | 连续无有效姿态超过该时长后复位 `NORMAL` 并进入冷却（秒） |
| `SMOOTHING_RESET_FRAMES` | 15 | 连续多少帧无有效输入后清空平滑窗口历史 |
| `WARNING_COOLDOWN_SECONDS` | 10.0 | 任一警告状态消失后的冷却锁定时间（秒），期间屏蔽一切状态切换 |
| `USER_AWAY_TIMEOUT` | 15.0 | 连续多久未检测到有效人脸判定为用户离开（秒） |
| `USER_RETURN_DEBOUNCE` | 10.0 | 回归提示前人脸需连续稳定出现的防抖时长（秒） |
| `POMODORO_FOCUS_MINUTES` | 25 | 专注时长（分钟） |
| `POMODORO_BREAK_MINUTES` | 5 | 休息时长（分钟） |
| `FACE_TOO_CLOSE_RATIO` | 1.3 | 实时面部占比达到基线面部占比的该倍数即判定过近 |
| `FACE_TOO_CLOSE_THRESHOLD` | 0.4 | 尚未校准（基线缺失）时的兜底固定阈值 |
| `EAR_THRESHOLD` | 0.28 | 眼睛纵横比低于该值视为眼睑下垂 / 疲劳（实测睁眼≈0.46、眯眼≈0.32） |
| `BROW_DROP_RATIO` | 0.95 | 眉间距较本次会话参考值回落超过 5% 视为皱眉 |
| `TIRED_DURATION` | 8.0 | 低 EAR 累计多久判定为 `TIRED`（秒） |
| `ANXIOUS_DURATION` | 5.0 | 皱眉累计多久判定为 `ANXIOUS`（秒） |
| `EMOTION_DECAY_RATIO` | 0.5 | 条件解除后累计值每秒回退比例，短暂波动只回退不清零 |

### 气泡参数（ui/pet_widget.py）

| 常量 | 默认值 | 说明 |
| --- | --- | --- |
| `BUBBLE_DURATION_MS` | 5000 | 气泡展示时长（毫秒） |
| `BUBBLE_FONT_PX` | 30 | 气泡默认字号（像素）：警告 / 情绪 / 励志语气泡 |
| `BUBBLE_TIME_FONT_PX` | 50 | 计时中悬停 / 双击弹出的剩余时间气泡字号（像素） |
| `BUBBLE_PADDING_X` / `BUBBLE_PADDING_Y` | 18 / 12 | 文字与气泡边框的水平/垂直间距 |
| `BUBBLE_GAP` | 10 | 气泡底部与桌宠顶部的间距 |
| `BUBBLE_MIN_WIDTH` | 160 | 桌宠过小时的气泡最小可读宽度 |
| `BUBBLE_SHADOW_MARGIN` | 18 | 气泡容器为投影预留的边距 |
| `SINGLE_CLICK_EXTRA_MS` | 60 | 单击延迟在系统双击间隔之上的额外缓冲（毫秒） |

## 自测脚本

```powershell
.\venv\Scripts\python.exe test\test_camera.py        # 摄像头关键点可视化，按 q 退出
.\venv\Scripts\python.exe test\test_pose_metrics.py  # 指标 + 偏移，按 c 校准、q 退出
.\venv\Scripts\python.exe test\test_user_presence.py # 离开 / 回归判定单元测试（无需摄像头）
.\venv\Scripts\python.exe test\test_pet_clicks.py     # 桌宠单击 / 双击交互单元测试（无需摄像头）
.\venv\Scripts\python.exe test\test_calibration.py    # 校准向导 / 基线读写 / 跨线程指标传输单元测试
.\venv\Scripts\python.exe test\test_pomodoro.py       # 番茄钟跳过休息状态迁移单元测试
.\venv\Scripts\python.exe test\test_posture_validity.py # 无效帧 / 几何退化 / 无数据超时 / 输入闸门单元测试
.\venv\Scripts\python.exe test\test_emotion.py         # 情绪累计 / 眨眼容忍 / 相对皱眉阈值单元测试
```

## 打包

### 环境与依赖

- Windows 10/11 x64，Python 3.12（建议与已验证环境一致）
- 安装依赖：`pip install -r requirements.txt`（包含 mediapipe、opencv-python、PyQt5、pygame、matplotlib、pyinstaller）
- 已验证组合：Python 3.12 + PyQt5 5.15.11 + PyInstaller 6.22.3
- 必须保留 `PosturePet.spec` 与 `packaging_imports.py`：前者收集模型与素材，后者保证 cv2 / MediaPipe 先于 Qt 加载

### 打包步骤

```powershell
# 1. 在项目根目录激活虚拟环境
.\venv\Scripts\activate

# 2. 安装依赖（已安装可跳过）
pip install -r requirements.txt

# 3. 按 spec 打包（单文件、无控制台窗口）
python -m PyInstaller --noconfirm PosturePet.spec

# 4. 产物位置
dist\PosturePet.exe
```

构建缓存异常时可先执行 `python -m PyInstaller --clean --noconfirm PosturePet.spec`。

### spec 关键配置

| 配置 | 作用 |
| --- | --- |
| `datas = [('assests', 'assests')]` | 打包 GIF / BGM / 字体 / 背景主题素材 |
| `collect_data_files('mediapipe')` | 收集 MediaPipe 模型与二进制数据，缺失会导致检测静默失效 |
| `excludes=['jax', 'jaxlib', 'IPython']` | 排除无关大依赖，显著减小体积 |
| 注入 `packaging_imports` | 将其插到 `pyi_rth_pyqt5` 之前，避免 DLL 加载顺序问题 |
| `console=False` | 生成窗口程序，不弹出终端 |

### 数据位置

- 源码运行：`data/posture_pet.db`
- 打包运行：`%LOCALAPPDATA%\PosturePet\posture_pet.db`（单文件解压目录退出即清理，用户数据必须单独存放）

### 常见问题

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| 启动报 MediaPipe / cv2 DLL 加载失败 | Qt 先于 MediaPipe 被导入 | 确认 `packaging_imports.py` 存在且 spec 中的插入逻辑未被删除 |
| 打包后始终无人脸 / 姿态结果 | MediaPipe 模型数据未收集 | 确认 `collect_data_files('mediapipe')` 与 `assests` 均在 spec 中 |
| 打包后历史记录"丢失" | 单文件临时目录被清理 | 数据已改存 `%LOCALAPPDATA%`，检查目录写权限或杀毒拦截 |
| 生成的 exe 体积过大 | 未排除 jax / jaxlib | 保留 spec 中的 `excludes` |
| 双击无反应 | 缺少 VC++ 运行库或被杀毒隔离 | 安装 Microsoft VC++ 运行库，或将 exe 加入信任 |
| 更换图标 / 名称 | 需修改 spec | 在 `EXE(...)` 中设置 `name`、`icon` 后重新打包 |

## 常见问题

- **`ImportError: DLL load failed while importing _framework_bindings`**：本环境必须先导入 mediapipe 再导入 PyQt5，`main.py` 已按此顺序组织导入，请勿调整。
- **摄像头无法打开**：确认未被其他软件占用，程序会打印友好提示而不是崩溃。
- **界面字体回退**：优先加载 `assests/fonts/` 下的荆南麦圆体；文件缺失或注册失败时回退微软雅黑，仍不可用则使用系统默认字体，不会影响启动。
- **桌宠缺少 `too_close-1/2.GIF` 或 `warning-1/2.GIF`**：缺少警告图时会自动回退到 `warning-1.GIF`，请保证素材目录完整。
- **完成任务没有声音**：确认 `assests/bgms/finished_audio.m4a` 存在、设置页音量大于 0、系统输出设备正常；完成提示音为纯 AAC 音频，不再依赖 HEVC 扩展，也不会再出现黑色视频方框。若仍无法播放，终端会打印「完成音效无法播放，已跳过」，桌宠动图正常展示。
- **音效无声音**：先确认设置页音量滑块大于 0、系统输出设备正常；所有音效与完成提示音共用同一音量值。
- **首次启动弹出校准窗口 / 校准一直不开始**：首次启动数据库无基线时属于预期的强制校准；若倒计时不动，说明未同时检测到人体与有效人脸，请正对摄像头并保证光线充足。校准前会自动开启「坐姿识别」。
- **气泡不可见并出现 `UpdateLayeredWindowIndirect failed ... (参数错误)`**：这是 Windows 分层窗口更新失败，通常由「在顶层透明窗口上直接使用投影效果」导致脏矩形超出窗口范围。当前实现为「透明容器窗口 + 内部文字 QLabel」，投影只作用于内部标签，请勿把 `QGraphicsDropShadowEffect` 直接加回顶层气泡窗口。
- **情绪气泡长时间不触发**：`TIRED` 需 EAR 累计低于 0.28 达 8 秒、`ANXIOUS` 需眉间距较参考值回落 5% 累计 5 秒；查看终端 `[坐姿]` 行的 `ear=` / `brow=` 实测值，再调整 `EAR_THRESHOLD` / `BROW_DROP_RATIO` 与对应时长。

## 数据与隐私

- 视频帧仅在内存中处理，不做录制和上传。
- 所有记录保存在本地 `data/posture_pet.db`（已加入 `.gitignore`）。
- 删除该文件即可清空全部历史数据。

## 局限与改进方向

### 当前局限

1. **二维视觉判定存在固有限制**：MediaPipe 基于单目 RGB 画面估计关键点，头部俯仰、旋转与躯干侧倾在二维投影上相互耦合。实际使用中，微低头看键盘时头部前伸量可能被低估；侧身接听电话时双肩与髋部投影重合，脊柱角度波动明显，容易出现短暂漏报或误报。
2. **对取景与光线较敏感**：`PoseDetector` 要求耳、双肩、双髋关键点可见且置信度达标，而桌面摄像头通常只能拍到上半身。摄像头过低或距离过近导致髋部出画时，该帧会被判为无效而不参与判定；逆光、夜间仅靠屏幕补光时，关键点抖动也会带来偶发误判。
3. **阈值依赖个体校准，跨用户与跨设备迁移性有限**：头部偏差 `0.05`、脊柱偏差 `1.5°`、距离 1.3 倍等判定均建立在一次校准形成的基线上。更换座椅高度、显示器或调整摄像头俯仰后，旧基线会失效，但程序不会主动识别并提示重新校准；多人共用同一台设备时需要分别校准。
4. **情绪信号强度有限**：实测明显皱眉时眉间距比例仅回落约 7%，焦虑判定采用 5% 相对回落加 5 秒累计，属于弱信号推断。思考时的轻微皱眉可能不足以触发；强光下眯眼则可能被疲劳判定捕捉，需要结合个人使用习惯调参。
5. **单人、单摄像头、单机运行**：同一时间只跟踪一张人脸，不支持多用户档案；休息提醒以固定专注时长为主，尚未结合连续用眼时长、环境光照等上下文信息。
6. **交互与反馈维度有限**：提醒主要依赖桌宠气泡、音效与托盘图标，缺少系统级通知、专注趋势可视化与跨天对比；部分设置项位于 `utils/config.py`，普通用户调参成本较高。
7. **平台与分发限制**：当前仅在 Windows x64 上验证；单文件 exe 约 166 MB，首次启动需要解压，且未做代码签名，可能触发 SmartScreen 提示；暂未提供自动更新与崩溃上报。

### 未来改进方向

#### 检测与算法

- 引入时序模型（如 LSTM / TCN）对关键点序列建模，区分"低头看键盘"与"持续驼背"，降低单帧阈值判定的抖动。
- 结合人脸姿态角（yaw / pitch / roll）做视角归一化，减少侧身、俯仰对脊柱角度的影响；探索 3D 关键点或深度摄像头方案。
- 以个体自适应基线替代固定阈值：根据身高、座椅高度与摄像头位置自动学习，并在基线漂移时主动提示重新校准。
- 融合多模态信号（眨眼频率、PERCLOS、头部位移速度）提升疲劳判定鲁棒性；情绪判定引入更多面部动作单元（AU）特征，降低对单一眉间距的依赖。
- 增加置信度分级与"低置信度不判定"策略，配合遮挡、逆光、出画检测，进一步压低误报率。

#### 交互与体验

- 接入系统通知中心或原生 Toast，支持免打扰时段与提醒频率自定义。
- 提供专注趋势图表、周报 / 月报与坐姿热力图，支持按天、按周对比及数据导出。
- 完善首次使用引导与可视化校准反馈（实时关键点骨架、角度指示），降低校准失败率。
- 扩展桌宠动作与主题，支持自定义提醒文案、音效与动画。
- 设置项集中管理并提供"恢复默认"，关键阈值改为可视化滑杆调节。

#### 功能扩展

- 多用户档案与自动识别，适配家庭、共享办公等场景。
- 番茄钟与日程 / 待办深度联动，支持自定义长休息、白噪音与专注标签。
- 增加久坐提醒、喝水提醒、站坐交替建议等健康模块。
- 支持 CSV / JSON 数据导出与本地备份、恢复。

#### 性能与工程

- 降低空闲态 CPU / GPU 占用：按需降帧、动态分辨率、模型量级切换。
- 优化单文件打包体积与首启时间，提供 onedir 版本与增量更新方案。
- 提升自动化测试覆盖率（检测器、状态机、UI 交互），引入 CI 构建与静态检查。

#### 兼容性与分发

- 适配 macOS / Linux，抽象摄像头与系统通知接口。
- 验证多显示器与高 DPI 场景下的坐标、缩放一致性。
- 增加代码签名、自动更新、崩溃日志上报与隐私开关。

## 变更记录

### 2026-12-23 · 情绪检测修复

- 修正疲劳 / 焦虑几乎无法触发的问题：`EAR_THRESHOLD` 0.18 → 0.28，`TIRED_DURATION` 20 → 8 秒，`ANXIOUS_DURATION` 15 → 5 秒。
- 判定由"连续计时、一帧恢复即清零"改为"累计时长 + 按比例衰减"，眨眼不再打断累计，短暂波动也不会误报。
- 皱眉改为按面部宽度归一化的相对回落（默认 5%），不再依赖固定绝对值，消除距离与画幅导致的漂移。
- 姿态警告冷却期不再清零情绪累计，避免频繁坐姿提醒导致情绪永不触发。
- 终端 `[坐姿]` 行新增 `ear=` / `brow=` 实测值，便于现场调参；新增 `test_emotion.py`（10 例）。
- 打包章节补充依赖、spec 参数、数据路径与常见问题。

### 2026-12-22 · 距离阈值调整

- **将距离过近触发阈值由原有数值调整为 1.3 倍**：实时面部占比达到校准基线面部占比的 **1.3 倍**即立即触发 `TOO_CLOSE`，未校准时回退固定兜底阈值 0.40。
- 移除原固定阈值 + 持续 3 秒的等待逻辑，靠近即提醒；距离抑制与姿态判定共用同一阈值，避免逻辑分叉。
- 新增驼背指数与统一终端 `[坐姿]` / `[提示]` 输出；补充无效帧校验、髋部外推兼容与校准提示优化。
- 新增 `test_posture_validity.py`，并扩充距离阈值边界用例（基线 1.29 倍不触发、1.3 倍触发）。

### 2026-12-14 · 校准与稳定性

- 新增「坐姿与距离校准向导」：首次启动强制校准、设置区可「重新校准」；连续检测到人脸时采集 3 秒原始指标求均值写入 `user_baseline`，未检测到人则暂停倒计时，取消不覆盖旧基线。
- 姿态状态机改为按数据库基线动态计算偏差，移除写死的 `BASELINE_HEAD` / `BASELINE_SPINE`，仅保留 `DEFAULT_BASELINE` 作为回退值。
- 新增警告冷却锁：`WARNING` / `TOO_CLOSE` 任一消失后强制回到 `NORMAL` 并锁定 10 秒，期间屏蔽情绪、距离与一切状态切换，解决桌宠频繁抽搐。
- 新增用户离开检测与回归防抖：连续 15 秒无人脸自动暂停番茄钟并提示，回归需稳定 10 秒才提示，且不会自动恢复计时。
- 坐姿警告导致番茄钟暂停时，警告气泡追加「番茄钟已暂停，记得点击「继续」恢复计时哦！」。

### 2026-12-14 · 日志与交互

- 日志页新增「当天 / 本周 / 本月」时间维度切换，顶部展示专注次数、总时长、预警次数的统计总结，以及与上一周期的对比和坐姿评价。
- 数据库新增 `get_period_summary`、`get_previous_period_summary`、`get_period_records`，按自然日 / 周（周一起）/ 月统计。
- 桌宠皮肤切换改为**左键双击**；**左键单击**延迟至系统双击判定窗口结束后调出主窗口，右键仍可调出，避免单击 / 双击互相干扰。

### 2026-12-14 · 测试

- 新增 `test_user_presence.py`（10 例）、`test_pet_clicks.py`（9 例）、`test_calibration.py`（14 例），均为无需摄像头与显示器的单元测试。

### 历史版本（依据提交记录）

- 计时中悬停 / 点击气泡交互、待机 idle 循环与计时启动反馈（`start.GIF` + `start.mp3`）。
- 无感知疲劳与情绪关怀模块（EAR / 皱眉指数 → `TIRED` / `ANXIOUS`）。
- 待办事项编辑 / 删除与 SQLite 持久化，统一荆南麦圆体字体与界面布局。
- 基于 MediaPipe 的桌宠姿态守护与番茄钟基础系统。
