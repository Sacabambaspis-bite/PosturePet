import matplotlib
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

import utils.config as config


def _setup_chinese_font():
    # 输入：无
    # 输出：无；优先使用本地中文字体，找不到时回退并打印提示
    candidates = ["SimHei", "Microsoft YaHei", "SimSun", "Arial Unicode MS"]
    available = {font.name for font in matplotlib.font_manager.fontManager.ttflist}
    matplotlib.rcParams["axes.unicode_minus"] = False
    for name in candidates:
        if name in available:
            matplotlib.rcParams["font.sans-serif"] = [name]
            return
    print("警告：未找到可用的中文字体，图表中的中文可能显示为方框")


_setup_chinese_font()


class ReportWindow(QDialog):
    """今日坐姿健康报告：按小时统计不良姿态次数的柱状图窗口。"""

    def __init__(self, hourly_counts, parent=None):
        # 输入：每小时不良姿态次数列表 hourly_counts（长度 24）、可选父窗口 parent
        # 输出：无
        super().__init__(parent)
        self.setWindowTitle("今日坐姿健康报告")
        self.resize(680, 420)

        figure = Figure(figsize=(6.8, 4.2), tight_layout=True)
        canvas = FigureCanvasQTAgg(figure)
        axes = figure.add_subplot(111)
        self.axes = axes
        axes.bar(range(len(hourly_counts)), hourly_counts, color="#4C9AFF", width=0.7)
        axes.set_title("今日坐姿健康报告", fontsize=14)
        axes.set_xlabel("小时")
        axes.set_ylabel("不良姿态次数")
        axes.set_xticks(range(0, 24, 2))
        axes.set_xlim(-0.6, 23.6)
        axes.set_ylim(0, max(hourly_counts) + 1)
        axes.grid(axis="y", linestyle="--", alpha=0.4)

        layout = QVBoxLayout()
        layout.addWidget(canvas)
        self.setLayout(layout)


class MainWindow(QMainWindow):
    """番茄钟主窗口：倒计时、开始/暂停、今日报告、退出。"""

    # 用户点击退出按钮时发出，由 main.py 负责真正的收尾
    quit_requested = pyqtSignal()

    def __init__(self, db, parent=None):
        # 输入：数据库实例 db、可选父窗口 parent
        # 输出：无
        super().__init__(parent)
        self.db = db
        self.allow_close = False
        # 持有报告窗口引用，避免被垃圾回收
        self.report_window = None

        self.setWindowTitle(config.WINDOW_TITLE)
        self.resize(320, 220)

        self.time_label = QLabel(f"{config.POMODORO_FOCUS_MINUTES:02d}:00")
        font = self.time_label.font()
        font.setPointSize(36)
        self.time_label.setFont(font)
        self.time_label.setAlignment(Qt.AlignCenter)

        self.start_button = QPushButton("开始专注")
        self.report_button = QPushButton("今日报告")
        self.quit_button = QPushButton("退出")

        button_row = QHBoxLayout()
        button_row.addWidget(self.start_button)
        button_row.addWidget(self.report_button)

        layout = QVBoxLayout()
        layout.addWidget(self.time_label)
        layout.addLayout(button_row)
        layout.addWidget(self.quit_button)

        container = QWidget()
        container.setLayout(layout)
        self.setCentralWidget(container)

        self.report_button.clicked.connect(self.show_report)
        self.quit_button.clicked.connect(lambda: self.quit_requested.emit())

    def update_time(self, seconds):
        # 输入：剩余秒数 seconds
        # 输出：无，倒计时 Label 显示 mm:ss
        self.time_label.setText(f"{seconds // 60:02d}:{seconds % 60:02d}")

    def handle_state_change(self, state):
        # 输入：番茄钟状态 state（IDLE / FOCUSING / BREAKING）
        # 输出：无，更新按钮文案与可用状态
        if state == "FOCUSING":
            self.start_button.setText("暂停")
            self.start_button.setEnabled(True)
        elif state == "BREAKING":
            self.start_button.setText("休息中")
            self.start_button.setEnabled(False)
        else:
            self.start_button.setText("开始专注")
            self.start_button.setEnabled(True)

    def set_start_text(self, text):
        # 输入：按钮文案 text（如“继续”）
        # 输出：无；用于暂停/恢复时同步按钮显示
        self.start_button.setText(text)

    def show_report(self):
        # 输入：无
        # 输出：无，打开按小时统计的坐姿健康报告图表窗口
        hourly_counts = self.db.get_hourly_posture_stats()
        if self.report_window is not None:
            self.report_window.close()
        self.report_window = ReportWindow(hourly_counts, self)
        self.report_window.show()

    def closeEvent(self, event):
        # 输入：关闭事件 event
        # 输出：无；默认只隐藏窗口，真正退出时先置 allow_close
        if self.allow_close:
            event.accept()
        else:
            event.ignore()
            self.hide()
