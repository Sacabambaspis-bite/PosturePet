import math
import time

from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
)

from ui.font_setup import current_font_family

# 校准采集总时长与定时器步进（毫秒）
CALIBRATION_DURATION_MS = 3000
CALIBRATION_TICK_MS = 100
# 最近一次有效指标距今超过该时长，视为当前没有检测到人，倒计时暂停
METRICS_STALE_MS = 400

DIALOG_STYLE = """
QDialog {
    background-color: #FFFFFF;
}
QLabel#calibrationTitle {
    font-size: 30px;
    font-weight: 600;
    color: #1F2D3D;
}
QLabel#calibrationHint {
    font-size: 22px;
    color: #5A6B85;
}
QLabel#calibrationCountdown {
    font-size: 84px;
    font-weight: 600;
    color: #2dd1b3;
}
QLabel#calibrationStatus {
    font-size: 20px;
    color: #7A8AA0;
}
QProgressBar {
    border: none;
    border-radius: 8px;
    background-color: rgba(201, 214, 232, 150);
    height: 16px;
    text-align: center;
}
QProgressBar::chunk {
    border-radius: 8px;
    background-color: #2dd1b3;
}
QPushButton#calibrationCancel {
    background-color: rgba(255, 255, 255, 180);
    color: #5A6B85;
    border: 1px solid rgba(201, 214, 232, 180);
    border-radius: 9px;
    padding: 8px 22px;
    font-size: 22px;
}
QPushButton#calibrationCancel:hover {
    background-color: rgba(240, 246, 255, 230);
}
"""


class CalibrationDialog(QDialog):
    """坐姿与距离校准向导：采集 3 秒有效指标并写入基线。"""

    # 校准完成时发出，携带 {"head_forward", "spine_angle", "face_width"}
    calibration_finished = pyqtSignal(dict)

    def __init__(self, db, parent=None):
        # 输入：数据库实例 db、可选父窗口 parent
        # 输出：无；构建弹窗与采集计时器（不自动开始）
        super().__init__(parent)
        self._db = db
        self._active = False
        self._remaining_ms = CALIBRATION_DURATION_MS
        # 有效样本累计值：只在主线程（handle_metrics 槽）中读写
        self._sum_head = 0.0
        self._sum_spine = 0.0
        self._sum_face = 0.0
        self._sample_count = 0
        # 最近一次有效指标的时间戳（秒，monotonic）
        self._last_valid_time = None
        # 最近一次无效原因对应的提示：区分人脸未检出与上半身未识别
        self._hint = "未检测到人，请坐正并正对摄像头…"

        self.setWindowTitle("坐姿与距离校准")
        self.setModal(True)
        self.setFixedWidth(440)
        self.setStyleSheet(DIALOG_STYLE)

        title = QLabel("坐姿与距离校准")
        title.setObjectName("calibrationTitle")
        title.setAlignment(Qt.AlignCenter)

        hint = QLabel("请坐直身体，保持头部端正，正视屏幕，保持 3 秒不动。")
        hint.setObjectName("calibrationHint")
        hint.setWordWrap(True)
        hint.setAlignment(Qt.AlignCenter)

        self.countdown_label = QLabel("3")
        self.countdown_label.setObjectName("calibrationCountdown")
        self.countdown_label.setAlignment(Qt.AlignCenter)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(16)

        self.status_label = QLabel("正在等待摄像头数据…")
        self.status_label.setObjectName("calibrationStatus")
        self.status_label.setAlignment(Qt.AlignCenter)
        self.status_label.setWordWrap(True)

        self.cancel_button = QPushButton("取消")
        self.cancel_button.setObjectName("calibrationCancel")
        self.cancel_button.setCursor(Qt.PointingHandCursor)
        # 关闭自动默认按钮：避免在校准过程中按回车误触“取消”
        self.cancel_button.setAutoDefault(False)
        self.cancel_button.setDefault(False)
        self.cancel_button.clicked.connect(self.reject)

        button_row = QHBoxLayout()
        button_row.addStretch(1)
        button_row.addWidget(self.cancel_button)
        button_row.addStretch(1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 26, 32, 22)
        layout.setSpacing(12)
        layout.addWidget(title)
        layout.addWidget(hint)
        layout.addWidget(self.countdown_label)
        layout.addWidget(self.progress_bar)
        layout.addWidget(self.status_label)
        layout.addLayout(button_row)

        # 采集计时器：驱动倒计时与进度条，只有检测到有效人脸时才推进
        self._timer = QTimer(self)
        self._timer.setInterval(CALIBRATION_TICK_MS)
        self._timer.timeout.connect(self._on_tick)

        font = self.font()
        font.setFamily(current_font_family())
        self.setFont(font)

    def start(self):
        # 输入：无
        # 输出：无；重置采集状态并启动倒计时
        self._active = True
        self._remaining_ms = CALIBRATION_DURATION_MS
        self._sum_head = 0.0
        self._sum_spine = 0.0
        self._sum_face = 0.0
        self._sample_count = 0
        self._last_valid_time = None
        # 重置提示，避免上一次校准残留的无效原因影响新一轮提示
        self._hint = "未检测到人，请坐正并正对摄像头…"
        self.countdown_label.setText("3")
        self.progress_bar.setValue(0)
        self.status_label.setText("正在等待摄像头数据…")
        self._timer.start()

    def handle_metrics(self, data):
        # 输入：CameraThread 跨线程信号传来的指标字典
        # 输出：无；在主线程累加有效样本（槽由 Qt 队列连接调度，无共享写竞争）
        if not self._active:
            return
        if not self._is_valid(data):
            self._hint = self._invalid_hint(data)
            self.status_label.setText(self._hint)
            return
        self._last_valid_time = time.monotonic()
        self._sum_head += float(data.get("head_forward", 0.0))
        self._sum_spine += float(data.get("spine_angle", 0.0))
        self._sum_face += float(data.get("face_width", 0.0))
        self._sample_count += 1
        self._hint = "正在采集，请保持不动…"
        self.status_label.setText(self._hint)

    @staticmethod
    def _invalid_hint(data):
        # 输入：指标字典 data
        # 输出：与真实原因匹配的提示，避免把"上半身未识别"误报成"未检测到人脸"
        if not data or not data.get("face_detected"):
            return "未检测到人脸，请正对摄像头…"
        reason = data.get("pose_reason") or "未检测到完整上半身"
        return f"未检测到上半身（{reason}），请调整坐姿或摄像头角度…"

    @staticmethod
    def _is_valid(data):
        # 输入：指标字典 data
        # 输出：True 表示同时检测到人体与有效人脸
        if not data:
            return False
        return bool(data.get("pose_detected")) and float(
            data.get("face_width", 0.0)
        ) > 0

    def _on_tick(self):
        # 输入：无（QTimer 每 CALIBRATION_TICK_MS 触发）
        # 输出：无；有有效人脸才推进倒计时，否则暂停并提示
        if not self._active:
            return
        now = time.monotonic()
        if (
            self._last_valid_time is None
            or (now - self._last_valid_time) * 1000 > METRICS_STALE_MS
        ):
            # 使用最近一次的真实原因提示，避免画面正常却误报未检测到人
            self.status_label.setText(self._hint)
            return

        self._remaining_ms = max(self._remaining_ms - CALIBRATION_TICK_MS, 0)
        seconds = max(math.ceil(self._remaining_ms / 1000), 1)
        self.countdown_label.setText(str(seconds))
        self.progress_bar.setValue(
            int(
                (CALIBRATION_DURATION_MS - self._remaining_ms)
                * 100
                / CALIBRATION_DURATION_MS
            )
        )
        if self._remaining_ms <= 0:
            self._finish()

    def _finish(self):
        # 输入：无
        # 输出：无；求均值写入数据库，发出 calibration_finished 并关闭弹窗
        self._active = False
        self._timer.stop()
        if self._sample_count == 0:
            self.status_label.setText("未采集到有效数据，请调整后重试")
            return

        baseline = {
            "head_forward": self._sum_head / self._sample_count,
            "spine_angle": self._sum_spine / self._sample_count,
            "face_width": self._sum_face / self._sample_count,
        }
        self.progress_bar.setValue(100)
        self.countdown_label.setText("完成")
        if not self._db.save_baseline(
            baseline["head_forward"],
            baseline["spine_angle"],
            baseline["face_width"],
        ):
            print("[校准] 基线写入数据库失败，本次仅在运行时生效")
        print(
            f"[校准] 完成：head={baseline['head_forward']:.3f}, "
            f"spine={baseline['spine_angle']:.2f}, "
            f"face={baseline['face_width']:.3f}, 样本={self._sample_count}"
        )
        self.calibration_finished.emit(baseline)
        # 先停留片刻展示「完成 / 100%」，再自动关闭，给用户明确的成功反馈
        QTimer.singleShot(500, self.accept)

    def keyPressEvent(self, event):
        # 输入：按键事件 event
        # 输出：无；回车不触发任何按钮，避免误取消强制校准（Esc 仍可退出）
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            event.accept()
            return
        super().keyPressEvent(event)

    def reject(self):
        # 输入：无
        # 输出：无；取消校准时停止计时，不写入任何基线
        self._active = False
        self._timer.stop()
        super().reject()

    def showEvent(self, event):
        # 输入：显示事件 event
        # 输出：无；父窗口可见时相对父窗口居中，否则按屏幕可用区域居中
        super().showEvent(event)
        self.adjustSize()
        parent = self.parentWidget()
        screen = QApplication.primaryScreen()
        if parent is not None and parent.isVisible():
            center = parent.frameGeometry().center()
        elif screen is not None:
            # 首次启动主窗口尚未显示，按屏幕居中避免弹窗跑到左上角
            center = screen.availableGeometry().center()
        else:
            center = self.rect().center()
        self.move(
            center.x() - self.width() // 2,
            center.y() - self.height() // 2,
        )
