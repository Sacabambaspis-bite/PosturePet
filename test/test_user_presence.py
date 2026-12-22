import sys
from pathlib import Path

# 直接运行本脚本时，把项目根目录加入模块搜索路径，保证能导入 core / utils
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# 注意：必须先导入 camera_thread（内部先加载 mediapipe 再加载 PyQt5），
# 本环境下若 PyQt5 先被导入，mediapipe 会报 DLL 加载失败
import utils.config as config
from core.camera_thread import (
    CameraThread,
    FACE_MISS_TOLERANCE_SECONDS,
    too_close_threshold,
)

from PyQt5.QtCore import QCoreApplication

from core.pomodoro import Pomodoro

# 模拟采样步进（秒），与摄像头人脸检测的实际频率同一量级
STEP = 0.1

TESTS = []


def test_case(func):
    # 输入：测试函数 func
    # 输出：原样返回 func，同时登记到测试列表
    TESTS.append(func)
    return func


class PresenceHarness:
    """驱动 CameraThread._update_user_presence 的测试夹具（无摄像头依赖）。"""

    def __init__(self):
        # 输入：无
        # 输出：无，创建未启动的线程实例并记录信号触发时刻
        self.thread = CameraThread()
        self.away_events = []
        self.return_events = []
        self._now = 0.0
        self.thread.user_away.connect(self._on_away)
        self.thread.user_return.connect(self._on_return)

    def _on_away(self):
        # 记录 user_away 的触发时刻
        self.away_events.append(round(self._now, 2))

    def _on_return(self):
        # 记录 user_return 的触发时刻
        self.return_events.append(round(self._now, 2))

    def step(self, current_time, face_detected):
        # 输入：模拟时间 current_time（秒）、本帧是否检测到有效人脸 face_detected
        # 输出：无，驱动一次离开 / 回归判定
        self._now = round(current_time, 2)
        self.thread._update_user_presence(face_detected, self._now)

    def span(self, start, end, face_detected):
        # 输入：起始时间 start、结束时间 end（不含）、是否有人脸 face_detected
        # 输出：无，按 STEP 步进连续驱动 [start, end) 区间内的每一帧
        count = int(round((end - start) / STEP))
        for index in range(count):
            self.step(start + index * STEP, face_detected)


@test_case
def test_thresholds_config():
    # 输入：无
    # 输出：无；确认离开 15 秒、回归防抖 10 秒、丢帧容错 1 秒的配置口径
    assert config.USER_AWAY_TIMEOUT == 15.0
    assert config.USER_RETURN_DEBOUNCE == 10.0
    assert FACE_MISS_TOLERANCE_SECONDS == 1.0


@test_case
def test_away_counts_from_first_absent_sample():
    # 输入：无
    # 输出：无；启动即无人脸时，从首帧开始累计，满 15 秒才判定离开
    harness = PresenceHarness()
    harness.step(0.0, False)
    harness.span(0.1, 15.0, False)
    assert harness.away_events == [], harness.away_events
    harness.step(15.0, False)
    assert harness.away_events == [15.0], harness.away_events


@test_case
def test_away_requires_full_fifteen_seconds():
    # 输入：无
    # 输出：无；距最后一次人脸不足 15 秒不得判定离开，满 15 秒才发 user_away
    harness = PresenceHarness()
    harness.span(0.0, 5.0, True)
    harness.step(5.0, True)
    # 5.0 -> 19.9 共 14.9 秒无人脸
    harness.span(5.1, 20.0, False)
    assert harness.away_events == [], harness.away_events
    harness.step(20.0, False)
    assert harness.away_events == [20.0], harness.away_events


@test_case
def test_away_emitted_only_once_per_absence():
    # 输入：无
    # 输出：无；同一段离开过程只发一次 user_away，不重复刷信号
    harness = PresenceHarness()
    harness.step(0.0, True)
    harness.span(0.1, 15.0, False)
    harness.step(15.0, False)
    harness.span(15.1, 60.0, False)
    assert harness.away_events == [15.0], harness.away_events


@test_case
def test_return_requires_ten_seconds_debounce():
    # 输入：无
    # 输出：无；人脸回归需连续稳定 10 秒才发 user_return，且只发一次
    harness = PresenceHarness()
    harness.step(0.0, True)
    harness.span(0.1, 15.0, False)
    harness.step(15.0, False)
    assert harness.away_events == [15.0], harness.away_events

    harness.step(70.0, True)
    # 70.0 -> 79.9 共 9.9 秒稳定人脸，不足以提示回归
    harness.span(70.1, 80.0, True)
    assert harness.return_events == [], harness.return_events
    harness.step(80.0, True)
    assert harness.return_events == [80.0], harness.return_events

    # 持续有人脸不得重复提示
    harness.span(80.1, 100.0, True)
    assert harness.return_events == [80.0], harness.return_events


@test_case
def test_short_face_flicker_keeps_debounce():
    # 输入：无
    # 输出：无；回归防抖期间 0.4 秒丢帧（小于 1 秒容错）不打断连续计时
    harness = PresenceHarness()
    harness.step(0.0, True)
    harness.span(0.1, 15.0, False)
    harness.step(15.0, False)
    assert harness.away_events == [15.0], harness.away_events

    harness.step(20.0, True)
    harness.step(20.4, False)
    harness.step(20.8, True)
    harness.span(20.9, 30.0, True)
    assert harness.return_events == [], harness.return_events
    harness.step(30.0, True)
    assert harness.return_events == [30.0], harness.return_events


@test_case
def test_long_face_loss_resets_debounce():
    # 输入：无
    # 输出：无；回归防抖期间丢帧超过 1 秒容错，10 秒需从人脸重新出现后重新累计
    harness = PresenceHarness()
    harness.step(0.0, True)
    harness.span(0.1, 15.0, False)
    harness.step(15.0, False)
    assert harness.away_events == [15.0], harness.away_events

    harness.step(20.0, True)
    harness.step(20.5, False)
    # 20.6 -> 25.9 持续无人脸，超过容错后防抖起点被清空
    harness.span(20.6, 26.0, False)
    harness.step(26.0, True)
    # 若未重置，26.0 - 20.0 = 6 秒；重置后需从 26.0 起再满 10 秒
    harness.span(26.1, 36.0, True)
    assert harness.return_events == [], harness.return_events
    harness.step(36.0, True)
    assert harness.return_events == [36.0], harness.return_events


@test_case
def test_short_absences_never_trigger_away():
    # 输入：无
    # 输出：无；多次短暂离开（每次 < 15 秒）不应误判离开
    harness = PresenceHarness()
    harness.step(0.0, True)
    harness.span(0.1, 10.0, False)
    harness.step(10.0, True)
    harness.span(10.1, 25.0, False)
    harness.step(25.0, True)
    assert harness.away_events == [], harness.away_events


@test_case
def test_away_and_return_cycles_repeat():
    # 输入：无
    # 输出：无；回归后可再次判定离开，离开 / 回归可多轮循环
    harness = PresenceHarness()
    harness.step(0.0, True)
    harness.span(0.1, 15.0, False)
    harness.step(15.0, False)

    harness.step(20.0, True)
    harness.span(20.1, 30.0, True)
    harness.step(30.0, True)
    assert harness.return_events == [30.0], harness.return_events

    harness.span(30.1, 45.0, False)
    harness.step(45.0, False)
    assert harness.away_events == [15.0, 45.0], harness.away_events


@test_case
def test_pomodoro_pause_waits_for_manual_resume():
    # 输入：无
    # 输出：无；离开暂停后仍保持 FOCUSING 与剩余时间，必须手动 resume 才继续计时
    pomodoro = Pomodoro()
    pomodoro.start_focus()
    assert pomodoro.timer.isActive()
    pomodoro.pause()
    assert pomodoro.state == Pomodoro.FOCUSING
    assert pomodoro.is_focusing
    assert not pomodoro.timer.isActive()
    remaining = pomodoro.remaining_seconds
    assert remaining == config.POMODORO_FOCUS_MINUTES * 60
    # 不会自动恢复：只有显式 resume 才重新计时
    pomodoro.resume()
    assert pomodoro.timer.isActive()
    assert pomodoro.remaining_seconds == remaining


@test_case
def test_too_close_threshold_uses_baseline_ratio():
    # 输入：无
    # 输出：无；过近阈值取基线面部占比的 1.3 倍，基线缺失时回退固定阈值
    baseline = {"face_width": 0.2}
    threshold = too_close_threshold(baseline)
    assert abs(threshold - 0.2 * config.FACE_TOO_CLOSE_RATIO) < 1e-9
    # 1.29 倍未达标准，1.3 倍刚好触发
    assert baseline["face_width"] * 1.29 < threshold
    assert baseline["face_width"] * 1.3 >= threshold
    # 未校准 / 基线为 0 时使用兜底阈值
    assert too_close_threshold({"face_width": 0}) == config.FACE_TOO_CLOSE_THRESHOLD
    assert too_close_threshold({}) == config.FACE_TOO_CLOSE_THRESHOLD
    assert too_close_threshold(None) == config.FACE_TOO_CLOSE_THRESHOLD


def main():
    # 输入：无
    # 输出：退出码；0 表示全部通过，1 表示存在失败用例
    app = QCoreApplication.instance() or QCoreApplication([])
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
