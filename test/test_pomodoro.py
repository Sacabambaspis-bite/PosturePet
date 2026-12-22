import os
import sys
from pathlib import Path

# 直接运行本脚本时，把项目根目录加入模块搜索路径
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# 无显示器环境下用 offscreen 平台运行
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtWidgets import QApplication

from core.pomodoro import (
    POSTURE_WARNING_PAUSE_COUNT,
    POSTURE_WARNING_WINDOW_SECONDS,
    Pomodoro,
)

TESTS = []


def test_case(func):
    # 输入：测试函数 func
    # 输出：原样返回 func，同时登记到测试列表
    TESTS.append(func)
    return func


def start_breaking(pomodoro):
    # 输入：番茄钟实例 pomodoro
    # 输出：无；把计时推进到休息阶段（专注剩余 1 秒后自然结束）
    pomodoro.start_focus()
    pomodoro.remaining_seconds = 1
    pomodoro._on_timeout()
    assert pomodoro.state == Pomodoro.BREAKING


@test_case
def test_skip_break_returns_to_idle():
    # 输入：无
    # 输出：无；休息阶段跳过会停止计时、恢复专注时长并回到 IDLE
    pomodoro = Pomodoro()
    states = []
    pomodoro.state_changed.connect(states.append)
    start_breaking(pomodoro)
    assert pomodoro.timer.isActive()

    assert pomodoro.skip_break() is True
    assert pomodoro.state == Pomodoro.IDLE
    assert not pomodoro.timer.isActive()
    assert pomodoro.remaining_seconds == pomodoro.focus_seconds
    assert states == [Pomodoro.FOCUSING, Pomodoro.BREAKING, Pomodoro.IDLE], states


@test_case
def test_skip_break_only_in_breaking():
    # 输入：无
    # 输出：无；待机 / 专注阶段调用 skip_break 不产生任何状态变化
    pomodoro = Pomodoro()
    assert pomodoro.skip_break() is False
    assert pomodoro.state == Pomodoro.IDLE

    pomodoro.start_focus()
    assert pomodoro.skip_break() is False
    assert pomodoro.state == Pomodoro.FOCUSING
    assert pomodoro.timer.isActive()
    pomodoro.reset()


@test_case
def test_skip_break_emits_focus_time_tick():
    # 输入：无
    # 输出：无；跳过休息后剩余时间回到完整专注时长并发出 tick
    pomodoro = Pomodoro()
    start_breaking(pomodoro)
    ticks = []
    pomodoro.tick.connect(ticks.append)
    pomodoro.skip_break()
    assert ticks and ticks[-1] == pomodoro.focus_seconds, ticks


@test_case
def test_third_warning_within_one_minute_pauses():
    # 输入：无
    # 输出：无；60 秒内前两次仅累计，第三次才暂停并锁定坐姿暂停状态
    pomodoro = Pomodoro()
    alerts = []
    lock_events = []
    pomodoro.warning_requested.connect(lambda: alerts.append(1))
    pomodoro.posture_pause_changed.connect(lock_events.append)
    pomodoro.start_focus()

    assert pomodoro.handle_posture_warning("WARNING", 0.0) is False
    assert pomodoro.handle_posture_warning("WARNING", 30.0) is False
    assert pomodoro.timer.isActive()
    assert not pomodoro.posture_pause_active
    assert alerts == []

    assert pomodoro.handle_posture_warning("WARNING", 59.9) is True
    assert not pomodoro.timer.isActive()
    assert pomodoro.is_focusing
    assert pomodoro.posture_pause_active
    assert alerts == [1]
    assert lock_events == [True]
    pomodoro.reset()


@test_case
def test_warning_window_is_sliding_and_includes_boundary():
    # 输入：无
    # 输出：无；过期警告被移除，恰好 60 秒边界仍计入同一窗口
    pomodoro = Pomodoro()
    pomodoro.start_focus()
    assert pomodoro.handle_posture_warning("WARNING", 0.0) is False
    assert pomodoro.handle_posture_warning("WARNING", 30.0) is False
    # 0 秒警告已过期，此时只有 30 / 61 秒两次，不得暂停
    assert pomodoro.handle_posture_warning("WARNING", 61.0) is False
    assert pomodoro.timer.isActive()
    # 30 / 61 / 90 秒三次落在长度为 60 秒的窗口内
    assert pomodoro.handle_posture_warning("WARNING", 90.0) is True
    assert not pomodoro.timer.isActive()
    pomodoro.reset()


@test_case
def test_sparse_warnings_never_pause():
    # 输入：无
    # 输出：无；相邻警告均超过一分钟时持续累计不到三次，计时保持运行
    pomodoro = Pomodoro()
    pomodoro.start_focus()
    for current_time in (0.0, 61.0, 122.0, 183.0):
        assert pomodoro.handle_posture_warning("WARNING", current_time) is False
        assert pomodoro.timer.isActive()
        assert not pomodoro.posture_pause_active
    pomodoro.reset()


@test_case
def test_only_running_focus_warnings_are_counted():
    # 输入：无
    # 输出：无；非 WARNING、手动暂停期间的警告均不占计数
    pomodoro = Pomodoro()
    pomodoro.start_focus()
    assert pomodoro.handle_posture_warning("NORMAL", 0.0) is False
    assert pomodoro.handle_posture_warning("TOO_CLOSE", 0.0) is False
    pomodoro.pause()
    for current_time in (0.0, 10.0, 20.0):
        assert pomodoro.handle_posture_warning("WARNING", current_time) is False
    assert not pomodoro.posture_pause_active

    pomodoro.resume()
    assert pomodoro.handle_posture_warning("WARNING", 30.0) is False
    assert pomodoro.handle_posture_warning("WARNING", 40.0) is False
    assert pomodoro.handle_posture_warning("WARNING", 50.0) is True
    pomodoro.reset()


@test_case
def test_manual_resume_unlocks_and_restarts_warning_count():
    # 输入：无
    # 输出：无；手动继续恢复计时并解除锁定，暂停前计数不会带入下一轮
    pomodoro = Pomodoro()
    lock_events = []
    pomodoro.posture_pause_changed.connect(lock_events.append)
    pomodoro.start_focus()
    for current_time in (0.0, 10.0, 20.0):
        pomodoro.handle_posture_warning("WARNING", current_time)
    assert pomodoro.posture_pause_active

    pomodoro.resume()
    assert pomodoro.timer.isActive()
    assert not pomodoro.posture_pause_active
    assert lock_events == [True, False]
    assert pomodoro.handle_posture_warning("WARNING", 30.0) is False
    assert pomodoro.handle_posture_warning("WARNING", 40.0) is False
    assert pomodoro.timer.isActive()
    pomodoro.reset()


@test_case
def test_reset_clears_posture_pause_lock():
    # 输入：无
    # 输出：无；提前结束当前专注时同时解除坐姿暂停锁定
    pomodoro = Pomodoro()
    lock_events = []
    pomodoro.posture_pause_changed.connect(lock_events.append)
    pomodoro.start_focus()
    for current_time in (0.0, 10.0, 20.0):
        pomodoro.handle_posture_warning("WARNING", current_time)
    assert pomodoro.posture_pause_active

    pomodoro.reset()
    assert pomodoro.state == Pomodoro.IDLE
    assert not pomodoro.posture_pause_active
    assert lock_events == [True, False]


@test_case
def test_pause_rule_configuration():
    # 输入：无
    # 输出：无；固定使用 60 秒窗口与三次警告阈值
    assert POSTURE_WARNING_WINDOW_SECONDS == 60.0
    assert POSTURE_WARNING_PAUSE_COUNT == 3


def main():
    # 输入：无
    # 输出：退出码；0 表示全部通过，1 表示存在失败用例
    app = QApplication.instance() or QApplication([])
    failures = 0
    for func in TESTS:
        try:
            func()
        except Exception as exc:
            failures += 1
            print(f"[FAIL] {func.__name__}: {exc}")
        else:
            print(f"[PASS] {func.__name__}")
    print(f"\n共 {len(TESTS)} 个用例，失败 {failures} 个")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
