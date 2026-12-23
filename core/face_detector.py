import math

import cv2
import mediapipe as mp

import utils.config as config
from utils.smoothing import MovingAverage

# FaceMesh 没有具名枚举，使用官方轮廓索引：
# 234 为左脸颊外缘，454 为右脸颊外缘
LEFT_FACE_EDGE_INDEX = 234
RIGHT_FACE_EDGE_INDEX = 454

# 眼睛六个关键点：左右眼角 + 上下眼睑（顺序与 EAR 公式一致）
LEFT_EYE_INDICES = (33, 160, 158, 133, 153, 144)
RIGHT_EYE_INDICES = (362, 385, 387, 263, 373, 380)

# 眉毛内侧端点与鼻梁中点（眉心），用于计算皱眉指数
LEFT_BROW_INNER_INDEX = 107
RIGHT_BROW_INNER_INDEX = 336
NOSE_BRIDGE_INDEX = 168


def _distance(point_a, point_b):
    # 输入：两个归一化关键点 point_a、point_b
    # 输出：两点在归一化坐标下的欧氏距离
    return math.hypot(point_a.x - point_b.x, point_a.y - point_b.y)


def _eye_aspect_ratio(landmarks, indices):
    # 输入：全部关键点 landmarks、单只眼睛的六个索引 indices
    # 输出：该眼睛的纵横比 EAR =（上下眼睑两组距离之和）/（2 × 左右眼角距离）
    p1, p2, p3, p4, p5, p6 = (landmarks[index] for index in indices)
    horizontal = _distance(p1, p4)
    if horizontal == 0:
        # 极端侧脸时眼角重合，返回 0 避免除零
        return 0.0
    vertical = _distance(p2, p6) + _distance(p3, p5)
    return vertical / (2 * horizontal)


class FaceDetector:
    """MediaPipe FaceMesh：面部宽度占比 + EAR + 皱眉指数。"""

    def __init__(self):
        # 输入：无
        # 输出：无，加载 FaceMesh 模型并创建平滑器
        self.mp_face_mesh = mp.solutions.face_mesh
        self.face_mesh = self.mp_face_mesh.FaceMesh(
            static_image_mode=False,
            max_num_faces=1,
            refine_landmarks=False,
            min_detection_confidence=config.FACE_DETECTION_CONFIDENCE,
            min_tracking_confidence=config.FACE_TRACKING_CONFIDENCE,
        )
        # 与姿态检测共用同一窗口大小，抑制关键点抖动
        self.ear_smoother = MovingAverage(config.SMOOTHING_WINDOW_SIZE)
        self.brow_smoother = MovingAverage(config.SMOOTHING_WINDOW_SIZE)

    def process_frame(self, frame):
        # 输入：BGR 图像帧 frame
        # 输出：字典
        #   detected：是否检出人脸
        #   face_width_ratio：面部宽度 / 画面宽度
        #   ear：双眼纵横比均值
        #   brow_furrow：眉到鼻梁的原始归一化距离（调试用）
        #   brow_ratio：眉到鼻梁距离 / 面部宽度（判定用，抵消距离与宽高比）
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = self.face_mesh.process(rgb_frame)

        if not results.multi_face_landmarks:
            return {
                "detected": False,
                "face_width_ratio": 0,
                "ear": 0.0,
                "brow_furrow": 0.0,
                "brow_ratio": 0.0,
            }

        height, width = frame.shape[:2]
        landmarks = results.multi_face_landmarks[0].landmark
        left_edge = landmarks[LEFT_FACE_EDGE_INDEX]
        right_edge = landmarks[RIGHT_FACE_EDGE_INDEX]
        # x 已按画面宽度归一化，差值即“面部宽度 / 画面宽度”
        ratio = abs(right_edge.x - left_edge.x)

        # 双眼 EAR 取均值，再经滑动平均平滑
        raw_ear = (
            _eye_aspect_ratio(landmarks, LEFT_EYE_INDICES)
            + _eye_aspect_ratio(landmarks, RIGHT_EYE_INDICES)
        ) / 2
        ear = self.ear_smoother.update(raw_ear)

        # 皱眉指数：眉毛内侧到鼻梁中点的垂直距离，换算为像素后
        # 再除以面部宽度像素，得到与距离、分辨率、画面宽高比无关的比例
        nose_y = landmarks[NOSE_BRIDGE_INDEX].y
        raw_furrow = (
            abs(landmarks[LEFT_BROW_INNER_INDEX].y - nose_y)
            + abs(landmarks[RIGHT_BROW_INNER_INDEX].y - nose_y)
        ) / 2
        face_width_px = max(ratio * width, 1.0)
        raw_ratio = (raw_furrow * height) / face_width_px
        brow_ratio = self.brow_smoother.update(raw_ratio)

        return {
            "detected": True,
            "face_width_ratio": ratio,
            "ear": ear,
            "brow_furrow": raw_furrow,
            "brow_ratio": brow_ratio,
        }
