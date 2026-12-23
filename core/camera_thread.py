import time

import cv2

# 注意：本环境必须先导入 mediapipe 再导入 PyQt5，否则 mediapipe 会报
# "DLL load failed while importing _framework_bindings"，故此处调整了导入顺序
import utils.config as config
from core.emotion_state import EmotionStateMachine
from core.face_detector import FaceDetector
from core.pose_detector import PoseDetector
from core.posture_state import (
    CooldownGate,
    PostureInputGate,
    PostureStateMachine,
    hunchback_index,
)
from PyQt5.QtCore import QThread, pyqtSignal

# 人脸检测每两帧处理一次，节省资源
FACE_PROCESS_INTERVAL = 2

# 警告类状态：任一消失后都会触发冷却锁，期间屏蔽一切状态切换
WARNING_STATES = ("WARNING", "TOO_CLOSE")

# 离开 / 回归判定的丢帧容忍时间（秒）：短暂检测失败视为抖动，不打断连续计时
FACE_MISS_TOLERANCE_SECONDS = 1.0


def too_close_threshold(baseline):
    # 输入：当前校准基线 baseline（含 face_width）
    # 输出：距离过近的面部占比阈值；有基线时取基线 1.5 倍，缺失时回退固定阈值
    face_width = float((baseline or {}).get("face_width") or 0.0)
    if face_width > 0:
        return face_width * config.FACE_TOO_CLOSE_RATIO
    return config.FACE_TOO_CLOSE_THRESHOLD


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

    @staticmethod
    def _frame_quality(frame):
        # 输入：BGR 图像帧 frame
        # 输出：(亮度均值, 灰度标准差)，用于诊断画面是否正确捕获
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        mean, stddev = cv2.meanStdDev(gray)
        return float(mean[0][0]), float(stddev[0][0])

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

        # 显式设置采集分辨率：部分设备默认输出 640x480，人脸过小会导致检测失败
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, config.CAMERA_FRAME_WIDTH)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, config.CAMERA_FRAME_HEIGHT)
        actual_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        actual_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        print(f"[摄像头] 已打开设备索引 0，采集分辨率 {actual_width}x{actual_height}")

        detector = None
        face_detector = None
        state_machine = PostureStateMachine()
        emotion_machine = EmotionStateMachine()
        # 姿态输入闸门：过滤无效帧、统计无数据超时，避免无效数据直接触发驼背
        posture_gate = PostureInputGate()
        # 警告冷却锁：任一警告状态消失后锁定 NORMAL 一段时间，抑制状态抖动
        cooldown = CooldownGate()
        frame_index = 0
        face_width_ratio = 0.0
        # 最近一次人脸检测的原始结果：不受冷却期清零影响，供校准向导使用
        last_face_width = 0.0
        last_face_detected = False
        # 最近一次人脸指标，用于终端实时输出，便于按实测值微调阈值
        last_ear = 0.0
        last_brow_ratio = 0.0
        # 终端实时输出节流：结果变化或超过间隔时打印，避免每帧刷屏
        last_posture_log_time = 0.0
        last_posture_signature = None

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
                    # 清空情绪连续计时与姿态输入历史，避免重新开启后立刻误判
                    emotion_machine.reset()
                    posture_gate.reset()
                    self._last_emotion = None
                    self._away = False
                    self._last_face_time = None
                    self._return_start_time = None
                    time.sleep(0.05)
                    continue

                result = detector.process_frame(frame)

                # 取一次基线快照，保证本帧偏差与状态判定基于同一份基线
                baseline = self._baseline
                # 本帧实时指标：无效帧保持 None，终端输出统一显示为 "--"
                head_offset = None
                spine_offset = None
                current_index = None
                # 无效帧没有可信数值，不参与偏移计算，避免 None 或占位值被当成真实姿态
                if result["valid"]:
                    head_offset = result["head_forward"] - baseline["head_forward"]
                    spine_offset = result["spine_angle"] - baseline["spine_angle"]
                    # 驼背指数：头部 / 脊柱偏差相对各自阈值的百分比，100 为阈值线
                    current_index = hunchback_index(head_offset, spine_offset)
                    self.metrics_updated.emit(head_offset, spine_offset)

                now = time.time()
                # 校准期间冻结状态机：旧基线可能与当前穿衣/角度不符，
                # 若继续判定会在校准弹窗背后误报警告、播放音效甚至暂停番茄钟
                calibrating = self._calibrating
                # 冷却锁定期：屏蔽姿态 / 距离的状态判定与切换请求；
                # 情绪累计不受冷却影响，避免频繁警告导致疲劳 / 焦虑永不触发
                cooling = cooldown.is_locked(now)
                if calibrating:
                    state_machine.reset()
                    emotion_machine.reset()
                    face_width_ratio = 0.0
                    self._last_emotion = "NORMAL"
                    posture_state = state_machine.state
                    if self._last_state != "NORMAL":
                        # 校准开始时静默回到常态，避免结束后桌宠停留在旧警告动图
                        self._last_state = "NORMAL"
                        self.status_changed.emit("NORMAL")
                elif cooling:
                    state_machine.reset()
                    face_width_ratio = 0.0
                    posture_state = state_machine.state
                else:
                    # 离屏过近时身体出框，姿态角度不可信，优先交给距离提醒处理
                    proximity_active = (
                        face_width_ratio >= too_close_threshold(baseline)
                    )
                    usable, no_data_timeout = posture_gate.update(
                        result["valid"], now, blocked=proximity_active
                    )
                    if no_data_timeout:
                        # 长时间无有效姿态：清空历史，下方统一复位到 NORMAL 并进入冷却
                        posture_gate.reset()
                        state_machine.reset()
                        posture_state = "NORMAL"
                    else:
                        posture_state = state_machine.update(
                            result["head_forward"],
                            result["spine_angle"],
                            now,
                            baseline,
                            valid=usable,
                        )

                # 无有效检测结果时保持当前稳定状态，避免单帧丢失造成状态抖动或误报
                if posture_state == PostureStateMachine.UNKNOWN:
                    posture_state = (
                        self._last_state
                        if self._last_state in WARNING_STATES
                        else "NORMAL"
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
                    last_ear = face_result["ear"] if face_result["detected"] else 0.0
                    last_brow_ratio = (
                        face_result["brow_ratio"] if face_result["detected"] else 0.0
                    )
                    if not calibrating:
                        if face_result["detected"]:
                            if not cooling:
                                face_width_ratio = face_result["face_width_ratio"]
                            # 情绪判定独立于姿态冷却：冷却只屏蔽距离提醒，
                            # 不清零疲劳 / 焦虑累计，避免频繁警告导致情绪永不触发
                            emotion_state = emotion_machine.update(
                                face_result["ear"], face_result["brow_ratio"], now
                            )
                        else:
                            if not cooling:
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
                                    f"brow={face_result['brow_ratio']:.3f})"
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
                        "pose_reason": result["reason"],
                        "face_detected": last_face_detected,
                    }
                )

                # 距离过近：实时面部占比达到基线 1.5 倍即触发，不再等待固定时长；
                # 未校准（基线缺失）时回退到固定兜底阈值
                proximity_threshold = too_close_threshold(baseline)
                too_close = face_width_ratio >= proximity_threshold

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
                    posture_gate.reset()
                    face_width_ratio = 0.0
                    ui_state = "NORMAL"
                    print(
                        f"[检测] 警告状态消失 -> 进入冷却期 "
                        f"{cooldown.cooldown_seconds:.1f}s"
                    )

                if ui_state != self._last_state:
                    previous_state = self._last_state
                    self._last_state = ui_state
                    # 状态切换时立即给出明确终端提示，不必等到下一个输出周期
                    if ui_state == "WARNING":
                        index_text = (
                            "--" if current_index is None else f"{current_index:.1f}"
                        )
                        print(f"[提示] 坐姿异常：驼背指数={index_text}（阈值线 100）")
                    elif ui_state == "TOO_CLOSE":
                        baseline_face = float(baseline.get("face_width") or 0.0)
                        if baseline_face > 0:
                            detail = (
                                f"{face_width_ratio / baseline_face:.2f} 倍基线，"
                                f"阈值 {config.FACE_TOO_CLOSE_RATIO:.1f} 倍"
                            )
                        else:
                            detail = f"基线缺失，按兜底阈值 {proximity_threshold:.2f}"
                        print(
                            f"[提示] 距离过近：面部占比={face_width_ratio:.3f}"
                            f"（{detail}）"
                        )
                    elif previous_state in WARNING_STATES:
                        print("[提示] 姿态已恢复正常")
                    self.status_changed.emit(ui_state)

                # 统一终端输出：每 POSTURE_LOG_INTERVAL 秒或结果变化时打印一行，
                # 驼背指数与头部 / 脊柱偏差、面部占比同帧同步，便于对照排查
                if config.CAMERA_DEBUG_LOG:
                    if face_width_ratio >= proximity_threshold:
                        distance_text = "过近"
                    elif face_width_ratio >= proximity_threshold * 0.9:
                        distance_text = "接近"
                    else:
                        distance_text = "正常"
                    pose_text = (
                        "有效" if result["valid"] else f"无效({result['reason']})"
                    )
                    signature = (pose_text, last_face_detected, ui_state, distance_text)
                    if (
                        signature != last_posture_signature
                        or now - last_posture_log_time >= config.POSTURE_LOG_INTERVAL
                    ):
                        last_posture_signature = signature
                        last_posture_log_time = now
                        brightness, contrast = self._frame_quality(frame)
                        index_text = (
                            "--" if current_index is None else f"{current_index:.1f}"
                        )
                        head_text = "--" if head_offset is None else f"{head_offset:+.3f}"
                        spine_text = "--" if spine_offset is None else f"{spine_offset:+.2f}°"
                        print(
                            f"[坐姿] 驼背指数={index_text} 状态={ui_state} | "
                            f"头部偏差={head_text} 脊柱偏差={spine_text} | "
                            f"面部占比={last_face_width:.3f} 距离={distance_text} | "
                            f"姿态={pose_text} "
                            f"人脸={'检出' if last_face_detected else '未检出'} "
                            f"ear={last_ear:.2f} brow={last_brow_ratio:.3f} "
                            f"画面={brightness:.0f}/{contrast:.0f}"
                        )
        finally:
            self._running = False
            cap.release()
            cv2.destroyAllWindows()
            if detector is not None:
                detector.pose.close()
            if face_detector is not None:
                face_detector.face_mesh.close()
