import cv2
import mediapipe as mp

# FaceMesh 没有具名枚举，使用官方轮廓索引：
# 234 为左脸颊外缘，454 为右脸颊外缘
LEFT_FACE_EDGE_INDEX = 234
RIGHT_FACE_EDGE_INDEX = 454


class FaceDetector:
    """MediaPipe FaceMesh：以面部宽度占画面比例近似“离屏幕距离”。"""

    def __init__(self):
        # 输入：无
        # 输出：无，加载 FaceMesh 模型
        self.mp_face_mesh = mp.solutions.face_mesh
        self.face_mesh = self.mp_face_mesh.FaceMesh(
            static_image_mode=False,
            max_num_faces=1,
            refine_landmarks=False,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5,
        )

    def process_frame(self, frame):
        # 输入：BGR 图像帧 frame
        # 输出：字典 {"detected": bool, "face_width_ratio": float}
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = self.face_mesh.process(rgb_frame)

        if not results.multi_face_landmarks:
            return {"detected": False, "face_width_ratio": 0}

        landmarks = results.multi_face_landmarks[0].landmark
        left_edge = landmarks[LEFT_FACE_EDGE_INDEX]
        right_edge = landmarks[RIGHT_FACE_EDGE_INDEX]
        # x 已按画面宽度归一化，差值即“面部宽度 / 画面宽度”
        ratio = abs(right_edge.x - left_edge.x)
        return {"detected": True, "face_width_ratio": ratio}
