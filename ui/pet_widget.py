import logging
import random
from pathlib import Path

from PyQt5.QtCore import QPoint, QSize, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QMovie
from PyQt5.QtWidgets import (
    QApplication,
    QGraphicsDropShadowEffect,
    QLabel,
    QLayout,
    QVBoxLayout,
    QWidget,
)

from ui.font_setup import current_font_family

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assests" / "gifs"

# 气泡 / 情绪等高频调试信息走 logging，避免控制台 I/O 拖慢动画
logger = logging.getLogger(__name__)

# 状态到 GIF 的映射（项目素材目录实际名为 assests）
# 警告 / 过近配置两组素材，每次触发随机挑选一组
GIF_PATHS = {
    "NORMAL": ASSETS_DIR / "idle-1.GIF",
    "WARNING": (ASSETS_DIR / "warning-1.GIF", ASSETS_DIR / "warning-2.GIF"),
    "TOO_CLOSE": (ASSETS_DIR / "too_close-1.GIF", ASSETS_DIR / "too_close-2.GIF"),
    "TIRED": ASSETS_DIR / "tired.GIF",
    "ANXIOUS": ASSETS_DIR / "anxious.GIF",
    "TASK_DONE_1": ASSETS_DIR / "Task_Completed1.GIF",
    "TASK_DONE_2": ASSETS_DIR / "Task_Completed2.GIF",
    "EARLIER": ASSETS_DIR / "earlier.GIF",
    "START": ASSETS_DIR / "start.GIF",
}

# 只完整播放一遍、播完自动回到常态的动效状态
SINGLE_PLAY_STATES = {"START"}

# 待机 idle 动效序列：未计时时点击桌宠按此顺序循环切换
IDLE_GIFS = (
    ASSETS_DIR / "idle-1.GIF",
    ASSETS_DIR / "idle-2.GIF",
    ASSETS_DIR / "idle-3.GIF",
    ASSETS_DIR / "idle-4.GIF",
)

# 提前完成时展示 earlier.gif 的时长（毫秒）
EARLIER_DISPLAY_MS = 5000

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
# 倒计时剩余时间气泡的字号（悬停/点击时展示），其余气泡沿用 BUBBLE_FONT_PX
BUBBLE_TIME_FONT_PX = 50

# 单击延迟窗口在系统双击间隔基础上的额外缓冲（毫秒）：
# 单击需等到双击判定窗口结束后才执行，既避免与双击抢跑，也兼容不同系统的双击间隔差异
SINGLE_CLICK_EXTRA_MS = 60

# 拖拽桌宠时至少保留在屏幕内的可见像素，避免完全拖出后无法找回
PET_VISIBLE_MARGIN = 40

# 鼠标离开桌宠时随机展示的励志语（不连续重复）
MOTIVATIONAL_QUOTES = [
    "加油，胜利近在眼前",
    "路虽远，行则将至；事虽难，做则必成",
    "循此苦旅，以达繁星",
    "专注当下，未来可期",
    "每一次坚持，都在雕刻更好的自己",
    "慢慢来，比较快",
    "今日之我，已胜昨日之我",
    "乾坤未定，你我皆是黑马",
]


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
        # 姿态状态、情绪状态与临时覆盖状态（任务完成/提前完成）
        # 初始置 None，确保构造末尾 set_state("NORMAL") 真正触发 idle 加载
        self._posture_state = None
        self._emotion_state = "NORMAL"
        self._override_state = None
        # 因坐姿达到阈值而暂停时锁定 WARNING，直到用户手动恢复计时
        self._posture_pause_active = False
        # 警告/过近状态随机选中的 GIF 及其归属状态
        self._posture_gif = None
        self._posture_gif_state = None
        self._current_gif_path = None
        # 预热动效缓存（按 GIF 路径索引），复用已解码实例消除首次/切换播放延迟
        self._movie_cache = {}
        self._start_prev_frame = -1
        # 计时进行中标志：True 时点击桌宠不触发 idle 切换
        self._timing_active = False
        # 当前待机 idle 序号（对应 IDLE_GIFS 下标），点击时循环递增
        self._idle_index = 0
        # 鼠标按下位置与是否已拖动：用于区分“点击”与“拖拽”
        self._press_pos = None
        self._drag_moved = False
        # 倒计时剩余秒数（由番茄钟 tick 同步），悬停时实时展示
        self._remaining_seconds = 0
        # 鼠标是否悬停在桌宠上
        self._hovered = False
        # 上一条展示的励志语，避免连续重复
        self._last_quote = None
        self.drag_offset = None
        # 桌宠缩放百分比与 GIF 原始尺寸，用于按比例 resize
        self.scale_percent = 100
        self._base_size = QSize(0, 0)
        # 当前气泡的基准字号，缩放时据此等比例换算，避免累积取整误差
        self._bubble_base_font_px = BUBBLE_FONT_PX

        # 提前完成动图的自动收起计时器
        self._earlier_timer = QTimer(self)
        self._earlier_timer.setSingleShot(True)
        self._earlier_timer.timeout.connect(self.clear_override)

        # 单击延迟计时器：左键单击后先等待系统双击判定窗口（双击间隔 + 缓冲），
        # 若期间没有双击才调出主界面，从而彻底区分单击与双击、避免重复触发
        self._single_click_timer = QTimer(self)
        self._single_click_timer.setSingleShot(True)
        self._single_click_timer.setInterval(
            QApplication.doubleClickInterval() + SINGLE_CLICK_EXTRA_MS
        )
        self._single_click_timer.timeout.connect(self._on_pet_single_click)

        # 预热 start 与全部 idle 动效：解码全部帧并缓存，避免首次/切换时加载延迟
        self._preload_movies()
        # 默认立即进入 idle 并展示初始帧（_posture_state 初始为 None，确保本次加载生效）
        self.set_state("NORMAL")

    def show_bubble(self, text, font_px=BUBBLE_FONT_PX):
        # 输入：气泡文本 text、字号 font_px（默认与警告气泡一致）
        # 输出：无；在桌宠上方显示气泡，超时后自动隐藏
        self._apply_bubble_font(font_px)
        self._layout_bubble(text)
        self._move_bubble()
        self.bubble.show()
        self.bubble.raise_()
        # 再次触发时重置计时器，保证从最新一次开始重新计时
        self.bubble_timer.start(BUBBLE_DURATION_MS)
        logger.debug(
            "气泡显示：%s 位置=(%s, %s) 尺寸=%sx%s 文字区=%sx%s 桌宠宽度=%s",
            text,
            self.bubble.x(),
            self.bubble.y(),
            self.bubble.width(),
            self.bubble.height(),
            self.bubble_label.width(),
            self.bubble_label.height(),
            self.width(),
        )
    def _apply_bubble_font(self, font_px):
        # 输入：缩放比例为 100% 时的基准字号 font_px
        # 输出：无；按桌宠当前缩放比例等比例设置字号，100% 时保持基准值
        self._bubble_base_font_px = font_px
        scaled_font_px = max(1, int(font_px * self.scale_percent / 100 + 0.5))
        font = QFont(current_font_family())
        font.setPixelSize(scaled_font_px)
        self.bubble_label.setFont(font)

    def _move_bubble(self):
        # 输入：无
        # 输出：无；气泡悬浮在桌宠正上方，并约束在当前屏幕可用区域内
        top_center = self.mapToGlobal(QPoint(self.width() // 2, 0))
        # 容器上下各含投影边距，视觉上的气泡底部仍停在桌宠上方 BUBBLE_GAP 处
        x = top_center.x() - self.bubble.width() // 2
        y = top_center.y() - self.bubble.height() - BUBBLE_GAP + BUBBLE_SHADOW_MARGIN

        # 以桌宠中心所在屏幕为基准（多显示器 / 不同 DPI），取可用区域做边界约束
        screen = None
        if hasattr(QApplication, "screenAt"):
            screen = QApplication.screenAt(self.frameGeometry().center())
        if screen is None:
            screen = QApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            # 上方空间不足时翻转到桌宠下方，避免气泡被屏幕顶部裁掉
            if y < area.top():
                bottom = self.mapToGlobal(QPoint(0, self.height())).y()
                y = bottom + BUBBLE_GAP - BUBBLE_SHADOW_MARGIN
            # 左右 / 底部兜底，保证整块气泡落在可用区域内
            x = max(area.left(), min(x, area.right() - self.bubble.width() + 1))
            y = max(area.top(), min(y, area.bottom() - self.bubble.height() + 1))
        self.bubble.move(x, y)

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
        # 输出：无；按 QLabel 的真实排版结果设置尺寸，确保所有文字完整可见
        # 普通多行文本的可视宽度仍不超过桌宠当前宽度；过小时保底最小可读宽度
        max_width = max(self.width(), BUBBLE_MIN_WIDTH)
        label = self.bubble_label
        # 连续缩放时文本内容不变，clear 可强制 QLabel 丢弃上一次的排版缓存
        label.clear()
        label.setText(text)

        # QFontMetrics 与 QLabel 对中文、显式换行和数字的换行结果并不完全一致。
        # 使用同字体、同样式的独立控件测量，避免上一条气泡的固定尺寸缓存影响本次结果。
        single_line_probe = QLabel()
        single_line_probe.setFont(label.font())
        single_line_probe.setStyleSheet(label.styleSheet())
        single_line_probe.setWordWrap(False)
        single_line_probe.setText(text)
        natural_size = single_line_probe.sizeHint()
        label_width = min(natural_size.width() + BUBBLE_LINE_SLACK, max_width)

        wrapped_probe = QLabel()
        wrapped_probe.setFont(label.font())
        wrapped_probe.setStyleSheet(label.styleSheet())
        wrapped_probe.setWordWrap(True)
        wrapped_probe.setText(text)
        wrapped_probe.setFixedWidth(label_width)
        # Qt 在部分字号与宽度组合下，两种原生排版接口会相差一行，取较大值兜底
        label_height = max(
            wrapped_probe.heightForWidth(label_width),
            wrapped_probe.sizeHint().height(),
        )

        if label_height <= natural_size.height() and natural_size.width() > label_width:
            # 时间数字等不可断行内容无法靠增加高度解决，需放宽到实际单行宽度，
            # 否则 120:00 / 180:00 等完整时间会在小缩放档位下被裁掉首尾数字。
            label_width = natural_size.width() + BUBBLE_LINE_SLACK
            wrapped_probe.setFixedWidth(label_width)
            label_height = max(
                wrapped_probe.heightForWidth(label_width),
                wrapped_probe.sizeHint().height(),
            )

        label.setFixedSize(label_width, label_height)
        self.bubble.adjustSize()

    def handle_emotion_care(self, state):
        # 输入：情绪状态 state（NORMAL / TIRED / ANXIOUS）
        # 输出：True 表示气泡已弹出，False 表示忽略或静默
        if state not in EMOTION_BUBBLES:
            # 恢复 NORMAL：若当前没有姿态警告/庆祝，回到对应动图
            if state != self._emotion_state:
                self._emotion_state = state
                self._refresh_display()
            return False

        self._emotion_state = state
        # 情绪关怀优先级低于姿态警告与坐姿暂停锁定；任务庆祝期间也不打断
        if (
            self._posture_pause_active
            or self._posture_state in ("WARNING", "TOO_CLOSE")
            or self._override_state is not None
        ):
            logger.debug("情绪关怀 %s 被姿态状态 %s 静默", state, self._posture_state)
            return False
        self._refresh_display()
        self.show_bubble(EMOTION_BUBBLES[state])
        return True

    def reset_emotion(self):
        # 输入：无
        # 输出：无；关闭坐姿识别时清空情绪动图，避免停留在关怀画面
        self._emotion_state = "NORMAL"
        self._refresh_display()

    def set_state(self, state):
        # 输入：姿态/距离状态 state（"NORMAL" / "WARNING" / "TOO_CLOSE"）
        # 输出：无；状态未变化时直接返回，避免重复随机与重载 GIF
        if state == self._posture_state:
            return
        self._posture_state = state
        self._refresh_display()

    def set_posture_pause_active(self, active):
        # 输入：是否因坐姿警告达到阈值而暂停 active
        # 输出：无；锁定期内忽略后续 NORMAL，手动恢复后按最新真实状态显示
        active = bool(active)
        if active == self._posture_pause_active:
            return
        self._posture_pause_active = active
        self._refresh_display()

    def set_timing_active(self, active):
        # 输入：是否处于计时中 active
        # 输出：无；计时中点击桌宠不触发 idle 切换，保持当前动画不变
        self._timing_active = bool(active)

    def set_remaining_time(self, seconds):
        # 输入：番茄钟剩余秒数 seconds
        # 输出：无；同步剩余时间，悬停中时实时刷新时间气泡
        self._remaining_seconds = int(seconds)
        # 鼠标悬停且计时激活时，每秒刷新气泡内的剩余时间，保证显示为“当前”值
        if self._hovered and self._timing_active:
            self._show_time_bubble()

    def _format_remaining(self):
        # 输入：无
        # 输出：剩余时间的 MM:SS 文本
        total = max(self._remaining_seconds, 0)
        return f"{total // 60:02d}:{total % 60:02d}"

    def _show_time_bubble(self):
        # 输入：无
        # 输出：无；计时中在桌宠上方弹出剩余时间气泡（50px）
        if not self._timing_active:
            return
        self.show_bubble(self._format_remaining(), font_px=BUBBLE_TIME_FONT_PX)

    def _show_quote_bubble(self):
        # 输入：无
        # 输出：无；计时中鼠标离开时随机弹出励志语气泡（字号与警告气泡一致）
        if not self._timing_active:
            return
        self.show_bubble(self._pick_quote(), font_px=BUBBLE_FONT_PX)

    def _pick_quote(self):
        # 输入：无
        # 输出：一条励志语，保证不与上一条连续重复
        if len(MOTIVATIONAL_QUOTES) <= 1:
            return MOTIVATIONAL_QUOTES[0]
        candidates = [q for q in MOTIVATIONAL_QUOTES if q != self._last_quote]
        quote = random.choice(candidates)
        self._last_quote = quote
        return quote

    def show_start(self):
        # 输入：无
        # 输出：无；计时启动时完整播放一遍 start.GIF，播完自动回到常态
        self._earlier_timer.stop()
        self._override_state = "START"
        self._start_prev_frame = -1
        self._refresh_display()
        # 资源加载失败时不卡在 START 状态，直接恢复常态
        if self.current_state != "START":
            self._override_state = None
            self._refresh_display()

    def start_task_completed(self):
        # 输入：无
        # 输出：无；正常完成任务时先展示第一段动图
        self._earlier_timer.stop()
        self._override_state = "TASK_DONE_1"
        self._refresh_display()

    def show_completion_second_half(self):
        # 输入：无
        # 输出：无；视频播放到一半时切换为第二段完成动图
        if self._override_state == "TASK_DONE_1":
            self._override_state = "TASK_DONE_2"
            self._refresh_display()

    def show_earlier(self):
        # 输入：无
        # 输出：无；提前完成任务仅展示 earlier.gif，不播放音效
        self._earlier_timer.stop()
        self._override_state = "EARLIER"
        self._refresh_display()
        self._earlier_timer.start(EARLIER_DISPLAY_MS)

    def clear_override(self):
        # 输入：无
        # 输出：无；庆祝/提前完成结束后恢复到姿态或情绪动图
        if self._override_state is None:
            return
        self._override_state = None
        self._refresh_display()

    def _pick_gif(self, state):
        # 输入：状态 state
        # 输出：该状态对应的 GIF 路径；两组素材时等概率随机选择
        path = GIF_PATHS.get(state)
        if isinstance(path, (tuple, list)):
            return random.choice(path)
        return path

    def _preload_movies(self):
        # 输入：无
        # 输出：无；预热单次播放动效（start）与全部 idle 动效，解码全部帧后缓存复用
        self._preload_one("START", GIF_PATHS.get("START"), single_play=True)
        for idx, path in enumerate(IDLE_GIFS):
            self._preload_one(f"IDLE_{idx + 1}", path, single_play=False)

    def _preload_one(self, key, path, single_play):
        # 输入：缓存标识 key、动效路径 path、是否单次播放 single_play
        # 输出：无；解码全部帧并按路径缓存，失败不影响运行时按需加载
        if path is None or not Path(path).exists():
            print(f"[预加载] 动效不存在：{path}")
            return
        try:
            movie = QMovie(str(path))
            movie.setCacheMode(QMovie.CacheAll)
            movie.jumpToFrame(0)
            count = movie.frameCount()
            for _ in range(max(count - 1, 0)):
                movie.jumpToNextFrame()
            movie.stop()
            movie.jumpToFrame(0)
            if single_play:
                # start.GIF 自带无限循环（loopCount=-1）：靠帧回绕判定播完；
                # 若素材本身只播放一次，则靠 finished 信号兜底
                movie.frameChanged.connect(self._on_start_frame)
                movie.finished.connect(self._on_start_finished)
            else:
                # 待机动效循环播放
                movie.finished.connect(movie.start, Qt.QueuedConnection)
            self._movie_cache[str(path)] = movie
        except Exception as exc:
            print(f"[预加载] {key} 动效预热失败：{exc}")

    def _on_start_frame(self, frame_no):
        # 输入：当前帧号 frame_no
        # 输出：无；检测到帧回绕即表示 start 动效完整播放了一遍
        if self._override_state != "START":
            return
        if self._start_prev_frame >= 0 and frame_no <= self._start_prev_frame:
            self._start_prev_frame = frame_no
            self.clear_override()
            return
        self._start_prev_frame = frame_no

    def _on_start_finished(self):
        # 输入：无
        # 输出：无；素材本身只播放一次（loopCount>=0）时的兜底收尾
        if self._override_state == "START":
            self.clear_override()

    def _refresh_display(self):
        # 输入：无
        # 输出：无；坐姿暂停锁定优先，其余按“庆祝 > 姿态 > 情绪 > 正常”选择 GIF
        display_posture_state = (
            "WARNING" if self._posture_pause_active else self._posture_state
        )
        if display_posture_state not in ("WARNING", "TOO_CLOSE"):
            self._posture_gif = None
            self._posture_gif_state = None

        if self._posture_pause_active:
            # 暂停期间即使检测状态回到 NORMAL，也持续显示并播放 WARNING
            state = "WARNING"
            if self._posture_gif_state != state:
                self._posture_gif = self._pick_gif(state)
                self._posture_gif_state = state
            gif_path = self._posture_gif
        elif self._override_state is not None:
            state = self._override_state
            gif_path = GIF_PATHS[state]
        elif self._posture_state in ("WARNING", "TOO_CLOSE"):
            state = self._posture_state
            if self._posture_gif_state != state:
                # 每次进入警告/过近状态重新随机一次
                self._posture_gif = self._pick_gif(state)
                self._posture_gif_state = state
            gif_path = self._posture_gif
        elif self._emotion_state in ("TIRED", "ANXIOUS"):
            state = self._emotion_state
            gif_path = GIF_PATHS[state]
        else:
            state = "NORMAL"
            gif_path = IDLE_GIFS[self._idle_index]

        self._load_gif(state, gif_path)

    def _load_gif(self, state, gif_path):
        # 输入：状态 state、GIF 路径 gif_path
        # 输出：无；加载并循环播放 GIF，更新窗口尺寸
        if gif_path is None:
            print(f"未知状态：{state}")
            return
        gif_path = Path(gif_path)
        if not gif_path.exists():
            if state in ("WARNING", "TOO_CLOSE"):
                gif_path = GIF_PATHS["WARNING"][0]
            else:
                print(f"GIF 文件不存在：{gif_path}")
                return

        # 复用预热好的 QMovie（start / idle），避免首次/切换播放的解码延迟
        cached = self._movie_cache.get(str(gif_path))
        if cached is not None:
            if self.movie is not None and self.movie is not cached:
                self.movie.stop()
            cached.stop()
            cached.jumpToFrame(0)
            if self.movie is not cached:
                frame_size = cached.currentPixmap().size()
                if not frame_size.isEmpty():
                    self._base_size = frame_size
                    self._apply_scale()
                self.label.setMovie(cached)
            self.movie = cached
            self.movie.start()
            self._current_gif_path = gif_path
            self.current_state = state
            return

        # 同一张图无需重复加载，避免动图从头播放造成闪烁
        if self._current_gif_path == gif_path and self.movie is not None:
            self.current_state = state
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
        if state in SINGLE_PLAY_STATES:
            # 单次播放：无限循环素材靠帧回绕判定，有限循环素材靠 finished 兜底
            self.movie.frameChanged.connect(self._on_start_frame)
            self.movie.finished.connect(self._on_start_finished)
        else:
            # 播完自动重播，实现无限循环
            self.movie.finished.connect(self.movie.start)
        self.movie.start()
        self._current_gif_path = gif_path
        self.current_state = state

    def set_scale_percent(self, percent):
        # 输入：缩放百分比 percent（50-150）
        # 输出：无，按比例缩放桌宠窗口及可见气泡字号
        self.scale_percent = max(int(percent), 10)
        self._apply_scale()
        if self.bubble.isVisible():
            # 即使窗口尺寸因取整未变化，也要更新字号并按新字体重新排版
            self._apply_bubble_font(self._bubble_base_font_px)
            self._layout_bubble(self.bubble_label.text())
            self._move_bubble()

    def _apply_scale(self):
        # 输入：无
        # 输出：无，依据原始 GIF 尺寸与当前百分比等比例 resize
        if self._base_size.isEmpty():
            return
        scale = self.scale_percent / 100.0
        # GIF 尺寸是物理像素，而 High-DPI 下 QWidget.resize 接收逻辑像素；
        # 先按当前 DPR 换算，避免系统缩放把桌宠再次放大
        dpr = self.devicePixelRatioF()
        width = max(int(self._base_size.width() * scale / dpr), 1)
        height = max(int(self._base_size.height() * scale / dpr), 1)
        # 先解除最小尺寸限制，否则缩小会被窗口最小值钳制，只能单向放大
        self.setMinimumSize(1, 1)
        self.resize(width, height)

    def mousePressEvent(self, event):
        # 输入：鼠标按下事件 event
        # 输出：无；右键请求打开主窗口，左键记录拖拽偏移与按下位置
        if event.button() == Qt.RightButton:
            self.open_main_window.emit()
            event.accept()
            return
        if event.button() == Qt.LeftButton:
            self.drag_offset = event.globalPos() - self.frameGeometry().topLeft()
            self._press_pos = event.globalPos()
            self._drag_moved = False
            event.accept()

    def mouseMoveEvent(self, event):
        # 输入：鼠标移动事件 event
        # 输出：无；按住左键时跟随鼠标移动窗口，移动超过阈值则标记为拖拽
        if self.drag_offset is not None and event.buttons() & Qt.LeftButton:
            if self._press_pos is not None and not self._drag_moved:
                moved = event.globalPos() - self._press_pos
                if moved.manhattanLength() > QApplication.startDragDistance():
                    self._drag_moved = True
            target = event.globalPos() - self.drag_offset
            self.move(self._clamp_to_screen(target, event.globalPos()))
            event.accept()

    def _clamp_to_screen(self, target, cursor_pos):
        # 输入：目标位置 target、鼠标全局位置 cursor_pos
        # 输出：限制后的位置；在鼠标所在屏幕内至少保留 PET_VISIBLE_MARGIN 像素可见
        screen = None
        if hasattr(QApplication, "screenAt"):
            screen = QApplication.screenAt(cursor_pos)
        if screen is None:
            screen = self.screen() or QApplication.primaryScreen()
        if screen is None:
            return target
        area = screen.availableGeometry()
        min_x = area.left() - self.width() + PET_VISIBLE_MARGIN
        max_x = area.right() - PET_VISIBLE_MARGIN
        min_y = area.top() - self.height() + PET_VISIBLE_MARGIN
        max_y = area.bottom() - PET_VISIBLE_MARGIN
        return QPoint(
            max(min_x, min(target.x(), max_x)),
            max(min_y, min(target.y(), max_y)),
        )

    def mouseReleaseEvent(self, event):
        # 输入：鼠标释放事件 event
        # 输出：无；左键未拖动则挂起一次单击，等双击判定窗口结束后再调出主界面
        if event.button() == Qt.LeftButton:
            if (not self._drag_moved and self._press_pos is not None
                    and (event.globalPos() - self._press_pos).manhattanLength()
                    <= QApplication.startDragDistance()):
                # 不立即执行：若随后发生双击，会取消该计时器，避免单击/双击互相干扰
                self._single_click_timer.start()
            self.drag_offset = None
            self._press_pos = None
            self._drag_moved = False
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        # 输入：鼠标双击事件 event
        # 输出：无；左键双击切换皮肤（沿用原单击的完整判定逻辑），并取消待执行的单击
        if event.button() != Qt.LeftButton:
            super().mouseDoubleClickEvent(event)
            return
        self._single_click_timer.stop()
        self._on_pet_clicked()
        # 双击后紧接的释放事件不再视为单击，清空按下状态
        self.drag_offset = None
        self._press_pos = None
        self._drag_moved = False
        event.accept()

    def enterEvent(self, event):
        # 输入：鼠标进入事件 event
        # 输出：无；计时中悬停到桌宠上，立即弹出剩余时间气泡
        super().enterEvent(event)
        self._hovered = True
        if self._timing_active:
            self._show_time_bubble()

    def leaveEvent(self, event):
        # 输入：鼠标离开事件 event
        # 输出：无；仅计时激活时，鼠标离开后随机弹出励志语气泡
        super().leaveEvent(event)
        self._hovered = False
        if self._timing_active:
            self._show_quote_bubble()

    def _on_pet_clicked(self):
        # 输入：无
        # 输出：无；左键双击：计时中弹出剩余时间气泡；未计时且常态 idle 时循环切换皮肤
        # 姿态警告/情绪关怀/庆祝覆盖期间也不打断，避免状态错乱
        if self._timing_active:
            self._show_time_bubble()
            return
        if self._override_state is not None:
            return
        if self._posture_state != "NORMAL" or self._emotion_state != "NORMAL":
            return
        self._idle_index = (self._idle_index + 1) % len(IDLE_GIFS)
        self._refresh_display()

    def _on_pet_single_click(self):
        # 输入：无
        # 输出：无；左键单击（双击判定窗口结束后）调出主界面
        self.open_main_window.emit()
