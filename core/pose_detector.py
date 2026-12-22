import math

import cv2
import mediapipe as mp

import utils.config as config
from utils.config import SMOOTHING_WINDOW_SIZE
from utils.smoothing import MovingAverage


def is_frame_valid(frame):
    # 输入：BGR 图像帧 frame
    # 输出：(bool, reason)；亮度或对比度过低时判定为遮挡 / 无有效画面
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    mean, stddev = cv2.meanStdDev(gray)
    brightness = float(mean[0][0])
    contrast = float(stddev[0][0])
    if brightness < config.FRAME_MIN_BRIGHTNESS:
        return False, "画面过暗"
    if contrast < config.FRAME_MIN_STDDEV:
        return False, "画面无有效纹理"
    return True, None


def invalid_result(reason):
    # 输入：不可信原因 reason
    # 输出：统一的无效结果；数值置 None，避免下游把占位值当成真实测量值
    return {
        "valid": False,
        "detected": False,
        "reason": reason,
        "head_forward": None,
        "spine_angle": None,
    }


class PoseDetector:
    """基于 MediaPipe Pose 的姿态检测，输出头部前伸比例与脊柱倾斜角。"""

    def __init__(self):
        # 输入：无
        # 输出：无，内部初始化 Pose 模型与两个平滑器
        self.mp_pose = mp.solutions.pose
        self.pose = self.mp_pose.Pose(
            static_image_mode=False,
            model_complexity=1,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5,
        )
        self.head_forward_smoother = MovingAverage(SMOOTHING_WINDOW_SIZE)
        self.spine_angle_smoother = MovingAverage(SMOOTHING_WINDOW_SIZE)
        # 连续无有效输入的帧数，用于决定何时清空平滑历史
        self._lost_frames = 0

    def process_frame(self, frame):
        # 输入：BGR 图像帧 frame
        # 输出：字典
        #   valid：本帧姿态是否可信，False 时数值为 None
        #   detected：是否检出可信的人体关键点
        #   reason：不可信原因（画面过暗 / 未检测到人体 / 关键点不可信等）
        #   head_forward / spine_angle：仅 valid 为 True 时为有效数值
        frame_ok, reason = is_frame_valid(frame)
        if not frame_ok:
            return self._invalid(reason)

        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = self.pose.process(rgb_frame)

        if not results.pose_landmarks:
            return self._invalid("未检测到人体")

        landmarks = results.pose_landmarks.landmark
        pose_landmark = self.mp_pose.PoseLandmark

        left_ear = landmarks[pose_landmark.LEFT_EAR]
        left_shoulder = landmarks[pose_landmark.LEFT_SHOULDER]
        right_shoulder = landmarks[pose_landmark.RIGHT_SHOULDER]
        left_hip = landmarks[pose_landmark.LEFT_HIP]
        right_hip = landmarks[pose_landmark.RIGHT_HIP]

        # 耳部与肩部必须清晰可见：任一不可信则整帧无效，
        # 避免人体出框、被遮挡时用外推坐标算出伪姿态
        reason = self._validate_landmarks(
            (left_ear, left_shoulder, right_shoulder),
            config.LANDMARK_COORD_RANGE,
            check_visibility=True,
        )
        if reason is None:
            # 桌面摄像头通常只拍到上半身，髋部允许落在画面下沿之外，
            # 只校验外推坐标是否在合理范围，避免正常取景被判成无效帧
            reason = self._validate_landmarks(
                (left_hip, right_hip),
                config.HIP_COORD_RANGE,
                check_visibility=False,
            )
        if reason is not None:
            return self._invalid(reason)

        # 头部前伸：耳-肩水平距离 / 左右肩水平距离
        shoulder_width = abs(left_shoulder.x - right_shoulder.x)
        shoulder_mid_x = (left_shoulder.x + right_shoulder.x) / 2
        shoulder_mid_y = (left_shoulder.y + right_shoulder.y) / 2
        hip_mid_x = (left_hip.x + right_hip.x) / 2
        hip_mid_y = (left_hip.y + right_hip.y) / 2
        # 图像坐标 y 轴向下，正常坐姿下髋部应位于肩部下方
        trunk_height = hip_mid_y - shoulder_mid_y

        # 几何退化保护：跨度太小说明关键点不可靠，不能强行计算比例与角度
        if shoulder_width < config.MIN_SHOULDER_WIDTH:
            return self._invalid("肩部关键点过于集中")
        if trunk_height < config.MIN_TRUNK_HEIGHT:
            return self._invalid("肩髋纵向跨度不足")

        head_forward_ratio = abs(left_ear.x - left_shoulder.x) / shoulder_width
        # 脊柱倾斜角：肩部中点与髋部中点连线相对竖直方向的夹角（度）
        spine_angle = math.degrees(
            math.atan2(shoulder_mid_x - hip_mid_x, trunk_height)
        )

        # 仅在有效帧更新平滑窗口，避免无效数据污染滑动平均
        smoothed_head_forward = self.head_forward_smoother.update(head_forward_ratio)
        smoothed_spine_angle = self.spine_angle_smoother.update(spine_angle)
        self._lost_frames = 0

        return {
            "valid": True,
            "detected": True,
            "reason": None,
            "head_forward": smoothed_head_forward,
            "spine_angle": smoothed_spine_angle,
        }

    @staticmethod
    def _validate_landmarks(points, coord_range, check_visibility=True):
        # 输入：参与判定的关键点 points、允许的归一化坐标范围 coord_range、
        #      是否校验可见度 check_visibility
        # 输出：None 表示全部可信，否则返回首个不可信原因
        low, high = coord_range
        for point in points:
            if check_visibility and point.visibility < config.LANDMARK_MIN_VISIBILITY:
                return "关键点可见度不足"
            if not (low <= point.x <= high and low <= point.y <= high):
                return "关键点超出画面"
        return None

    def _invalid(self, reason):
        # 输入：不可信原因 reason
        # 输出：无效结果；连续无效达到阈值后清空平滑历史
        self._lost_frames += 1
        if self._lost_frames >= config.SMOOTHING_RESET_FRAMES:
            self.head_forward_smoother.reset()
            self.spine_angle_smoother.reset()
        return invalid_result(reason)
