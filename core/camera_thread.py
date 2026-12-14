import time

import cv2

# 注意：本环境必须先导入 mediapipe 再导入 PyQt5，否则 mediapipe 会报
# "DLL load failed while importing _framework_bindings"，故此处调整了导入顺序
import utils.config as config
from core.emotion_state import EmotionStateMachine
from core.face_detector import FaceDetector
from core.pose_detector import PoseDetector
from core.posture_state import CooldownGate, PostureStateMachine
from PyQt5.QtCore import QThread, pyqtSignal

# 人脸检测每两帧处理一次，节省资源
FACE_PROCESS_INTERVAL = 2

# 警告类状态：任一消失后都会触发冷却锁，期间屏蔽一切状态切换
WARNING_STATES = ("WARNING", "TOO_CLOSE")

# 离开 / 回归判定的丢帧容忍时间（秒）：短暂检测失败视为抖动，不打断连续计时
FACE_MISS_TOLERANCE_SECONDS = 1.0


class CameraThread(QThread):
    """后台摄像头线程：姿态检测 + 状态判定，并把结果通过信号发给 UI。"""

    # 状态变化时发送（NORMAL / WARNING）
    status_changed = pyqtSignal(str)
    # 情绪状态变化时发送（NORMAL / TIRED / ANXIOUS），仅在切换瞬间发出
    emotion_changed = pyqtSignal(str)
    # 每帧发送头部前伸偏差与脊柱角度偏差（相对当前校准基线）
    metrics_updated = pyqtSignal(float, float)
    # 每帧发送原始指标字典，供校准向导累加求均值：
    # {"head_forward", "spine_angle", "face_width", "pose_detected", "face_detected"}
    metrics_ready = pyqtSignal(dict)
    # 连续 USER_AWAY_TIMEOUT 秒未检测到有效人脸时发出（用户离开）
    user_away = pyqtSignal()
    # 离开后重新检测到有效人脸并通过回归防抖时发出（用户回归）
    user_return = pyqtSignal()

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
        # 用户离开 / 回归判定：是否已判定离开、最后一次检测到人脸的时间、
        # 回归防抖的起始时间（人脸连续稳定出现的起点）
        self._away = False
        self._last_face_time = None
        self._return_start_time = None
        # 当前校准基线：主线程启动 / 校准完成后写入，run 循环每帧取一次快照
        self._baseline = dict(config.DEFAULT_BASELINE)
        # 校准标记：为 True 时冻结全部状态判定与提醒，仅继续上报原始指标
        self._calibrating = False

    def set_calibrating(self, calibrating):
        # 输入：是否正在校准 calibrating
        # 输出：无；校准期间屏蔽旧基线引发的告警、情绪、距离与离开判定
        self._calibrating = bool(calibrating)

    def set_baseline(self, baseline):
        # 输入：校准基线 baseline（head_forward / spine_angle / face_width）
        # 输出：无；主线程调用，整体替换 dict 保证 run 循环读到一致快照
        merged = dict(config.DEFAULT_BASELINE)
        if baseline:
            for key in merged:
                value = baseline.get(key)
                if value is not None:
                    merged[key] = float(value)
        self._baseline = merged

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

    def _update_user_presence(self, face_detected, current_time):
        # 输入：本帧是否检测到有效人脸 face_detected、当前时间戳 current_time（秒）
        # 输出：无；维护离开 / 回归判定，仅在状态切换瞬间发出一次信号
        if face_detected:
            self._last_face_time = current_time
            if not self._away:
                # 未判定离开时，人脸出现即清空回归防抖起点
                self._return_start_time = None
                return
            # 回归防抖：人脸需连续稳定出现 USER_RETURN_DEBOUNCE 秒才提示回归
            if self._return_start_time is None:
                self._return_start_time = current_time
            elif current_time - self._return_start_time >= config.USER_RETURN_DEBOUNCE:
                self._away = False
                self._return_start_time = None
                print(
                    f"[检测] 用户回归（人脸已稳定 "
                    f"{config.USER_RETURN_DEBOUNCE:.0f}s）-> 发出 user_return"
                )
                self.user_return.emit()
            return

        if self._last_face_time is None:
            # 首次采样就没有人脸：从现在开始累计离开时长
            self._last_face_time = current_time
            return

        # 短暂丢帧视为检测抖动：不打断连续性计时，避免误触发
        if current_time - self._last_face_time < FACE_MISS_TOLERANCE_SECONDS:
            return

        # 丢帧已超过容忍时间，回归防抖需要重新累计
        self._return_start_time = None
        # 连续 USER_AWAY_TIMEOUT 秒没有有效人脸（面部宽度为 0）判定为离开
        if (
            not self._away
            and current_time - self._last_face_time >= config.USER_AWAY_TIMEOUT
        ):
            self._away = True
            print(
                f"[检测] 用户离开（连续 {config.USER_AWAY_TIMEOUT:.0f}s "
                "未检测到有效人脸）-> 发出 user_away"
            )
            self.user_away.emit()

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
        # 警告冷却锁：任一警告状态消失后锁定 NORMAL 一段时间，抑制状态抖动
        cooldown = CooldownGate()
        frame_index = 0
        face_width_ratio = 0.0
        # 最近一次人脸检测的原始结果：不受冷却期清零影响，供校准向导使用
        last_face_width = 0.0
        last_face_detected = False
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
                    self._away = False
                    self._last_face_time = None
                    self._return_start_time = None
                    time.sleep(0.05)
                    continue

                result = detector.process_frame(frame)

                # 取一次基线快照，保证本帧偏差与状态判定基于同一份基线
                baseline = self._baseline
                head_offset = result["head_forward"] - baseline["head_forward"]
                spine_offset = result["spine_angle"] - baseline["spine_angle"]
                self.metrics_updated.emit(head_offset, spine_offset)

                now = time.time()
                # 校准期间冻结状态机：旧基线可能与当前穿衣/角度不符，
                # 若继续判定会在校准弹窗背后误报警告、播放音效甚至暂停番茄钟
                calibrating = self._calibrating
                # 冷却锁定期：屏蔽姿态 / 情绪 / 距离的全部状态判定与切换请求，
                # 所有连续计时归零，冷却结束后重新从零累计条件
                cooling = cooldown.is_locked(now)
                if calibrating:
                    state_machine.reset()
                    emotion_machine.reset()
                    too_close_start = None
                    face_width_ratio = 0.0
                    self._last_emotion = "NORMAL"
                    posture_state = state_machine.state
                    if self._last_state != "NORMAL":
                        # 校准开始时静默回到常态，避免结束后桌宠停留在旧警告动图
                        self._last_state = "NORMAL"
                        self.status_changed.emit("NORMAL")
                elif cooling:
                    state_machine.reset()
                    emotion_machine.reset()
                    too_close_start = None
                    face_width_ratio = 0.0
                    self._last_emotion = "NORMAL"
                    posture_state = state_machine.state
                else:
                    posture_state = state_machine.update(
                        result["head_forward"],
                        result["spine_angle"],
                        now,
                        baseline,
                    )

                # 人脸每两帧检测一次：离开 / 回归判定始终生效，
                # 冷却期只跳过情绪判定，情绪与距离触发仍被屏蔽
                frame_index += 1
                if frame_index % FACE_PROCESS_INTERVAL == 0:
                    face_result = face_detector.process_frame(frame)
                    last_face_detected = face_result["detected"]
                    last_face_width = (
                        face_result["face_width_ratio"]
                        if face_result["detected"]
                        else 0.0
                    )
                    if not cooling and not calibrating:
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

                    # 无论是否处于冷却期，都维护用户离开 / 回归判定；
                    # 校准期间冻结，避免校准中误发离开信号暂停番茄钟
                    if not calibrating:
                        self._update_user_presence(face_result["detected"], now)

                # 原始指标（未减基线）发给 UI：校准向导据此累加求均值；
                # 跨线程信号默认队列连接，槽在 UI 主线程执行，避免共享数据竞争
                self.metrics_ready.emit(
                    {
                        "head_forward": result["head_forward"],
                        "spine_angle": result["spine_angle"],
                        "face_width": last_face_width,
                        "pose_detected": result["detected"],
                        "face_detected": last_face_detected,
                    }
                )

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

                # 任一 WARNING 类状态消失：强制回到 NORMAL 并进入冷却锁定期，
                # 避免条件在阈值附近抖动时桌宠在警告与常态之间反复抽搐
                if (
                    not calibrating
                    and not cooling
                    and self._last_state in WARNING_STATES
                    and ui_state not in WARNING_STATES
                ):
                    cooldown.trigger(now)
                    state_machine.reset()
                    emotion_machine.reset()
                    too_close_start = None
                    face_width_ratio = 0.0
                    ui_state = "NORMAL"
                    if self._last_emotion not in (None, "NORMAL"):
                        self._last_emotion = "NORMAL"
                        self.emotion_changed.emit("NORMAL")
                    print(
                        f"[检测] 警告状态消失 -> 进入冷却期 "
                        f"{cooldown.cooldown_seconds:.1f}s"
                    )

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
