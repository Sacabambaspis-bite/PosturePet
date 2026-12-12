import time

from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPixmap
from PyQt5.QtWidgets import (
    QCheckBox,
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
BACKGROUND_IMAGE = "assests/images/bg_main.png"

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
    background-color: #4C9AFF;
    color: #FFFFFF;
    border: none;
    border-radius: 10px;
    padding: 12px 18px;
    font-size: 25px;
}
QPushButton:hover {
    background-color: #3A86E8;
}
QPushButton:pressed {
    background-color: #2F73CC;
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
"""


class BackgroundWidget(QWidget):
    """绘制背景图并覆盖半透明白色遮罩，保证内容清晰。"""

    def __init__(self, image_path, parent=None):
        # 输入：背景图路径 image_path、可选父窗口 parent
        # 输出：无
        super().__init__(parent)
        self._pixmap = QPixmap(image_path)

    def paintEvent(self, event):
        # 输入：绘制事件 event
        # 输出：无，先铺背景图再叠一层半透明白色
        painter = QPainter(self)
        if not self._pixmap.isNull():
            painter.drawPixmap(
                self.rect(),
                self._pixmap.scaled(
                    self.size(), Qt.IgnoreAspectRatio, Qt.SmoothTransformation
                ),
            )
        # 半透明白色遮罩：降低不透明度，保留背景观感同时保证文字可读
        painter.fillRect(self.rect(), QColor(255, 255, 255, 120))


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

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"任务：{task_text}"))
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
    # 目标文本与专注时长被修改
    target_updated = pyqtSignal(str, int)
    # 点击待办事项的执行按钮（待办内容, 时长分钟数）
    todo_start_requested = pyqtSignal(str, int)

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

        self.setWindowTitle(config.WINDOW_TITLE)
        self.setFixedSize(config.WINDOW_WIDTH, config.WINDOW_HEIGHT)
        self.setStyleSheet(STYLE_SHEET.replace("__APP_FONT__", self.font_family))

        central = BackgroundWidget(config.resource_path(BACKGROUND_IMAGE))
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
        left = QVBoxLayout(left_card)
        left.setContentsMargins(28, 28, 28, 28)
        left.setSpacing(14)

        self.time_label = QLabel(self._format_seconds(self.focus_minutes * 60))
        self.time_label.setObjectName("timer")
        self.time_label.setAlignment(Qt.AlignCenter)

        self.target_label = QLabel(f"目标：{self.target_text}")
        self.target_label.setObjectName("targetLabel")
        self.target_label.setAlignment(Qt.AlignCenter)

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

        self.log_button = QPushButton("查看日志")
        self.log_button.setMinimumHeight(48)

        right.addWidget(title)
        right.addWidget(QLabel("音量"))
        right.addWidget(self.volume_slider)
        right.addWidget(self.volume_value)
        right.addSpacing(8)
        right.addWidget(QLabel("桌宠大小"))
        right.addWidget(self.scale_slider)
        right.addWidget(self.scale_value)
        right.addSpacing(8)
        right.addWidget(self.posture_checkbox)
        right.addStretch(1)
        right.addWidget(self.log_button)

        columns.addWidget(left_card, 6)
        columns.addWidget(right_card, 4)

        # 信号连接
        self.volume_slider.valueChanged.connect(self._on_volume_changed)
        self.scale_slider.valueChanged.connect(self._on_scale_changed)
        self.posture_checkbox.toggled.connect(self.posture_detection_toggled)
        self.end_button.clicked.connect(self._confirm_early_end)
        self.edit_button.clicked.connect(self._edit_target)
        self.add_todo_button.clicked.connect(self._add_todo_clicked)
        self.log_button.clicked.connect(self._open_log_page)
        return page

    def _build_log_page(self):
        # 输入：无
        # 输出：日志页 QWidget（返回按钮 + 可滚动文本区）
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        top_row = QHBoxLayout()
        self.back_button = QPushButton("返回")
        self.back_button.setObjectName("ghostButton")
        self.back_button.setFixedWidth(88)
        self.back_button.clicked.connect(self.show_main_page)
        top_row.addWidget(self.back_button)
        top_row.addStretch(1)
        layout.addLayout(top_row)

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

    def refresh_log(self):
        # 输入：无
        # 输出：无，从数据库读取专注记录并刷新日志页文本
        records = self.db.get_focus_records()
        if not records:
            self.log_view.setPlainText("暂无完成的专注记录，先开始一次专注吧。")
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
        # 输出：无，二次确认后才发出提前结束信号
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
        if state == "FOCUSING":
            self.start_button.setText("暂停")
            self.start_button.setEnabled(True)
            self.end_button.setEnabled(True)
            self.edit_button.setEnabled(False)
        elif state == "BREAKING":
            self.start_button.setText("休息中")
            self.start_button.setEnabled(False)
            self.end_button.setEnabled(False)
            self.edit_button.setEnabled(False)
        else:
            self.start_button.setText("开始专注")
            self.start_button.setEnabled(True)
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
        answer = QMessageBox.question(
            self,
            "删除待办",
            f"确定删除待办「{todo['text']}」吗？",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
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
