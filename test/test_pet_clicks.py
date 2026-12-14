import os
import sys
import time
from pathlib import Path

# 直接运行本脚本时，把项目根目录加入模块搜索路径，保证能导入 ui / utils
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# 无显示器环境下用 offscreen 平台运行，保证跨系统可执行
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import QEvent, QPointF, Qt
from PyQt5.QtGui import QMouseEvent
from PyQt5.QtWidgets import QApplication

from ui.pet_widget import PetWidget, SINGLE_CLICK_EXTRA_MS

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
