# 主窗口基础配置
WINDOW_TITLE = "PosturePet"
WINDOW_WIDTH = 800
WINDOW_HEIGHT = 600

# 姿态平滑：滑动窗口帧数
SMOOTHING_WINDOW_SIZE = 15

# 基线值（测试环境下的绝对基线，运行时也会被校准流程覆盖）
BASELINE_HEAD = 0.28
BASELINE_SPINE = 0.0

# 报警阈值（达到这个偏移量就认为姿态不良）
THRESHOLD_HEAD = 0.05  # 头前伸偏差大于 0.05
THRESHOLD_SPINE = 1.5  # 脊柱角度偏差大于 1.5 度

# 持续触发时间（秒）
WARNING_DURATION = 2.0

# 番茄钟时长（分钟）
POMODORO_FOCUS_MINUTES = 25
POMODORO_BREAK_MINUTES = 5

# 离屏幕过近判定：面部宽度 / 画面宽度 超过阈值并持续一段时间
FACE_TOO_CLOSE_THRESHOLD = 0.4
FACE_TOO_CLOSE_DURATION = 3.0
