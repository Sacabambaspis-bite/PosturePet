from pathlib import Path

from PyQt5.QtCore import QPoint, QSize, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QMovie
from PyQt5.QtWidgets import QLabel, QLayout, QVBoxLayout, QWidget

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assests" / "gifs"

# 状态到 GIF 的映射（项目素材目录实际名为 assests）
GIF_PATHS = {
    "NORMAL": ASSETS_DIR / "idle-1.GIF",
    "WARNING": ASSETS_DIR / "warning.GIF",
    "TOO_CLOSE": ASSETS_DIR / "too_close.gif",
}

# 气泡显示时长（毫秒）
BUBBLE_DURATION_MS = 2500


class PetWidget(QWidget):
    """桌宠窗口：无边框、始终置顶、透明背景，可按住鼠标拖动。"""

    # 右键点击桌宠时请求打开主窗口
    open_main_window = pyqtSignal()

    def __init__(self, parent=None):
        # 输入：可选父窗口 parent
        # 输出：无，默认加载 NORMAL 状态
        super().__init__(parent)
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground)

        self.label = QLabel(self)
        # 让鼠标事件穿透到窗口本身，保证任意位置都能拖动
        self.label.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.label.setScaledContents(True)
        # 允许缩小到任意尺寸，否则 QLabel 的图片固有尺寸会成为窗口最小尺寸
        self.label.setMinimumSize(0, 0)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        # 不让布局反推窗口最小尺寸，保证 resize 可以双向缩放
        layout.setSizeConstraint(QLayout.SetNoConstraint)
        layout.addWidget(self.label)

        # 提示气泡：独立的置顶小窗口，显示在桌宠上方
        self.bubble = QLabel(
            None,
            Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
            | Qt.WindowDoesNotAcceptFocus,
        )
        self.bubble.setAttribute(Qt.WA_TranslucentBackground)
        self.bubble.setAttribute(Qt.WA_ShowWithoutActivating)
        self.bubble.setStyleSheet(
            "background-color: rgba(255, 255, 255, 235);"
            "border-radius: 10px;"
            "padding: 8px 12px;"
            "color: #333333;"
            "font-size: 14px;"
        )
        self.bubble.hide()

        self.bubble_timer = QTimer(self)
        self.bubble_timer.setSingleShot(True)
        self.bubble_timer.timeout.connect(self.bubble.hide)

        self.movie = None
        self.current_state = None
        self.drag_offset = None
        # 桌宠缩放百分比与 GIF 原始尺寸，用于按比例 resize
        self.scale_percent = 100
        self._base_size = QSize(0, 0)

        self.set_state("NORMAL")

    def show_bubble(self, text):
        # 输入：气泡文本 text
        # 输出：无；在桌宠上方显示气泡，超时后自动隐藏
        self.bubble.setText(text)
        self.bubble.adjustSize()

        top_center = self.mapToGlobal(QPoint(self.width() // 2, 0))
        self.bubble.move(
            top_center.x() - self.bubble.width() // 2,
            top_center.y() - self.bubble.height() - 8,
        )
        self.bubble.show()
        self.bubble.raise_()
        self.bubble_timer.start(BUBBLE_DURATION_MS)

    def set_state(self, state):
        # 输入：状态名 state（"NORMAL" / "WARNING" / "TOO_CLOSE"）
        # 输出：无；状态未变化时直接返回，不重新加载 GIF
        if state == self.current_state:
            return

        gif_path = GIF_PATHS.get(state)
        if gif_path is None:
            print(f"未知状态：{state}")
            return
        if not gif_path.exists():
            if state == "TOO_CLOSE":
                # 独立素材缺失时复用警告图
                gif_path = GIF_PATHS["WARNING"]
            else:
                print(f"GIF 文件不存在：{gif_path}")
                return

        if self.movie is not None:
            self.movie.stop()

        self.movie = QMovie(str(gif_path))
        self.movie.setCacheMode(QMovie.CacheAll)
        self.movie.jumpToFrame(0)

        # 按 GIF 首帧尺寸调整窗口，避免透明区域过大
        frame_size = self.movie.currentPixmap().size()
        if not frame_size.isEmpty():
            self._base_size = frame_size
            self._apply_scale()

        self.label.setMovie(self.movie)
        # 播完自动重播，实现无限循环
        self.movie.finished.connect(self.movie.start)
        self.movie.start()
        self.current_state = state

        if state == "TOO_CLOSE":
            self.show_bubble("离屏幕太近啦，退后一点！")

    def set_scale_percent(self, percent):
        # 输入：缩放百分比 percent（50-150）
        # 输出：无，按比例缩放桌宠窗口
        self.scale_percent = max(int(percent), 10)
        self._apply_scale()

    def _apply_scale(self):
        # 输入：无
        # 输出：无，依据原始 GIF 尺寸与当前百分比等比例 resize
        if self._base_size.isEmpty():
            return
        scale = self.scale_percent / 100.0
        width = max(int(self._base_size.width() * scale), 1)
        height = max(int(self._base_size.height() * scale), 1)
        # 先解除最小尺寸限制，否则缩小会被窗口最小值钳制，只能单向放大
        self.setMinimumSize(1, 1)
        self.resize(width, height)

    def mousePressEvent(self, event):
        # 输入：鼠标按下事件 event
        # 输出：无；右键请求打开主窗口，左键记录拖拽偏移
        if event.button() == Qt.RightButton:
            self.open_main_window.emit()
            event.accept()
            return
        if event.button() == Qt.LeftButton:
            self.drag_offset = event.globalPos() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        # 输入：鼠标移动事件 event
        # 输出：无；按住左键时跟随鼠标移动窗口
        if self.drag_offset is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPos() - self.drag_offset)
            event.accept()
