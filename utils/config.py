import sys
from pathlib import Path

# 主窗口基础配置
WINDOW_TITLE = "PosturePet"
WINDOW_WIDTH = 800
WINDOW_HEIGHT = 600

# 默认专注目标文案与偏好设置
DEFAULT_TARGET = "保持坐姿专注"
VOLUME = 50
PET_SCALE = 100

# 全局界面字体：使用随项目分发的 OTF，加载失败时回退到系统字体
FONT_FILE_NAME = "assests/fonts/荆南麦圆体KingnamMaiyuan.otf"
FALLBACK_FONT_FAMILY = "Microsoft YaHei"


def resource_path(relative):
    # 输入：相对于项目根目录的资源路径 relative
    # 输出：绝对路径；兼容 PyInstaller 打包后的临时解压目录
    base = getattr(sys, "_MEIPASS", None)
    if base is None:
        base = Path(__file__).resolve().parent.parent
    return str(Path(base) / relative)


FONT_FILE = resource_path(FONT_FILE_NAME)


# 姿态平滑：滑动窗口帧数
SMOOTHING_WINDOW_SIZE = 15

# 校准基线的默认回退值：首次启动数据库无记录时暂用，并会强制弹出校准向导
DEFAULT_BASELINE = {
    "head_forward": 0.28,
    "spine_angle": 0.0,
    "face_width": 0.0,
}

# 报警阈值（达到这个偏移量就认为姿态不良）
THRESHOLD_HEAD = 0.05  # 头前伸偏差大于 0.05
THRESHOLD_SPINE = 1.5  # 脊柱角度偏差大于 1.5 度

# 持续触发时间（秒）
WARNING_DURATION = 2.0

# 警告冷却锁：任一 WARNING 类状态（坐姿警告 / 离屏过近）消失后，
# 桌宠强制回到 NORMAL 并锁定该时长（秒），期间屏蔽一切状态切换请求
WARNING_COOLDOWN_SECONDS = 10.0

# 用户离开 / 回归判定（秒）
# 连续该时长未检测到有效人脸（面部宽度为 0）判定为用户离开
USER_AWAY_TIMEOUT = 15.0
# 离开后重新检测到人脸，需连续稳定出现该时长（防抖）才提示回归
USER_RETURN_DEBOUNCE = 10.0

# 番茄钟时长（分钟）
POMODORO_FOCUS_MINUTES = 25
POMODORO_BREAK_MINUTES = 5

# 离屏幕过近判定：面部宽度 / 画面宽度 超过阈值并持续一段时间
FACE_TOO_CLOSE_THRESHOLD = 0.4
FACE_TOO_CLOSE_DURATION = 3.0

# 疲劳 / 情绪关怀：EAR（眼睛纵横比）低于阈值视为闭眼或长时间不眨眼
EAR_THRESHOLD = 0.18
# 皱眉指数（眉毛内侧到鼻梁的垂直距离）低于阈值视为持续皱眉
# 该数值与摄像头分辨率、坐姿距离相关，可依据实际画面微调
BROW_THRESHOLD = 0.02
# 连续满足条件多久后进入对应情绪状态（秒）
TIRED_DURATION = 20.0
ANXIOUS_DURATION = 15.0
