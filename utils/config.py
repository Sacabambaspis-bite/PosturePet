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

# 画面有效性：摄像头遮挡 / 无有效画面时亮度均值或对比度过低
FRAME_MIN_BRIGHTNESS = 15.0
FRAME_MIN_STDDEV = 6.0

# 姿态关键点有效性：可见度不足或坐标明显出框时，本帧姿态不可信
# 耳部与肩部必须清晰可见；桌面摄像头取景下髋部常落在画面下沿之外，
# 因此髋部仅校验坐标范围，不要求可见度，避免整帧被误判为无效
LANDMARK_MIN_VISIBILITY = 0.5
LANDMARK_COORD_RANGE = (-0.15, 1.15)
# 髋部允许的外推坐标范围：覆盖上半身取景，同时拦截极端出框
HIP_COORD_RANGE = (-0.5, 1.8)

# 人脸检测置信度（FaceMesh）：正脸清晰时 0.5 足够，光线较差可适当降低
FACE_DETECTION_CONFIDENCE = 0.5
FACE_TRACKING_CONFIDENCE = 0.5

# 摄像头采集分辨率：显式设置避免部分设备默认输出过低分辨率导致人脸过小
CAMERA_FRAME_WIDTH = 1280
CAMERA_FRAME_HEIGHT = 720
# 诊断日志：定期打印画面质量、姿态与人脸检测结果，便于定位设备 / 取景问题
CAMERA_DEBUG_LOG = True
# 坐姿实时输出间隔（秒）：驼背指数与偏差、面部占比同帧打印
POSTURE_LOG_INTERVAL = 1.0

# 关键点几何退化保护：肩宽 / 肩髋纵向跨度低于下限时无法算出可靠角度
MIN_SHOULDER_WIDTH = 0.02
MIN_TRUNK_HEIGHT = 0.02

# 连续有效姿态帧数达到该值后才允许参与驼背判定，过滤单帧误检
POSTURE_MIN_VALID_FRAMES = 3

# 连续无有效姿态帧超过该时长（秒）后复位到 NORMAL 并进入冷却
POSTURE_NO_DATA_TIMEOUT = 3.0

# 平滑器连续多少帧无有效输入后清空历史，避免恢复后混入旧姿态
SMOOTHING_RESET_FRAMES = 15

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

# 离屏幕过近判定：实时面部占比达到基线面部占比的该倍数即触发，
# 相比固定阈值更能适应不同取景距离与摄像头视场角
FACE_TOO_CLOSE_RATIO = 1.3
# 尚未校准（基线面部占比为 0）时的兜底固定阈值
FACE_TOO_CLOSE_THRESHOLD = 0.4

# 疲劳 / 情绪关怀：EAR（眼睛纵横比）低于阈值视为眼睑下垂、眼睛疲劳
# 实测正脸睁眼约 0.46、眯眼约 0.32，0.28 能在明显下垂时触发且不误伤正常睁眼
EAR_THRESHOLD = 0.28
# 皱眉指数：实时值低于本次会话参考值的该比例视为持续皱眉
# 实测中性约 0.126、明显皱眉约 0.117，按 5% 相对回落判定，避免绝对值随距离漂移
BROW_DROP_RATIO = 0.95
# 条件累计满足多久后进入对应情绪状态（秒）
TIRED_DURATION = 8.0
ANXIOUS_DURATION = 5.0
# 条件解除后累计值的每秒衰减比例：短暂波动只回退、不清零，避免漏报与误报
EMOTION_DECAY_RATIO = 0.5
