import time
from collections import deque

from PyQt5.QtCore import QObject, QTimer, pyqtSignal

from utils.config import POMODORO_BREAK_MINUTES, POMODORO_FOCUS_MINUTES

# 滑动时间窗口内累计足够多次坐姿警告才暂停，避免偶发抖动打断专注
POSTURE_WARNING_WINDOW_SECONDS = 60.0
POSTURE_WARNING_PAUSE_COUNT = 3


class Pomodoro(QObject):
    """番茄钟状态机：IDLE -> FOCUSING -> BREAKING -> IDLE。"""

    IDLE = "IDLE"
    FOCUSING = "FOCUSING"
    BREAKING = "BREAKING"

    # 每秒发送一次剩余秒数
    tick = pyqtSignal(int)
    # 状态变化时发送（IDLE / FOCUSING / BREAKING）
    state_changed = pyqtSignal(str)
    # 计时启动瞬间发出（与 timer.start 同一调用栈），用于同步触发启动动效/音效
    focus_started = pyqtSignal()
    # 坐姿警告达到暂停阈值时发出，UI 层据此切换为“继续”按钮
    warning_requested = pyqtSignal()
    # 是否处于“因坐姿问题暂停、等待手动恢复”的锁定状态
    posture_pause_changed = pyqtSignal(bool)

    def __init__(self, parent=None):
        # 输入：可选父对象 parent
        # 输出：无，默认 25 分钟专注 / 5 分钟休息
        super().__init__(parent)
        self.focus_seconds = POMODORO_FOCUS_MINUTES * 60
        self.break_seconds = POMODORO_BREAK_MINUTES * 60
        self.state = self.IDLE
        self.remaining_seconds = self.focus_seconds
        # 仅记录计时运行期间的 WARNING 切换事件，使用单调时钟避免系统改时影响窗口
        self._posture_warning_times = deque()
        self._posture_pause_active = False

        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self._on_timeout)

    @property
    def is_focusing(self):
        # 输出：是否处于专注状态（暂停期间仍保持 FOCUSING，便于 UI 判断）
        return self.state == self.FOCUSING

    @property
    def posture_pause_active(self):
        # 输出：是否因坐姿警告达到阈值而暂停，且尚未手动恢复
        return self._posture_pause_active

    def start_focus(self):
        # 输入：无
        # 输出：无，重置剩余时间、坐姿警告历史并开始专注计时
        self.remaining_seconds = self.focus_seconds
        self._posture_warning_times.clear()
        self._set_posture_pause_active(False)
        self._set_state(self.FOCUSING)
        self.timer.start()
        self.tick.emit(self.remaining_seconds)
        # 与计时启动同一调用栈内同步发出，确保动效/音效触发时机与计时完全一致
        self.focus_started.emit()

    def pause(self):
        # 输入：无
        # 输出：无，暂停计时但保留当前状态与剩余时间
        if self.timer.isActive():
            self.timer.stop()

    def resume(self):
        # 输入：无
        # 输出：无，手动恢复计时，并解除坐姿暂停的 WARNING 锁定
        if self.state == self.FOCUSING and not self.timer.isActive():
            self._set_posture_pause_active(False)
            self.timer.start()

    def reset(self):
        # 输入：无
        # 输出：无，回到 IDLE 并恢复完整专注时长
        self.timer.stop()
        self.remaining_seconds = self.focus_seconds
        self._posture_warning_times.clear()
        self._set_posture_pause_active(False)
        self._set_state(self.IDLE)
        self.tick.emit(self.remaining_seconds)

    def set_focus_minutes(self, minutes):
        # 输入：新的专注分钟数 minutes
        # 输出：True 表示已生效；False 表示当前非待机状态，未修改
        if self.state != self.IDLE:
            return False
        self.focus_seconds = max(int(minutes), 1) * 60
        self.remaining_seconds = self.focus_seconds
        self.tick.emit(self.remaining_seconds)
        return True

    def skip_break(self):
        # 输入：无
        # 输出：True 表示已跳过休息并回到待机；False 表示当前不在休息阶段
        if self.state != self.BREAKING:
            return False
        self.timer.stop()
        self.remaining_seconds = self.focus_seconds
        self._set_state(self.IDLE)
        self.tick.emit(self.remaining_seconds)
        return True

    def handle_posture_warning(self, posture_state=None, current_time=None):
        # 输入：姿态状态 posture_state（None 或 "WARNING"）、可选单调时间戳 current_time
        # 输出：True 表示 60 秒内第 3 次警告已暂停计时；False 表示仅累计或无需处理
        if posture_state is not None and posture_state != "WARNING":
            return False
        # 手动暂停、坐姿暂停、休息及待机期间均不累计，避免恢复后沿用无效警告
        if not self.is_focusing or not self.timer.isActive():
            return False

        now = time.monotonic() if current_time is None else float(current_time)
        while (
            self._posture_warning_times
            and now - self._posture_warning_times[0] > POSTURE_WARNING_WINDOW_SECONDS
        ):
            self._posture_warning_times.popleft()
        self._posture_warning_times.append(now)
        if len(self._posture_warning_times) < POSTURE_WARNING_PAUSE_COUNT:
            return False

        self._posture_warning_times.clear()
        self.pause()
        self._set_posture_pause_active(True)
        self.warning_requested.emit()
        return True

    def _set_posture_pause_active(self, active):
        # 输入：是否锁定坐姿暂停 active
        # 输出：无；仅在锁定状态变化时通知桌宠，手动 resume / reset 会传入 False
        active = bool(active)
        if active == self._posture_pause_active:
            return
        self._posture_pause_active = active
        self.posture_pause_changed.emit(active)

    def _set_state(self, state):
        # 输入：新状态 state
        # 输出：无，仅当状态变化时才发送 state_changed
        if state == self.state:
            return
        self.state = state
        self.state_changed.emit(state)

    def _on_timeout(self):
        # 输入：无（QTimer 每秒触发）
        # 输出：无，更新剩余时间并驱动状态迁移
        self.remaining_seconds = max(self.remaining_seconds - 1, 0)
        self.tick.emit(self.remaining_seconds)
        if self.remaining_seconds > 0:
            return

        if self.state == self.FOCUSING:
            # 专注结束，进入休息
            self.remaining_seconds = self.break_seconds
            self._set_state(self.BREAKING)
            self.tick.emit(self.remaining_seconds)
        elif self.state == self.BREAKING:
            # 休息结束，回到待机
            self.timer.stop()
            self.remaining_seconds = self.focus_seconds
            self._set_state(self.IDLE)
            self.tick.emit(self.remaining_seconds)
