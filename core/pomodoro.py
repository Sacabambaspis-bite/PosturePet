from PyQt5.QtCore import QObject, QTimer, pyqtSignal

from utils.config import POMODORO_BREAK_MINUTES, POMODORO_FOCUS_MINUTES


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
    # 预留接口：专注中收到不良姿态提醒时发出，UI 层可据此弹出警告
    warning_requested = pyqtSignal()

    def __init__(self, parent=None):
        # 输入：可选父对象 parent
        # 输出：无，默认 25 分钟专注 / 5 分钟休息
        super().__init__(parent)
        self.focus_seconds = POMODORO_FOCUS_MINUTES * 60
        self.break_seconds = POMODORO_BREAK_MINUTES * 60
        self.state = self.IDLE
        self.remaining_seconds = self.focus_seconds

        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self._on_timeout)

    @property
    def is_focusing(self):
        # 输出：是否处于专注状态（暂停期间仍保持 FOCUSING，便于 UI 判断）
        return self.state == self.FOCUSING

    def start_focus(self):
        # 输入：无
        # 输出：无，重置剩余时间并开始专注计时
        self.remaining_seconds = self.focus_seconds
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
        # 输出：无，暂停后恢复专注计时
        if self.state == self.FOCUSING and not self.timer.isActive():
            self.timer.start()

    def reset(self):
        # 输入：无
        # 输出：无，回到 IDLE 并恢复完整专注时长
        self.timer.stop()
        self.remaining_seconds = self.focus_seconds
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

    def handle_posture_warning(self, posture_state=None):
        # 输入：姿态状态 posture_state（None 或 "WARNING"）
        # 输出：True 表示本次调用真正暂停了正在运行的计时；False 表示无需暂停或已暂停
        if posture_state is not None and posture_state != "WARNING":
            return False
        if not self.is_focusing:
            return False
        was_running = self.timer.isActive()
        self.pause()
        self.warning_requested.emit()
        return was_running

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
