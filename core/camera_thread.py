import time

import cv2

# 注意：本环境必须先导入 mediapipe 再导入 PyQt5，否则 mediapipe 会报
# "DLL load failed while importing _framework_bindings"，故此处调整了导入顺序
import utils.config as config
from core.emotion_state import EmotionStateMachine
from core.face_detector import FaceDetector
from core.pose_detector import PoseDetector
from core.posture_state import PostureStateMachine
from PyQt5.QtCore import QThread, pyqtSignal

# 人脸检测每两帧处理一次，节省资源
FACE_PROCESS_INTERVAL = 2


class CameraThread(QThread):
    """后台摄像头线程：姿态检测 + 状态判定，并把结果通过信号发给 UI。"""

    # 状态变化时发送（NORMAL / WARNING）
    status_changed = pyqtSignal(str)
    # 情绪状态变化时发送（NORMAL / TIRED / ANXIOUS），仅在切换瞬间发出
    emotion_changed = pyqtSignal(str)
    # 每帧发送头部前伸偏差与脊柱角度偏差
    metrics_updated = pyqtSignal(float, float)

    def __init__(self, parent=None):
        # 输入：可选父对象 parent
        # 输出：无
        super().__init__(parent)
        # 标志在 start() 之前就为 True：若初始化期间收到 stop()，循环会直接跳过
        self._running = True
        self._last_state = None
        # 上一次情绪状态，用于仅在切换时发信号，避免每帧刷气泡
        self._last_emotion = None
        # 坐姿识别开关：关闭时只保留采集循环，避免占用算力
        self._enabled = True

    def set_enabled(self, enabled):
        # 输入：是否开启坐姿识别 enabled
        # 输出：无，供 UI 复选框切换
        self._enabled = bool(enabled)

    def stop(self):
        # 输入：无
        # 输出：无；通知 run 循环退出，摄像头在 run 的 finally 中释放
        self._running = False

    def stop_and_wait(self, timeout=5000):
        # 输入：最长等待毫秒数 timeout
        # 输出：True 表示线程已完全结束；False 表示等待超时（线程仍在运行）
        self._running = False
        if not self.isRunning():
            return True
        if not self.wait(timeout):
            print("摄像头线程未能在预期时间内结束")
            return False
        return True

    def run(self):
        # 输入：无
        # 输出：无，后台静默采集，直到 stop()
        if not self._running:
            return

        try:
            cap = cv2.VideoCapture(0)
        except Exception as exc:
            # 设备驱动异常时 OpenCV 可能直接抛错
            self._running = False
            print(f"打开摄像头失败：{exc}。请确认摄像头已连接，且未被其他软件占用")
            return

        if not cap.isOpened():
            self._running = False
            print("无法打开默认摄像头。请确认摄像头已连接，且未被其他软件占用")
            return

        detector = None
        face_detector = None
        state_machine = PostureStateMachine()
        emotion_machine = EmotionStateMachine()
        frame_index = 0
        face_width_ratio = 0.0
        too_close_start = None

        try:
            detector = PoseDetector()
            face_detector = FaceDetector()
            while self._running:
                ok, frame = cap.read()
                if not ok:
                    print("读取摄像头画面失败，退出采集")
                    break

                # 水平镜像，画面方向与用户动作一致
                frame = cv2.flip(frame, 1)

                # 坐姿识别关闭时只空转，不推理也不发状态
                if not self._enabled:
                    # 清空情绪连续计时，避免重新开启后立刻误判
                    emotion_machine.reset()
                    self._last_emotion = None
                    time.sleep(0.05)
                    continue

                result = detector.process_frame(frame)

                head_offset = result["head_forward"] - config.BASELINE_HEAD
                spine_offset = result["spine_angle"] - config.BASELINE_SPINE
                self.metrics_updated.emit(head_offset, spine_offset)

                now = time.time()
                posture_state = state_machine.update(head_offset, spine_offset, now)

                # 人脸每两帧检测一次，未检测到人脸视为不靠近
                frame_index += 1
                if frame_index % FACE_PROCESS_INTERVAL == 0:
                    face_result = face_detector.process_frame(frame)
                    if face_result["detected"]:
                        face_width_ratio = face_result["face_width_ratio"]
                        emotion_state = emotion_machine.update(
                            face_result["ear"], face_result["brow_furrow"], now
                        )
                    else:
                        face_width_ratio = 0.0
                        # 离开画面时清空连续计时，重新出现后需重新累计
                        emotion_machine.reset()
                        emotion_state = emotion_machine.state

                    # 只在情绪状态切换的瞬间通知 UI，防止气泡反复闪烁
                    if emotion_state != self._last_emotion:
                        self._last_emotion = emotion_state
                        if face_result["detected"]:
                            print(
                                f"[检测] 情绪状态切换 -> {emotion_state} "
                                f"(ear={face_result['ear']:.3f}, "
                                f"brow={face_result['brow_furrow']:.3f})"
                            )
                        else:
                            print(
                                f"[检测] 情绪状态切换 -> {emotion_state}"
                                "（未检测到人脸，计时重置）"
                            )
                        self.emotion_changed.emit(emotion_state)

                # 面部占比连续超过阈值一段时间后判定为离屏幕过近
                if face_width_ratio > config.FACE_TOO_CLOSE_THRESHOLD:
                    if too_close_start is None:
                        too_close_start = now
                    too_close = now - too_close_start > config.FACE_TOO_CLOSE_DURATION
                else:
                    too_close_start = None
                    too_close = False

                # 离屏幕过近优先展示，恢复后回到姿态状态
                ui_state = "TOO_CLOSE" if too_close else posture_state
                if ui_state != self._last_state:
                    self._last_state = ui_state
                    print(f"[检测] 姿态状态切换 -> {ui_state}")
                    self.status_changed.emit(ui_state)
        finally:
            self._running = False
            cap.release()
            cv2.destroyAllWindows()
            if detector is not None:
                detector.pose.close()
            if face_detector is not None:
                face_detector.face_mesh.close()
