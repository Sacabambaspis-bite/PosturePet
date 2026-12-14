import os
import sys
from pathlib import Path

# 直接运行本脚本时，把项目根目录加入模块搜索路径
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# 无显示器环境下用 offscreen 平台运行
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtWidgets import QApplication

from core.pomodoro import Pomodoro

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
