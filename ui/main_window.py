import time
from pathlib import Path

from PyQt5.QtCore import QPointF, QSettings, QSize, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPixmap
from PyQt5.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

import utils.config as config
from ui.font_setup import current_font_family

# 背景图（项目素材目录实际名为 assests）
IMAGE_DIR = Path(config.resource_path("assests/images"))
DEFAULT_IMAGE = IMAGE_DIR / "bg_main.png"


def available_themes():
    # 主题名对应原图和按钮主色，沿用默认背景的半透明白色遮罩。
    return {
        "默认": (DEFAULT_IMAGE, "#78ffffff", "#2dd1b3"),
        "蜂蜜松饼": (IMAGE_DIR / "bg1.png", "#78ffffff", "#986421"),
        "可可蕾丝": (IMAGE_DIR / "bg2.png", "#78ffffff", "#94574c"),
        "抹茶拿铁": (IMAGE_DIR / "bg3.png", "#78ffffff", "#637d39"),
        "莓果丝绒": (IMAGE_DIR / "bg4.png", "#78ffffff", "#a44160"),
        "柠檬奶酥": (IMAGE_DIR / "bg5.png", "#78ffffff", "#897122"),
        "蓝莓雪花": (IMAGE_DIR / "bg6.png", "#78ffffff", "#326799"),
    }


# 日志页时间维度：(键, 按钮文案, 统计称谓, 对比称谓)
LOG_PERIOD_OPTIONS = (
    ("day", "当天", "本日", "昨天"),
    ("week", "本周", "本周", "上周"),
    ("month", "本月", "本月", "上个月"),
)

STYLE_SHEET = """
QWidget {
    font-family: "__APP_FONT__", sans-serif;
    font-size: 25px;
    color: #2B3A55;
}
QFrame#card {
    background-color: rgba(255, 255, 255, 100);
    border-radius: 10px;
}
QLabel#timer {
    font-size: 90px;
    font-weight: 600;
    color: #1F2D3D;
}
QLabel#targetLabel {
    font-size: 25px;
    color: #5A6B85;
}
QLabel#sectionTitle {
    font-size: 30px;
    font-weight: 600;
}
QLabel#valueLabel {
    font-size: 25px;
    color: #5A6B85;
}
QPushButton {
    background-color: #2dd1b3;
    color: #FFFFFF;
    /* 预留透明边框，聚焦时只换颜色，避免按钮尺寸跳动 */
    border: 2px solid transparent;
    border-radius: 10px;
    padding: 12px 18px;
    font-size: 25px;
}
QPushButton:hover {
    background-color: #65e1ca;
}
QPushButton:pressed {
    background-color: #229d86;
}
QPushButton:disabled {
    background-color: #C3CEDD;
    color: #F5F8FC;
}
QPushButton#ghostButton {
    background-color: rgba(255, 255, 255, 160);
    color: #2B3A55;
    border: 1px solid #C9D6E8;
}
QPushButton#ghostButton:hover {
    background-color: rgba(240, 246, 255, 220);
}
QPushButton#actionButton {
    padding: 8px 6px;
}
QFrame#todoItem {
    background-color: rgba(255, 255, 255, 130);
    border: 1px solid rgba(201, 214, 232, 160);
    border-radius: 8px;
}
QLabel#todoText {
    font-size: 20px;
}
QLabel#todoDuration {
    font-size: 18px;
    color: #7A8AA0;
}
QPushButton#addTodoButton {
    padding: 4px 12px;
    font-size: 20px;
    border-radius: 8px;
}
QPushButton#todoStart {
    padding: 2px 8px;
    font-size: 18px;
    border-radius: 7px;
}
QPushButton#todoEdit, QPushButton#todoDelete {
    background-color: rgba(255, 255, 255, 170);
    color: #2B3A55;
    border: 1px solid #C9D6E8;
    border-radius: 7px;
    padding: 2px 6px;
    font-size: 16px;
}
QPushButton#todoEdit:hover {
    background-color: rgba(235, 243, 255, 230);
}
QPushButton#todoDelete {
    color: #C0504D;
}
QPushButton#todoDelete:hover {
    background-color: rgba(255, 235, 235, 230);
}
QScrollArea {
    background: transparent;
    border: none;
}
QScrollArea > QWidget > QWidget {
    background: transparent;
}
QSlider::groove:horizontal {
    height: 6px;
    background: rgba(180, 195, 215, 160);
    border-radius: 3px;
}
QSlider::sub-page:horizontal {
    background: #4C9AFF;
    border-radius: 3px;
}
QSlider::handle:horizontal {
    width: 16px;
    margin: -5px 0;
    border-radius: 8px;
    background: #FFFFFF;
    border: 2px solid #4C9AFF;
}
QCheckBox {
    font-size: 25px;
    spacing: 8px;
}
QTextBrowser {
    background-color: rgba(255, 255, 255, 180);
    border: none;
    border-radius: 14px;
    padding: 14px;
    font-size: 25px;
}
QPushButton#periodButton {
    background-color: rgba(255, 255, 255, 80);
    color: #5A6B85;
    border: 1px solid rgba(201, 214, 232, 170);
    border-radius: 9px;
    padding: 6px 20px;
    font-size: 22px;
}
QPushButton#periodButton:hover {
    background-color: rgba(255, 255, 255, 170);
}
QPushButton#periodButton:checked {
    background-color: #2dd1b3;
    color: #FFFFFF;
    border-color: #2dd1b3;
    font-weight: 600;
}
QLabel#logSummary {
    font-size: 27px;
    font-weight: 600;
    color: #1F2D3D;
    background-color: rgba(255, 255, 255, 160);
    border-radius: 12px;
    padding: 14px 18px;
}
QDialog {
    background-color: #FFFFFF;
    font-size: 18px;
}
QDialog QLabel {
    font-size: 18px;
}
QDialog QLineEdit, QDialog QSpinBox {
    font-size: 18px;
    min-height: 32px;
}
QDialog QCheckBox {
    font-size: 18px;
}
QDialogButtonBox QPushButton {
    font-size: 18px;
    min-height: 34px;
    padding: 4px 16px;
}
/* 键盘焦点可视样式：按钮 / 滑块 / 复选框 / 输入框 */
QPushButton:focus {
    border: 2px solid #1F2D3D;
}
QPushButton#ghostButton:focus,
QPushButton#periodButton:focus,
QPushButton#todoEdit:focus,
QPushButton#todoDelete:focus,
QPushButton#todoStart:focus,
QPushButton#addTodoButton:focus {
    border: 2px solid #1F2D3D;
}
QPushButton#todoEdit:pressed {
    background-color: rgba(220, 232, 250, 245);
}
QPushButton#todoDelete:pressed {
    background-color: rgba(255, 220, 220, 245);
}
QSlider:focus::groove:horizontal {
    background: rgba(76, 154, 255, 90);
}
QSlider:focus::handle:horizontal {
    border-color: #1F2D3D;
    background: #F5F8FC;
}
QCheckBox:focus {
    color: #1F2D3D;
    font-weight: 600;
}
QDialog QLineEdit:focus,
QDialog QSpinBox:focus {
    border: 2px solid #2dd1b3;
}
"""


def _style_dialog_button_box(button_box):
    # 输入：QDialogButtonBox 实例
    # 输出：无；取消按钮使用次要样式，避免与确定按钮同为高亮主色
    cancel = button_box.button(QDialogButtonBox.Cancel)
    if cancel is not None:
        cancel.setObjectName("ghostButton")


class BackgroundWidget(QWidget):
    """绘制背景图并覆盖半透明主题遮罩，保证内容清晰。"""

    def __init__(self, image_path, parent=None):
        # 输入：背景图路径 image_path、可选父窗口 parent
        # 输出：无
        super().__init__(parent)
        self._source = QPixmap(image_path)
        self.overlay = QColor(255, 255, 255, 120)
        # 缩放结果缓存：仅尺寸 / DPR 变化时重新生成
        self._scaled = QPixmap()
        # 生成缓存时的目标物理尺寸，用于判断是否需要重建
        self._scaled_target = QSize()

    def set_background(self, path, overlay):
        self._source = QPixmap(str(path))
        self.overlay = QColor(overlay)
        self._scaled_target = QSize()
        self.update()

    def _update_scaled(self):
        # 输入：无
        # 输出：无；按当前尺寸与设备像素比缓存等比铺满后的背景图
        if self._source.isNull() or self.size().isEmpty():
            self._scaled = QPixmap()
            self._scaled_target = QSize()
            return
        ratio = self.devicePixelRatioF()
        target = QSize(
            max(int(self.width() * ratio), 1),
            max(int(self.height() * ratio), 1),
        )
        if self._scaled_target == target and self._scaled.devicePixelRatioF() == ratio:
            return
        # 保持宽高比铺满窗口，超出部分在绘制时居中裁切，避免画面被拉伸
        scaled = self._source.scaled(
            target, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation
        )
        # 高分屏下按物理像素生成并标记 DPR，绘制时按逻辑尺寸显示，避免发虚
        scaled.setDevicePixelRatio(ratio)
        self._scaled = scaled
        self._scaled_target = target

    def resizeEvent(self, event):
        # 输入：尺寸变化事件 event
        # 输出：无，尺寸变化时才重建缩放缓存
        super().resizeEvent(event)
        self._update_scaled()

    def paintEvent(self, event):
        # 输入：绘制事件 event
        # 输出：无，直接绘制缓存图再叠半透明主题遮罩
        # 仅尺寸 / DPR 变化时才会重建缓存，绘制热路径不再做高质量缩放
        self._update_scaled()
        painter = QPainter(self)
        if not self._scaled.isNull():
            ratio = self._scaled.devicePixelRatioF() or 1.0
            logical_w = self._scaled.width() / ratio
            logical_h = self._scaled.height() / ratio
            # 居中裁切：负偏移绘制，超出窗口的部分由控件自身裁剪
            offset_x = max((logical_w - self.width()) / 2.0, 0.0)
            offset_y = max((logical_h - self.height()) / 2.0, 0.0)
            painter.drawPixmap(QPointF(-offset_x, -offset_y), self._scaled)
        # 半透明主题遮罩：降低不透明度，保留背景观感同时保证文字可读
        painter.fillRect(self.rect(), self.overlay)


class TargetDialog(QDialog):
    """编辑专注目标与时长的小弹窗。"""

    def __init__(self, target_text, focus_minutes, parent=None):
        # 输入：当前目标文本、当前专注分钟数、可选父窗口
        # 输出：无
        super().__init__(parent)
        self.setWindowTitle("编辑目标")
        self.setModal(True)
        self.resize(320, 180)

        self.target_edit = QLineEdit(target_text)
        self.target_edit.setMaxLength(40)
        self.target_edit.setPlaceholderText("例如：专注写代码")

        self.minutes_spin = QSpinBox()
        self.minutes_spin.setRange(1, 180)
        self.minutes_spin.setValue(int(focus_minutes))
        self.minutes_spin.setSuffix(" 分钟")

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        _style_dialog_button_box(buttons)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("专注目标"))
        layout.addWidget(self.target_edit)
        layout.addWidget(QLabel("专注时长"))
        layout.addWidget(self.minutes_spin)
        layout.addWidget(buttons)


class TodoDialog(QDialog):
    """新增 / 编辑待办事项弹窗：内容、可选时长、完成状态。"""

    def __init__(self, parent=None, todo=None):
        # 输入：可选父窗口 parent；编辑时传入 todo dict，新增时为 None
        # 输出：无
        super().__init__(parent)
        editing = todo is not None
        self.setWindowTitle("编辑待办事项" if editing else "添加待办事项")
        self.setModal(True)
        self.resize(340, 280)

        self.text_edit = QLineEdit(todo["text"] if editing else "")
        self.text_edit.setMaxLength(40)
        self.text_edit.setPlaceholderText("例如：完成周报")

        self.duration_checkbox = QCheckBox("设置任务时长")
        self.minutes_spin = QSpinBox()
        self.minutes_spin.setRange(1, 180)
        self.minutes_spin.setValue(
            (todo["minutes"] if editing and todo["minutes"] else config.POMODORO_FOCUS_MINUTES)
        )
        self.minutes_spin.setSuffix(" 分钟")
        # 编辑已设时长的待办时，默认勾选并直接可改
        self.duration_checkbox.setChecked(bool(editing and todo["minutes"]))
        self.minutes_spin.setEnabled(self.duration_checkbox.isChecked())
        self.duration_checkbox.toggled.connect(self.minutes_spin.setEnabled)

        self.completed_checkbox = QCheckBox("已完成")
        self.completed_checkbox.setVisible(editing)
        self.completed_checkbox.setChecked(bool(editing and todo["completed"]))

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        _style_dialog_button_box(buttons)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("待办内容"))
        layout.addWidget(self.text_edit)
        layout.addWidget(self.duration_checkbox)
        layout.addWidget(self.minutes_spin)
        layout.addWidget(self.completed_checkbox)
        layout.addWidget(buttons)

    def values(self):
        # 输入：无
        # 输出：(待办内容, 时长或 None, 是否已完成)
        text = self.text_edit.text().strip()
        minutes = (
            self.minutes_spin.value() if self.duration_checkbox.isChecked() else None
        )
        return text, minutes, self.completed_checkbox.isChecked()


class DurationDialog(QDialog):
    """为未设置时长的待办临时指定任务时长。"""

    def __init__(self, task_text, parent=None):
        # 输入：待办文本 task_text、可选父窗口 parent
        # 输出：无
        super().__init__(parent)
        self.setWindowTitle("设置任务时长")
        self.setModal(True)
        self.resize(340, 170)

        self.minutes_spin = QSpinBox()
        self.minutes_spin.setRange(1, 180)
        self.minutes_spin.setValue(config.POMODORO_FOCUS_MINUTES)
        self.minutes_spin.setSuffix(" 分钟")

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        _style_dialog_button_box(buttons)

        layout = QVBoxLayout(self)
        task_label = QLabel(f"任务：{task_text}")
        # 任务名来自用户输入，按纯文本展示
        task_label.setTextFormat(Qt.PlainText)
        task_label.setWordWrap(True)
        layout.addWidget(task_label)
        layout.addWidget(QLabel("请设置本次任务时长"))
        layout.addWidget(self.minutes_spin)
        layout.addWidget(buttons)


class MainWindow(QMainWindow):
    """主窗口：主界面（番茄钟 + 设置）与日志页，通过 QStackedWidget 切换。"""

    # 退出请求（由托盘菜单触发真正退出）
    quit_requested = pyqtSignal()
    # 音量滑块变化（0-100）
    volume_changed = pyqtSignal(int)
    # 桌宠缩放滑块变化（50-150，百分比）
    pet_scale_changed = pyqtSignal(int)
    # 坐姿识别开关
    posture_detection_toggled = pyqtSignal(bool)
    # 用户确认提前结束专注
    early_end_confirmed = pyqtSignal()
    # 休息阶段请求跳过剩余休息
    break_skip_requested = pyqtSignal()
    # 目标文本与专注时长被修改
    target_updated = pyqtSignal(str, int)
    # 点击待办事项的执行按钮（待办内容, 时长分钟数）
    todo_start_requested = pyqtSignal(str, int)
    # 请求重新打开坐姿校准向导
    recalibration_requested = pyqtSignal()

    def __init__(self, db, font_family=None, parent=None):
        # 输入：数据库实例 db、界面字体族名 font_family、可选父窗口 parent
        # 输出：无
        super().__init__(parent)
        self.db = db
        self.allow_close = False
        self.font_family = font_family or current_font_family()
        self.target_text = config.DEFAULT_TARGET
        self.focus_minutes = config.POMODORO_FOCUS_MINUTES
        # 当前界面上的待办条目引用，便于增删改时同步更新
        self._todos = []
        # 番茄钟状态：休息阶段「提前结束」按钮改为「跳过休息」
        self._pomodoro_state = "IDLE"

        self.setWindowTitle(config.WINDOW_TITLE)
        # 可缩放窗口：小屏 / 高缩放下保证内容可达，同时保留默认尺寸
        self.setMinimumSize(760, 560)
        self.resize(config.WINDOW_WIDTH, config.WINDOW_HEIGHT)
        self.themes = available_themes()
        self.settings = QSettings("PosturePet", "PosturePet")
        central = BackgroundWidget(str(DEFAULT_IMAGE))
        self.setCentralWidget(central)

        outer = QVBoxLayout(central)
        outer.setContentsMargins(18, 6, 18, 18)
        outer.setSpacing(0)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_main_page())
        self.stack.addWidget(self._build_log_page())
        outer.addWidget(self.stack, 1)

        self.refresh_log()
        # 从数据库恢复历史待办，保证重启后数据不丢失
        self._load_todos()

    def _apply_theme(self, name):
        path, overlay, accent = self.themes[name]
        self.centralWidget().set_background(path, overlay)
        color = QColor(accent)
        default = name == "默认"
        style = STYLE_SHEET.replace("__APP_FONT__", self.font_family)
        style = style.replace("#2dd1b3", accent)
        if not default:
            style = style.replace("#65e1ca", color.lighter(115).name())
            style = style.replace("#229d86", color.darker(125).name())
            style = style.replace("#4C9AFF", accent)
        self.setStyleSheet(style)
        self.settings.setValue("theme", name)

    def _build_main_page(self):
        # 输入：无
        # 输出：主界面 QWidget（左 6 : 右 4 两栏）
        page = QWidget()
        columns = QHBoxLayout(page)
        columns.setContentsMargins(0, 0, 0, 0)
        columns.setSpacing(16)

        # 左侧：核心操作区
        left_card = QFrame()
        left_card.setObjectName("card")
        left_card.setMinimumWidth(420)
        left = QVBoxLayout(left_card)
        left.setContentsMargins(28, 28, 28, 28)
        left.setSpacing(14)

        self.time_label = QLabel(self._format_seconds(self.focus_minutes * 60))
        self.time_label.setObjectName("timer")
        self.time_label.setAlignment(Qt.AlignCenter)

        self.target_label = QLabel(f"目标：{self.target_text}")
        self.target_label.setObjectName("targetLabel")
        self.target_label.setAlignment(Qt.AlignCenter)
        # 用户输入按纯文本渲染，避免 < > & 被当作富文本标签
        self.target_label.setTextFormat(Qt.PlainText)

        self.start_button = QPushButton("开始专注")
        self.start_button.setObjectName("actionButton")
        self.start_button.setMinimumHeight(48)

        self.end_button = QPushButton("提前结束")
        self.end_button.setObjectName("actionButton")
        self.end_button.setMinimumHeight(48)
        self.end_button.setEnabled(False)

        self.edit_button = QPushButton("编辑目标")
        self.edit_button.setObjectName("actionButton")
        self.edit_button.setMinimumHeight(48)

        # 三个操作按钮横向等间距排列
        action_row = QHBoxLayout()
        action_row.setSpacing(10)
        for button in (self.start_button, self.end_button, self.edit_button):
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            action_row.addWidget(button, 1)

        left.addWidget(self.time_label)
        left.addWidget(self.target_label)
        left.addSpacing(10)
        left.addLayout(action_row)

        # 待办事项模块：标题 + 添加按钮 + 可滚动列表
        todo_header = QHBoxLayout()
        todo_title = QLabel("待办事项")
        todo_title.setObjectName("sectionTitle")
        self.add_todo_button = QPushButton("添加待办事项")
        self.add_todo_button.setObjectName("addTodoButton")
        self.add_todo_button.setMinimumHeight(36)
        todo_header.addWidget(todo_title)
        todo_header.addStretch(1)
        todo_header.addWidget(self.add_todo_button)

        self.todo_scroll = QScrollArea()
        self.todo_scroll.setWidgetResizable(True)
        self.todo_scroll.setFrameShape(QFrame.NoFrame)
        self.todo_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.todo_scroll.setMinimumHeight(130)
        self.todo_container = QWidget()
        self.todo_layout = QVBoxLayout(self.todo_container)
        self.todo_layout.setContentsMargins(0, 0, 4, 0)
        self.todo_layout.setSpacing(8)
        # 让容器高度跟随内容增长，条目超出可视区域时才能出现滚动条
        self.todo_layout.setSizeConstraint(QLayout.SetMinAndMaxSize)
        # 末尾保留伸缩，新条目统一插到它前面
        self.todo_layout.addStretch(1)
        self.todo_scroll.setWidget(self.todo_container)

        left.addSpacing(6)
        left.addLayout(todo_header)
        left.addWidget(self.todo_scroll, 1)

        # 右侧：状态与功能区
        right_card = QFrame()
        right_card.setObjectName("card")
        right_card.setMinimumWidth(260)
        right = QVBoxLayout(right_card)
        right.setContentsMargins(24, 24, 24, 24)
        right.setSpacing(10)

        title = QLabel("设置")
        title.setObjectName("sectionTitle")

        self.volume_value = QLabel(str(config.VOLUME))
        self.volume_value.setObjectName("valueLabel")
        self.volume_slider = QSlider(Qt.Horizontal)
        self.volume_slider.setRange(0, 100)
        self.volume_slider.setValue(int(config.VOLUME))

        self.scale_value = QLabel(f"{config.PET_SCALE}%")
        self.scale_value.setObjectName("valueLabel")
        self.scale_slider = QSlider(Qt.Horizontal)
        self.scale_slider.setRange(50, 150)
        self.scale_slider.setValue(int(config.PET_SCALE))

        self.posture_checkbox = QCheckBox("开启坐姿识别")
        self.posture_checkbox.setChecked(True)

        self.recalibrate_button = QPushButton("重新校准")
        self.recalibrate_button.setObjectName("ghostButton")
        self.recalibrate_button.setMinimumHeight(40)

        self.log_button = QPushButton("查看日志")
        self.log_button.setMinimumHeight(48)

        theme_row = QHBoxLayout()
        theme_row.addWidget(QLabel("背景主题"))
        self.theme_combo = QComboBox()
        self.theme_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.theme_combo.setMinimumContentsLength(5)
        self.theme_combo.addItems(list(self.themes))
        saved = self.settings.value("theme", "默认", type=str)
        # 兼容旧版使用图片文件名保存的主题。
        for name, (path, _, _) in self.themes.items():
            if saved in (name, path.name):
                self.theme_combo.setCurrentText(name)
                break
        self.theme_combo.currentTextChanged.connect(self._apply_theme)
        self._apply_theme(self.theme_combo.currentText())
        theme_row.addWidget(self.theme_combo, 1)

        right.addWidget(title)
        right.addLayout(theme_row)
        right.addWidget(QLabel("音量"))
        right.addWidget(self.volume_slider)
        right.addWidget(self.volume_value)
        right.addSpacing(8)
        right.addWidget(QLabel("桌宠大小"))
        right.addWidget(self.scale_slider)
        right.addWidget(self.scale_value)
        right.addSpacing(8)
        right.addWidget(self.posture_checkbox)
        right.addWidget(self.recalibrate_button)
        right.addStretch(1)
        right.addWidget(self.log_button)

        columns.addWidget(left_card, 6)
        columns.addWidget(right_card, 4)

        # 信号连接
        self.volume_slider.valueChanged.connect(self._on_volume_changed)
        self.scale_slider.valueChanged.connect(self._on_scale_changed)
        self.posture_checkbox.toggled.connect(self.posture_detection_toggled)
        self.recalibrate_button.clicked.connect(self.recalibration_requested.emit)
        self.end_button.clicked.connect(self._confirm_early_end)
        self.edit_button.clicked.connect(self._edit_target)
        self.add_todo_button.clicked.connect(self._add_todo_clicked)
        self.log_button.clicked.connect(self._open_log_page)

        # 小屏 / 高缩放下主页面可纵向滚动，保证底部按钮始终可达
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(page)
        return scroll

    def _build_log_page(self):
        # 输入：无
        # 输出：日志页 QWidget（返回按钮 + 时间维度切换 + 统计总结 + 详细记录）
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        top_row = QHBoxLayout()
        top_row.setSpacing(8)
        self.back_button = QPushButton("返回")
        self.back_button.setObjectName("ghostButton")
        self.back_button.setFixedWidth(88)
        self.back_button.clicked.connect(self.show_main_page)
        top_row.addWidget(self.back_button)
        top_row.addStretch(1)

        # 时间维度分段按钮：可选中、互斥单选，默认选中「当天」
        self.log_period_group = QButtonGroup(self)
        self.log_period_group.setExclusive(True)
        self.log_period_buttons = {}
        for key, text, _, _ in LOG_PERIOD_OPTIONS:
            button = QPushButton(text)
            button.setObjectName("periodButton")
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            self.log_period_group.addButton(button)
            self.log_period_buttons[key] = button
            top_row.addWidget(button)
        self.log_period_buttons["day"].setChecked(True)
        self.log_period_group.buttonClicked.connect(self._on_log_period_clicked)
        layout.addLayout(top_row)

        # 顶部统计总结：加粗、稍大字号，随所选时间维度动态刷新
        self.log_summary_label = QLabel()
        self.log_summary_label.setObjectName("logSummary")
        self.log_summary_label.setWordWrap(True)
        self.log_summary_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        layout.addWidget(self.log_summary_label)

        self.log_view = QTextBrowser()
        layout.addWidget(self.log_view, 1)
        return page

    @staticmethod
    def _format_seconds(seconds):
        # 输入：秒数 seconds
        # 输出：mm:ss 字符串
        seconds = max(int(seconds), 0)
        return f"{seconds // 60:02d}:{seconds % 60:02d}"

    def _format_record(self, record):
        # 输入：单条专注记录 dict
        # 输出：人性化日志文本
        start = time.strftime("%Y-%m-%d %H:%M", time.localtime(record["start_time"]))
        end = time.strftime("%H:%M", time.localtime(record["end_time"]))
        return (
            f"[{start} - {end}] 目标：{record['target']}\n"
            f"总结：本次专注期间，警告次数为 {record['warning_count']} 次。\n"
            f"{record['comment']}"
        )

    def _current_log_period(self):
        # 输入：无
        # 输出：当前选中的时间维度（'day' / 'week' / 'month'）
        for key, button in self.log_period_buttons.items():
            if button.isChecked():
                return key
        return "day"

    def _on_log_period_clicked(self, button):
        # 输入：被点击的按钮 button
        # 输出：无，切换到对应时间维度并刷新统计与记录
        for key, candidate in self.log_period_buttons.items():
            if candidate is button:
                self.refresh_log(key)
                return

    @staticmethod
    def _format_period_duration(duration_minutes):
        # 输入：总专注分钟数 duration_minutes
        # 输出：“Y 小时 Z 分钟”文案（四舍五入到整分钟）
        total = max(int(round(duration_minutes)), 0)
        return f"{total // 60} 小时 {total % 60} 分钟"

    @staticmethod
    def _build_posture_comment(count, warnings):
        # 输入：当前周期专注次数 count、警告次数 warnings
        # 输出：人性化坐姿概括文案
        if warnings == 0:
            return "坐姿非常端正，是健康小标兵！"
        # 平均每次专注的警告次数不超过 2 次视为“少量警告”
        average = warnings / count if count else float(warnings)
        if average <= 2:
            return "坐姿总体保持良好，偶尔需要提醒。"
        return "坐姿有待提高，记得多挺直腰板哦，颈椎会感谢你的。"

    def _build_log_summary_text(self, period, current, previous):
        # 输入：时间维度 period、当前周期统计 current、上一周期统计 previous
        # 输出：顶部统计总结文案；统计行 + 对比行 + 坐姿概括
        _, _, current_label, prev_label = next(
            option for option in LOG_PERIOD_OPTIONS if option[0] == period
        )
        if current["count"] == 0:
            return f"{current_label}还没有完成的专注记录，先开始一次专注吧。"

        lines = [
            f"{current_label}已专注 {current['count']} 次，"
            f"共计 {self._format_period_duration(current['duration_minutes'])}，"
            f"期间预警次数为 {current['warnings']} 次。"
        ]
        comparisons = []
        if current["count"] > previous["count"]:
            comparisons.append(
                f"专注次数比{prev_label}增加了 "
                f"{current['count'] - previous['count']} 次，继续保持！"
            )
        if current["warnings"] < previous["warnings"]:
            comparisons.append(
                f"坐姿预警比{prev_label}减少了 "
                f"{previous['warnings'] - current['warnings']} 次，进步很大！"
            )
        if comparisons:
            lines.append("".join(comparisons))
        lines.append(self._build_posture_comment(current["count"], current["warnings"]))
        return "\n".join(lines)

    def refresh_log(self, period_type=None):
        # 输入：时间维度 period_type（'day' / 'week' / 'month'），None 表示沿用当前选中项
        # 输出：无，刷新顶部统计总结与下方详细记录列表
        period = period_type or self._current_log_period()
        if period_type is not None:
            button = self.log_period_buttons.get(period_type)
            if button is not None:
                button.setChecked(True)

        current = self.db.get_period_summary(period)
        previous = self.db.get_previous_period_summary(period)
        self.log_summary_label.setText(
            self._build_log_summary_text(period, current, previous)
        )

        records = self.db.get_period_records(period)
        if not records:
            self.log_view.setPlainText("该时间范围内暂无完成的专注记录。")
            return
        blocks = [self._format_record(record) for record in records]
        self.log_view.setPlainText("\n\n".join(blocks))

    def show_log_page(self):
        # 输入：无
        # 输出：无，切到日志页
        self.refresh_log()
        self.stack.setCurrentIndex(1)

    def show_main_page(self):
        # 输入：无
        # 输出：无，切回主界面
        self.stack.setCurrentIndex(0)

    def _open_log_page(self):
        # 输入：无
        # 输出：无，查看日志按钮的槽
        self.show_log_page()

    def _on_volume_changed(self, value):
        # 输入：滑块值 value（0-100）
        # 输出：无，更新显示并对外发出信号
        self.volume_value.setText(str(value))
        self.volume_changed.emit(value)

    def _on_scale_changed(self, value):
        # 输入：滑块值 value（50-150）
        # 输出：无，更新显示并对外发出信号
        self.scale_value.setText(f"{value}%")
        self.pet_scale_changed.emit(value)

    def _confirm_early_end(self):
        # 输入：无
        # 输出：无；休息阶段直接跳过，专注阶段二次确认后才提前结束
        if self._pomodoro_state == "BREAKING":
            self.break_skip_requested.emit()
            return
        answer = QMessageBox.question(
            self,
            "提前结束",
            "确定要提前结束本次专注吗？本次记录会被保存。",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer == QMessageBox.Yes:
            self.early_end_confirmed.emit()

    def _edit_target(self):
        # 输入：无
        # 输出：无，弹窗修改目标与时长
        dialog = TargetDialog(self.target_text, self.focus_minutes, self)
        if dialog.exec_() != QDialog.Accepted:
            return
        target = dialog.target_edit.text().strip() or config.DEFAULT_TARGET
        minutes = dialog.minutes_spin.value()
        self.target_text = target
        self.focus_minutes = minutes
        self.target_label.setText(f"目标：{target}")
        self.target_updated.emit(target, minutes)

    def update_time(self, seconds):
        # 输入：剩余秒数 seconds
        # 输出：无，倒计时 Label 显示 mm:ss
        self.time_label.setText(self._format_seconds(seconds))

    def handle_state_change(self, state):
        # 输入：番茄钟状态 state（IDLE / FOCUSING / BREAKING）
        # 输出：无，更新按钮文案与可用状态
        self._pomodoro_state = state
        if state == "FOCUSING":
            self.start_button.setText("暂停")
            self.start_button.setEnabled(True)
            self.end_button.setText("提前结束")
            self.end_button.setEnabled(True)
            self.edit_button.setEnabled(False)
        elif state == "BREAKING":
            self.start_button.setText("休息中")
            self.start_button.setEnabled(False)
            # 休息阶段允许一键跳过，避免被锁在休息倒计时里
            self.end_button.setText("跳过休息")
            self.end_button.setEnabled(True)
            self.edit_button.setEnabled(False)
        else:
            self.start_button.setText("开始专注")
            self.start_button.setEnabled(True)
            self.end_button.setText("提前结束")
            self.end_button.setEnabled(False)
            self.edit_button.setEnabled(True)

    def set_start_text(self, text):
        # 输入：按钮文案 text（如“继续”）
        # 输出：无；用于暂停/恢复时同步按钮显示
        self.start_button.setText(text)

    def apply_target(self, text, minutes):
        # 输入：目标文本 text、专注时长 minutes
        # 输出：无；待办启动时同步目标显示（不触发 target_updated）
        self.target_text = text
        self.focus_minutes = int(minutes)
        self.target_label.setText(f"目标：{text}")

    @staticmethod
    def _format_todo_duration(minutes):
        # 输入：时长分钟数 minutes（可为 None）
        # 输出：时长展示文案，未设置时明确标识
        return f"{minutes} 分钟" if minutes else "未设置时长"

    def _clear_todo_rows(self):
        # 输入：无
        # 输出：无，移除界面上的全部待办条目
        for todo in list(self._todos):
            self.todo_layout.removeWidget(todo["frame"])
            todo["frame"].deleteLater()
        self._todos.clear()

    def _load_todos(self):
        # 输入：无
        # 输出：无，从数据库读取待办并重建列表（重启后数据不丢）
        self._clear_todo_rows()
        try:
            records = self.db.get_todos()
        except Exception as exc:
            print(f"读取待办失败：{exc}")
            return
        for record in records:
            self._append_todo_row(record)

    def _add_todo_clicked(self):
        # 输入：无
        # 输出：无，新增待办并写入数据库
        dialog = TodoDialog(self)
        if dialog.exec_() != QDialog.Accepted:
            return
        text, minutes, _ = dialog.values()
        if not text:
            return
        todo_id = self.db.add_todo(text, minutes)
        if todo_id is None:
            QMessageBox.warning(self, "保存失败", "待办事项写入数据库失败，请重试。")
            return
        self._append_todo_row(
            {"id": todo_id, "text": text, "minutes": minutes, "completed": False}
        )
        QTimer.singleShot(0, self._scroll_todos_to_bottom)

    def _append_todo_row(self, todo):
        # 输入：待办 dict（id / text / minutes / completed）
        # 输出：无，把一条待办渲染到列表
        frame = QFrame()
        frame.setObjectName("todoItem")
        row = QHBoxLayout(frame)
        row.setContentsMargins(10, 6, 8, 6)
        row.setSpacing(6)

        info = QVBoxLayout()
        info.setSpacing(2)
        text_label = QLabel(todo["text"])
        text_label.setObjectName("todoText")
        # 待办内容来自用户输入，禁止按富文本解析
        text_label.setTextFormat(Qt.PlainText)
        text_label.setWordWrap(True)
        text_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

        duration_label = QLabel(self._format_todo_duration(todo["minutes"]))
        duration_label.setObjectName("todoDuration")
        info.addWidget(text_label)
        info.addWidget(duration_label)

        edit_button = QPushButton("编辑")
        edit_button.setObjectName("todoEdit")
        edit_button.setFixedWidth(54)
        edit_button.setMinimumHeight(30)

        delete_button = QPushButton("删除")
        delete_button.setObjectName("todoDelete")
        delete_button.setFixedWidth(54)
        delete_button.setMinimumHeight(30)

        start_button = QPushButton("开始")
        start_button.setObjectName("todoStart")
        start_button.setFixedWidth(54)
        start_button.setMinimumHeight(30)

        row.addLayout(info, 1)
        row.addWidget(edit_button)
        row.addWidget(delete_button)
        row.addWidget(start_button)

        entry = {
            "id": todo.get("id"),
            "text": todo["text"],
            "minutes": todo["minutes"],
            "completed": bool(todo["completed"]),
            "frame": frame,
            "text_label": text_label,
            "duration_label": duration_label,
        }
        self._refresh_todo_style(entry)
        edit_button.clicked.connect(lambda: self._edit_todo(entry))
        delete_button.clicked.connect(lambda: self._delete_todo(entry))
        start_button.clicked.connect(lambda: self._on_todo_start(entry))

        self.todo_layout.insertWidget(self.todo_layout.count() - 1, frame)
        self._todos.append(entry)

    @staticmethod
    def _refresh_todo_style(entry):
        # 输入：待办 dict
        # 输出：无，同步时长文案与完成状态的删除线样式
        entry["duration_label"].setText(
            MainWindow._format_todo_duration(entry["minutes"])
        )
        font = entry["text_label"].font()
        font.setStrikeOut(entry["completed"])
        entry["text_label"].setFont(font)
        entry["text_label"].setStyleSheet(
            "color: #9AA7B8;" if entry["completed"] else "color: #2B3A55;"
        )

    def _edit_todo(self, todo):
        # 输入：待办 dict
        # 输出：无，编辑内容 / 时长 / 完成状态并同步数据库
        dialog = TodoDialog(self, todo)
        if dialog.exec_() != QDialog.Accepted:
            return
        text, minutes, completed = dialog.values()
        if not text:
            return
        if not self.db.update_todo(todo["id"], text, minutes, completed):
            QMessageBox.warning(self, "保存失败", "待办事项更新失败，请重试。")
            return
        todo.update({"text": text, "minutes": minutes, "completed": completed})
        todo["text_label"].setText(text)
        self._refresh_todo_style(todo)

    def _delete_todo(self, todo):
        # 输入：待办 dict
        # 输出：无，二次确认后删除单条待办并同步数据库
        # 用显式 QMessageBox 设置纯文本，避免用户输入被当作富文本解析
        box = QMessageBox(self)
        box.setWindowTitle("删除待办")
        box.setIcon(QMessageBox.Question)
        box.setTextFormat(Qt.PlainText)
        box.setText(f"确定删除待办「{todo['text']}」吗？")
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        box.setDefaultButton(QMessageBox.No)
        answer = box.exec_()
        if answer != QMessageBox.Yes:
            return
        if not self.db.delete_todo(todo["id"]):
            QMessageBox.warning(self, "删除失败", "待办事项删除失败，请重试。")
            return
        self.todo_layout.removeWidget(todo["frame"])
        todo["frame"].deleteLater()
        self._todos.remove(todo)

    def _scroll_todos_to_bottom(self):
        # 输入：无
        # 输出：无，滚动到底部，方便看到刚添加的待办
        bar = self.todo_scroll.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _on_todo_start(self, todo):
        # 输入：待办 dict
        # 输出：无；未设置时长时先弹窗补全，再发出启动计时信号
        minutes = todo["minutes"]
        if minutes is None:
            dialog = DurationDialog(todo["text"], self)
            if dialog.exec_() != QDialog.Accepted:
                return
            minutes = dialog.minutes_spin.value()
            todo["minutes"] = minutes
            self.db.update_todo(todo["id"], todo["text"], minutes, todo["completed"])
            self._refresh_todo_style(todo)
        self.todo_start_requested.emit(todo["text"], minutes)

    def closeEvent(self, event):
        # 输入：关闭事件 event
        # 输出：无；默认只隐藏窗口，真正退出时先置 allow_close
        if self.allow_close:
            event.accept()
        else:
            event.ignore()
            self.hide()
