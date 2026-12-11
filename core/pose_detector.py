import math

import cv2
import mediapipe as mp

from utils.config import SMOOTHING_WINDOW_SIZE
from utils.smoothing import MovingAverage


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

    def process_frame(self, frame):
        # 输入：BGR 图像帧 frame
        # 输出：字典 {"detected": bool, "head_forward": float, "spine_angle": float}
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = self.pose.process(rgb_frame)

        if not results.pose_landmarks:
            return {"detected": False, "head_forward": 0, "spine_angle": 0}

        landmarks = results.pose_landmarks.landmark
        pose_landmark = self.mp_pose.PoseLandmark

        left_ear = landmarks[pose_landmark.LEFT_EAR]
        left_shoulder = landmarks[pose_landmark.LEFT_SHOULDER]
        right_shoulder = landmarks[pose_landmark.RIGHT_SHOULDER]
        left_hip = landmarks[pose_landmark.LEFT_HIP]
        right_hip = landmarks[pose_landmark.RIGHT_HIP]

        # 头部前伸：耳-肩水平距离 / 左右肩水平距离
        shoulder_width = abs(left_shoulder.x - right_shoulder.x)
        if shoulder_width > 0:
            head_forward_ratio = abs(left_ear.x - left_shoulder.x) / shoulder_width
        else:
            head_forward_ratio = 0.0

        # 脊柱倾斜角：肩部中点与髋部中点连线相对竖直方向的夹角（度）
        shoulder_mid_x = (left_shoulder.x + right_shoulder.x) / 2
        shoulder_mid_y = (left_shoulder.y + right_shoulder.y) / 2
        hip_mid_x = (left_hip.x + right_hip.x) / 2
        hip_mid_y = (left_hip.y + right_hip.y) / 2
        # 图像坐标 y 轴向下，故取 hip_mid_y - shoulder_mid_y 作为向上的分量
        spine_angle = math.degrees(
            math.atan2(shoulder_mid_x - hip_mid_x, hip_mid_y - shoulder_mid_y)
        )

        smoothed_head_forward = self.head_forward_smoother.update(head_forward_ratio)
        smoothed_spine_angle = self.spine_angle_smoother.update(spine_angle)

        return {
            "detected": True,
            "head_forward": smoothed_head_forward,
            "spine_angle": smoothed_spine_angle,
        }
