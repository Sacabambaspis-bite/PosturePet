import os
import sys
import time
from pathlib import Path
from unittest.mock import patch

# 直接运行本脚本时，把项目根目录加入模块搜索路径，保证能导入 ui / utils
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# 无显示器环境下用 offscreen 平台运行，保证跨系统可执行
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import QEvent, QPointF, QSize, Qt
from PyQt5.QtGui import QMouseEvent, QMovie
from PyQt5.QtWidgets import QApplication

from core.pomodoro import Pomodoro
from ui.pet_widget import (
    BUBBLE_FONT_PX,
    BUBBLE_MIN_WIDTH,
    BUBBLE_PADDING_Y,
    BUBBLE_TIME_FONT_PX,
    PetWidget,
    SINGLE_CLICK_EXTRA_MS,
)

TESTS = []


def test_case(func):
    # 输入：测试函数 func
    # 输出：原样返回 func，同时登记到测试列表
    TESTS.append(func)
    return func


def make_mouse_event(kind, pos, button=Qt.LeftButton, buttons=None):
    # 输入：事件类型 kind、局部坐标 pos、按键 button、按下状态 buttons
    # 输出：局部 / 全局坐标一致的 QMouseEvent（测试中窗口在原点附近）
    if buttons is None:
        buttons = Qt.NoButton if kind == QEvent.MouseButtonRelease else button
    point = QPointF(pos[0], pos[1])
    return QMouseEvent(kind, point, point, button, buttons, Qt.NoModifier)


def press(widget, x=10, y=10, button=Qt.LeftButton):
    # 输入：目标控件 widget、坐标、按键 button
    # 输出：无，发送一次鼠标按下事件
    widget.mousePressEvent(make_mouse_event(QEvent.MouseButtonPress, (x, y), button))


def release(widget, x=10, y=10, button=Qt.LeftButton):
    # 输入：目标控件 widget、坐标、按键 button
    # 输出：无，发送一次鼠标释放事件
    widget.mouseReleaseEvent(make_mouse_event(QEvent.MouseButtonRelease, (x, y), button))


def click(widget, x=10, y=10):
    # 输入：目标控件 widget、坐标
    # 输出：无，模拟一次完整的左键单击
    press(widget, x, y)
    release(widget, x, y)


def double_click(widget, x=10, y=10):
    # 输入：目标控件 widget、坐标
    # 输出：无，模拟系统双击事件序列：按下 → 释放 → 双击 → 释放
    press(widget, x, y)
    release(widget, x, y)
    widget.mouseDoubleClickEvent(
        make_mouse_event(QEvent.MouseButtonDblClick, (x, y))
    )
    release(widget, x, y)


def wait_ms(msec):
    # 输入：等待时长 msec（毫秒）
    # 输出：无，期间持续处理事件循环，使 QTimer 正常触发
    end = time.time() + msec / 1000.0
    while time.time() < end:
        QApplication.processEvents()
        time.sleep(0.01)


def assert_bubble_content_fits(pet, expected_text):
    # 输入：桌宠 pet、预期完整文本 expected_text
    # 输出：无；以 QLabel 自身排版结果验证文字区没有被固定尺寸裁切
    QApplication.processEvents()
    label = pet.bubble_label
    required = label.sizeHint()
    required_height = label.heightForWidth(label.width())
    assert label.text() == expected_text
    single_line_height = label.fontMetrics().height() + 2 * BUBBLE_PADDING_Y
    if required_height <= single_line_height:
        # 单行内容无法靠增加高度避免裁切，完整时间数字必须满足实际宽度
        assert label.width() >= required.width(), (
            expected_text,
            label.width(),
            required.width(),
        )
    assert label.height() >= required.height(), (
        expected_text,
        label.height(),
        required.height(),
    )
    assert label.height() >= required_height, (expected_text, label.height(), required_height)
    assert pet.bubble.width() >= label.width()
    assert pet.bubble.height() >= label.height()


class ClickHarness:
    """共享一个桌宠实例，逐用例重置状态并记录主界面调出次数。"""

    def __init__(self):
        self.pet = PetWidget()
        self.pet.show()
        self.opened = []
        self.pet.open_main_window.connect(lambda: self.opened.append(1))

    def wait_single_click_window(self):
        # 等待超过单击延迟窗口，让挂起的单击计时器触发
        wait_ms(self.pet._single_click_timer.interval() + 150)

    def reset(self):
        # 回到待机常态并清空记录，保证用例之间互不影响
        self.pet._single_click_timer.stop()
        self.pet.bubble_timer.stop()
        self.pet.bubble.hide()
        self.pet.set_timing_active(False)
        self.pet.set_posture_pause_active(False)
        self.pet.reset_emotion()
        self.pet.set_state("NORMAL")
        self.pet.clear_override()
        self.pet._idle_index = 0
        self.pet._refresh_display()
        self.opened.clear()


@test_case
def test_single_click_opens_main_window(harness):
    # 输入：测试夹具 harness
    # 输出：无；单击在双击判定窗口结束后调出主界面，且不切换皮肤
    harness.reset()
    click(harness.pet)
    assert harness.opened == [], "单击不应立即执行"
    assert harness.pet._idle_index == 0
    harness.wait_single_click_window()
    assert harness.opened == [1], harness.opened
    assert harness.pet._idle_index == 0


@test_case
def test_double_click_switches_skin_only(harness):
    # 输入：测试夹具 harness
    # 输出：无；快速双击只切换皮肤，不调出主界面、不重复触发
    harness.reset()
    double_click(harness.pet)
    assert harness.pet._idle_index == 1, harness.pet._idle_index
    assert harness.opened == [], harness.opened
    harness.wait_single_click_window()
    assert harness.opened == [], harness.opened
    assert harness.pet._idle_index == 1


@test_case
def test_slow_two_clicks_are_independent(harness):
    # 输入：测试夹具 harness
    # 输出：无；间隔超过双击窗口的两次点击视为两次独立单击，皮肤不变
    harness.reset()
    click(harness.pet)
    harness.wait_single_click_window()
    click(harness.pet)
    harness.wait_single_click_window()
    assert harness.opened == [1, 1], harness.opened
    assert harness.pet._idle_index == 0


@test_case
def test_drag_does_not_trigger_any_click(harness):
    # 输入：测试夹具 harness
    # 输出：无；拖拽桌面宠物既不调出主界面也不切换皮肤
    harness.reset()
    press(harness.pet, 10, 10)
    harness.pet.mouseMoveEvent(
        make_mouse_event(QEvent.MouseMove, (200, 200), Qt.NoButton, Qt.LeftButton)
    )
    release(harness.pet, 200, 200)
    harness.wait_single_click_window()
    assert harness.opened == [], harness.opened
    assert harness.pet._idle_index == 0


@test_case
def test_right_click_still_opens_main_window(harness):
    # 输入：测试夹具 harness
    # 输出：无；右键单击仍立即调出主界面，且不影响皮肤
    harness.reset()
    press(harness.pet, 10, 10, Qt.RightButton)
    assert harness.opened == [1], harness.opened
    harness.wait_single_click_window()
    assert harness.opened == [1], harness.opened
    assert harness.pet._idle_index == 0


@test_case
def test_double_click_blocked_in_warning_state(harness):
    # 输入：测试夹具 harness
    # 输出：无；姿态警告期间双击不切换皮肤，也不会误调出主界面
    harness.reset()
    harness.pet.set_state("WARNING")
    double_click(harness.pet)
    assert harness.pet._idle_index == 0
    harness.wait_single_click_window()
    assert harness.opened == [], harness.opened


@test_case
def test_double_click_during_timing_shows_time_bubble(harness):
    # 输入：测试夹具 harness
    # 输出：无；计时中双击弹出剩余时间气泡而不是切换皮肤
    harness.reset()
    harness.pet.set_remaining_time(65)
    harness.pet.set_timing_active(True)
    double_click(harness.pet)
    assert harness.pet._idle_index == 0
    assert harness.pet.bubble.isVisible()
    assert harness.pet.bubble_label.text() == "01:05"
    harness.wait_single_click_window()
    assert harness.opened == [], harness.opened
    harness.pet.set_timing_active(False)
    harness.pet.bubble.hide()


@test_case
def test_single_click_works_after_double_click(harness):
    # 输入：测试夹具 harness
    # 输出：无；双击之后单击仍能正常调出主界面，状态未被破坏
    harness.reset()
    double_click(harness.pet)
    harness.wait_single_click_window()
    click(harness.pet)
    harness.wait_single_click_window()
    assert harness.opened == [1], harness.opened
    assert harness.pet._idle_index == 1


@test_case
def test_bubble_stays_on_screen(harness):
    # 输入：测试夹具 harness
    # 输出：无；桌宠位于屏幕四角时气泡完整落在屏幕可用区域内
    harness.reset()
    original = harness.pet.pos()
    area = harness.pet.screen().availableGeometry()
    text = "屏幕边缘气泡测试：这条提醒比较长，用于验证自动翻转与边界收敛。"
    corners = [
        (area.left(), area.top()),
        (area.right() - harness.pet.width(), area.top()),
        (area.left(), area.bottom() - harness.pet.height()),
        (area.right() - harness.pet.width(), area.bottom() - harness.pet.height()),
    ]
    try:
        for x, y in corners:
            harness.pet.move(x, y)
            harness.pet.show_bubble(text)
            QApplication.processEvents()
            rect = harness.pet.bubble.frameGeometry()
            assert rect.left() >= area.left(), (x, y, rect)
            assert rect.top() >= area.top(), (x, y, rect)
            assert rect.right() <= area.right(), (x, y, rect)
            assert rect.bottom() <= area.bottom(), (x, y, rect)
    finally:
        harness.pet.bubble.hide()
        harness.pet.move(original)


@test_case
def test_drag_keeps_pet_visible_on_screen(harness):
    # 输入：测试夹具 harness
    # 输出：无；向屏幕外拖拽时桌宠至少保留 40px 可见，不会彻底丢失
    harness.reset()
    original = harness.pet.pos()
    area = harness.pet.screen().availableGeometry()
    margin = 40
    try:
        for gx, gy in (
            (area.right() + 3000, area.bottom() + 3000),
            (area.left() - 3000, area.top() - 3000),
        ):
            press(harness.pet, 10, 10)
            harness.pet.mouseMoveEvent(
                make_mouse_event(
                    QEvent.MouseMove, (gx, gy), Qt.NoButton, Qt.LeftButton
                )
            )
            release(harness.pet, gx, gy)
            QApplication.processEvents()
            visible = harness.pet.frameGeometry().intersected(area)
            assert visible.width() >= margin, (gx, gy, visible)
            assert visible.height() >= margin, (gx, gy, visible)
    finally:
        harness.pet.move(original)


@test_case
def test_click_delay_covers_system_double_click_interval(harness):
    # 输入：测试夹具 harness
    # 输出：无；单击延迟窗口不小于系统双击间隔 + 缓冲，跨系统判定可靠
    interval = harness.pet._single_click_timer.interval()
    assert interval >= QApplication.doubleClickInterval() + SINGLE_CLICK_EXTRA_MS
    assert SINGLE_CLICK_EXTRA_MS > 0


@test_case
def test_scale_preserves_source_pixel_size_under_high_dpi(harness):
    # 输入：测试夹具 harness
    # 输出：无；DPR=2 时按 DPR 换算逻辑尺寸，避免 GIF 物理尺寸被再次放大
    harness.reset()
    pet = harness.pet
    original_base_size = pet._base_size
    try:
        pet._base_size = QSize(360, 339)
        with patch.object(PetWidget, "devicePixelRatioF", return_value=1.0):
            pet.set_scale_percent(100)
            assert (pet.width(), pet.height()) == (360, 339)
        with patch.object(PetWidget, "devicePixelRatioF", return_value=2.0):
            pet.set_scale_percent(100)
            assert (pet.width(), pet.height()) == (180, 169), pet.size()
            pet.set_scale_percent(150)
            assert (pet.width(), pet.height()) == (270, 254), pet.size()
    finally:
        pet._base_size = original_base_size
        pet.set_scale_percent(100)


@test_case
def test_bubble_font_and_layout_adapt_to_every_scale(harness):
    # 输入：测试夹具 harness
    # 输出：无；50%-150% 全档位字号等比例变化，长文本完整包含在气泡内
    harness.reset()
    pet = harness.pet
    text = "桌宠气泡缩放测试：这是一段用于验证自动换行、字体适配与边界完整性的长文本。"
    original_style = pet.bubble_label.styleSheet()
    original_margins = pet.bubble.layout().contentsMargins()
    original_alignment = pet.bubble_label.alignment()
    pet.show_bubble(text)
    try:
        for percent in range(50, 151):
            pet.set_scale_percent(percent)
            expected_px = max(1, int(BUBBLE_FONT_PX * percent / 100 + 0.5))
            label = pet.bubble_label
            assert label.font().pixelSize() == expected_px, (percent, label.font().pixelSize())
            assert label.text() == text
            assert label.width() <= max(pet.width(), BUBBLE_MIN_WIDTH), percent

            assert_bubble_content_fits(pet, text)

        assert pet.bubble_label.styleSheet() == original_style
        assert pet.bubble.layout().contentsMargins() == original_margins
        assert pet.bubble_label.alignment() == original_alignment
    finally:
        pet.bubble_timer.stop()
        pet.bubble.hide()
        pet.set_scale_percent(100)


@test_case
def test_time_bubble_uses_same_scale_ratio(harness):
    # 输入：测试夹具 harness
    # 输出：无；各档位与多位数倒计时均完整显示，保留 50px 基准并等比例缩放
    harness.reset()
    pet = harness.pet
    pet.set_timing_active(True)
    try:
        for seconds in (0, 65, 5999, 10800):
            pet.set_remaining_time(seconds)
            pet._show_time_bubble()
            for percent in (50, 75, 100, 125, 150):
                pet.set_scale_percent(percent)
                expected_px = max(1, int(BUBBLE_TIME_FONT_PX * percent / 100 + 0.5))
                expected_text = f"{seconds // 60:02d}:{seconds % 60:02d}"
                assert pet.bubble_label.font().pixelSize() == expected_px, percent
                assert_bubble_content_fits(pet, expected_text)
    finally:
        pet.bubble_timer.stop()
        pet.bubble.hide()
        pet.set_timing_active(False)
        pet.set_scale_percent(100)


@test_case
def test_short_multiline_and_long_bubbles_fit_every_scale(harness):
    # 输入：测试夹具 harness
    # 输出：无；短文本、多行暂停提示及长文本在各缩放档位均无裁切
    harness.reset()
    pet = harness.pet
    texts = (
        "短",
        "坐姿保持良好，太棒了，继续加油！期间提醒了 12 次注意休息。",
        "坐直一点哦，要驼背啦！\n番茄钟已暂停，记得点击「继续」恢复计时哦！",
        "不同长度的气泡内容需要完整展示：" + "自动换行且不遮挡任何文字。" * 8,
    )
    try:
        for percent in (50, 75, 100, 125, 150):
            pet.set_scale_percent(percent)
            for text in texts:
                pet.show_bubble(text)
                assert_bubble_content_fits(pet, text)
    finally:
        pet.bubble_timer.stop()
        pet.bubble.hide()
        pet.set_scale_percent(100)


@test_case
def test_posture_pause_keeps_warning_until_manual_resume(harness):
    # 输入：测试夹具 harness
    # 输出：无；第三次警告暂停后 NORMAL 不覆盖 WARNING，手动继续才按真实状态解除
    harness.reset()
    pet = harness.pet
    pomodoro = Pomodoro()
    pomodoro.posture_pause_changed.connect(pet.set_posture_pause_active)
    pet.set_timing_active(True)
    pet.set_state("WARNING")
    pomodoro.start_focus()
    try:
        for current_time in (0.0, 10.0, 20.0):
            pomodoro.handle_posture_warning("WARNING", current_time)
        assert pomodoro.posture_pause_active
        warning_gif = pet._current_gif_path

        pet.set_state("NORMAL")
        QApplication.processEvents()
        assert pet.current_state == "WARNING"
        assert pet._current_gif_path == warning_gif
        assert pet.movie.state() == QMovie.Running
        assert pet.handle_emotion_care("TIRED") is False
        assert pet.current_state == "WARNING"

        pet.reset_emotion()
        assert pet.current_state == "WARNING"
        pomodoro.resume()
        assert not pomodoro.posture_pause_active
        assert pet.current_state == "NORMAL"
    finally:
        pomodoro.reset()
        pet.set_timing_active(False)


@test_case
def test_unlock_respects_still_active_real_warning(harness):
    # 输入：测试夹具 harness
    # 输出：无；手动继续仅解除暂停锁定，若真实坐姿仍异常则继续保持 WARNING
    harness.reset()
    pet = harness.pet
    pet.set_state("WARNING")
    pet.set_posture_pause_active(True)
    pet.set_posture_pause_active(False)
    assert pet.current_state == "WARNING"


def main():
    # 输入：无
    # 输出：退出码；0 表示全部通过，1 表示存在失败用例
    app = QApplication.instance() or QApplication([])
    harness = ClickHarness()
    failures = 0
    for func in TESTS:
        try:
            func(harness)
        except Exception as exc:
            failures += 1
            print(f"[FAIL] {func.__name__}: {exc}")
        else:
            print(f"[PASS] {func.__name__}")
    print(f"\n共 {len(TESTS)} 个用例，失败 {failures} 个")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
