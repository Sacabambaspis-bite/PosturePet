from pathlib import Path

from PyQt5.QtCore import QPoint, QRect, QSize, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QFontMetrics, QMovie
from PyQt5.QtWidgets import (
    QGraphicsDropShadowEffect,
    QLabel,
    QLayout,
    QVBoxLayout,
    QWidget,
)

from ui.font_setup import current_font_family

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assests" / "gifs"

# 状态到 GIF 的映射（项目素材目录实际名为 assests）
GIF_PATHS = {
    "NORMAL": ASSETS_DIR / "idle-1.GIF",
    "WARNING": ASSETS_DIR / "warning.GIF",
    "TOO_CLOSE": ASSETS_DIR / "too_close.gif",
}

# 情绪状态对应的关怀文案
EMOTION_BUBBLES = {
    "TIRED": "眼睛累了吧？看看远方休息一下哦~",
    "ANXIOUS": "遇到难题了吗？深呼吸，慢慢来~",
}

# 气泡显示时长（毫秒），由 2500 延长至原来的两倍
BUBBLE_DURATION_MS = 5000
# 气泡与桌宠之间的垂直间距（像素）
BUBBLE_GAP = 10
# 气泡容器为投影预留的边距（像素）
BUBBLE_SHADOW_MARGIN = 18
# 气泡字体大小（像素）与文字内边距（需与 QSS 保持一致）
BUBBLE_FONT_PX = 30
BUBBLE_PADDING_X = 18
BUBBLE_PADDING_Y = 12
# 桌宠被缩得很小时，保证气泡仍有可读的最小宽度
BUBBLE_MIN_WIDTH = 160
# 单行排版的额外余量（像素），避免字体度量取整导致标点被挤到下一行
BUBBLE_LINE_SLACK = 6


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
        # 注意：不能把 QGraphicsDropShadowEffect 直接加在顶层透明窗口上，
        # 否则投影会撑大绘制区域（脏矩形超出窗口尺寸），Windows 的
        # UpdateLayeredWindowIndirect 会报“参数错误”，气泡因此完全不显示。
        # 这里改为“透明容器窗口 + 内部文字 QLabel”，容器四周预留投影边距。
        self.bubble = QWidget(
            None,
            Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
            | Qt.WindowDoesNotAcceptFocus,
        )
        self.bubble.setAttribute(Qt.WA_TranslucentBackground)
        self.bubble.setAttribute(Qt.WA_ShowWithoutActivating)
        self.bubble.setAttribute(Qt.WA_TransparentForMouseEvents)

        self.bubble_label = QLabel(self.bubble)
        # 字体使用全局已配置好的荆南麦圆体（回退时为系统字体），25px
        bubble_font = QFont(current_font_family())
        bubble_font.setPixelSize(BUBBLE_FONT_PX)
        self.bubble_label.setFont(bubble_font)
        # 宽度受桌宠宽度限制，超长文案自动换行，避免水平溢出
        self.bubble_label.setWordWrap(True)
        self.bubble_label.setStyleSheet(
            "background-color: rgba(255, 255, 255, 235);"
            "border-radius: 10px;"
            f"padding: {BUBBLE_PADDING_Y}px {BUBBLE_PADDING_X}px;"
            "color: #333333;"
        )
        # 轻微投影，让白色气泡更有立体感（画在容器预留的边距内）
        shadow = QGraphicsDropShadowEffect(self.bubble_label)
        shadow.setBlurRadius(18)
        shadow.setOffset(0, 4)
        shadow.setColor(QColor(0, 0, 0, 90))
        self.bubble_label.setGraphicsEffect(shadow)

        bubble_layout = QVBoxLayout(self.bubble)
        bubble_layout.setContentsMargins(
            BUBBLE_SHADOW_MARGIN,
            BUBBLE_SHADOW_MARGIN,
            BUBBLE_SHADOW_MARGIN,
            BUBBLE_SHADOW_MARGIN,
        )
        bubble_layout.addWidget(self.bubble_label)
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
        self._layout_bubble(text)
        self._move_bubble()
        self.bubble.show()
        self.bubble.raise_()
        # 再次触发时重置计时器，保证从最新一次开始重新计时
        self.bubble_timer.start(BUBBLE_DURATION_MS)
        print(
            f"[气泡] 显示：{text} 位置=({self.bubble.x()}, {self.bubble.y()}) "
            f"尺寸={self.bubble.width()}x{self.bubble.height()} "
            f"文字区={self.bubble_label.width()}x{self.bubble_label.height()} "
            f"桌宠宽度={self.width()}"
        )

    def _move_bubble(self):
        # 输入：无
        # 输出：无；按桌宠当前位置重新计算气泡位置（悬浮在正上方居中）
        top_center = self.mapToGlobal(QPoint(self.width() // 2, 0))
        # 容器上下各含投影边距，视觉上的气泡底部仍停在桌宠上方 BUBBLE_GAP 处
        self.bubble.move(
            top_center.x() - self.bubble.width() // 2,
            top_center.y() - self.bubble.height() - BUBBLE_GAP + BUBBLE_SHADOW_MARGIN,
        )

    def moveEvent(self, event):
        # 输入：窗口移动事件 event
        # 输出：无；桌宠移动时让可见气泡同步跟随
        super().moveEvent(event)
        bubble = getattr(self, "bubble", None)
        if bubble is not None and bubble.isVisible():
            self._move_bubble()

    def resizeEvent(self, event):
        # 输入：窗口尺寸变化事件 event
        # 输出：无；桌宠缩放后按新宽度重排气泡并重新居中
        super().resizeEvent(event)
        bubble = getattr(self, "bubble", None)
        if bubble is not None and bubble.isVisible():
            self._layout_bubble(self.bubble_label.text())
            self._move_bubble()

    def _layout_bubble(self, text):
        # 输入：气泡文本 text
        # 输出：无；按桌宠当前宽度计算换行后的气泡尺寸
        # 气泡可视宽度（白色圆角框）不超过桌宠当前宽度；过小时保底最小可读宽度
        max_width = max(self.width(), BUBBLE_MIN_WIDTH)

        metrics = QFontMetrics(self.bubble_label.font())
        # 用排版步进宽度（而非紧贴字形的包围盒）判断单行是否放得下
        natural_width = metrics.horizontalAdvance(text)
        if natural_width + 2 * BUBBLE_PADDING_X + BUBBLE_LINE_SLACK <= max_width:
            # 单行放得下时贴合文字宽度（含少量余量，避免标点被挤到下一行）
            label_width = natural_width + 2 * BUBBLE_PADDING_X + BUBBLE_LINE_SLACK
        else:
            label_width = max_width

        # 用最终宽度重新计算换行后的高度，保证文字完整可见、不被裁切
        content_width = max(label_width - 2 * BUBBLE_PADDING_X, 40)
        wrapped = metrics.boundingRect(
            QRect(0, 0, content_width, 10000), Qt.TextWordWrap, text
        )
        label_height = wrapped.height() + 2 * BUBBLE_PADDING_Y

        self.bubble_label.setText(text)
        self.bubble_label.setFixedSize(label_width, label_height)
        self.bubble.adjustSize()

    def handle_emotion_care(self, state):
        # 输入：情绪状态 state（NORMAL / TIRED / ANXIOUS）
        # 输出：True 表示气泡已弹出，False 表示忽略或静默
        text = EMOTION_BUBBLES.get(state)
        if text is None:
            return False
        # 情绪关怀优先级低于姿态警告：正在警告或离屏过近时静默
        if self.current_state in ("WARNING", "TOO_CLOSE"):
            print(f"[气泡] 情绪关怀 {state} 被姿态状态 {self.current_state} 静默")
            return False
        self.show_bubble(text)
        return True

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
