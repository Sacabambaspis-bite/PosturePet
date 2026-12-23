import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import utils.config as config
from core.emotion_state import EmotionStateMachine

TESTS = []


def test_case(func):
    # 输入：测试函数 func
    # 输出：原样返回 func，同时登记到测试列表
    TESTS.append(func)
    return func


def feed(machine, seconds, ear, brow_ratio, start=0.0, step=0.1):
    # 输入：状态机、持续时长（秒）、EAR、皱眉比例、起始时间与采样间隔
    # 输出：最后一个状态；按固定间隔模拟人脸帧
    state = machine.state
    now = start
    for _ in range(int(round(seconds / step))):
        state = machine.update(ear, brow_ratio, now)
        now += step
    return state, now


@test_case
def test_sustained_droopy_eyes_trigger_tired():
    # 输入：无
    # 输出：无；EAR 持续低于阈值累计 8 秒后进入 TIRED
    machine = EmotionStateMachine()
    state, _ = feed(machine, 10.0, 0.22, 0.126)
    assert state == EmotionStateMachine.TIRED
    assert machine.tired_seconds >= config.TIRED_DURATION


@test_case
def test_blink_does_not_trigger_tired():
    # 输入：无
    # 输出：无；规律眨眼（短暂闭眼后睁眼）不会累计成疲劳，也不会被清零
    machine = EmotionStateMachine()
    now = 0.0
    state = machine.state
    for _ in range(40):
        state, now = feed(machine, 0.2, 0.15, 0.126, start=now)
        state, now = feed(machine, 1.5, 0.46, 0.126, start=now)
    assert state != EmotionStateMachine.TIRED
    assert machine.tired_seconds < config.TIRED_DURATION * 0.5


@test_case
def test_brief_eye_open_does_not_reset_progress():
    # 输入：无
    # 输出：无；累计过程中短暂睁眼只小幅回退，仍能继续累计并触发
    machine = EmotionStateMachine()
    now = 0.0
    _, now = feed(machine, 6.0, 0.22, 0.126, start=now)
    _, now = feed(machine, 0.2, 0.46, 0.126, start=now)
    state, _ = feed(machine, 3.0, 0.22, 0.126, start=now)
    assert state == EmotionStateMachine.TIRED


@test_case
def test_relaxed_brow_never_triggers_anxious():
    # 输入：无
    # 输出：无；眉间距保持舒展参考值时不会误判为焦虑
    machine = EmotionStateMachine()
    state, _ = feed(machine, 30.0, 0.46, 0.126)
    assert state == EmotionStateMachine.NORMAL
    assert machine.anxious_seconds == 0.0


@test_case
def test_sustained_furrow_triggers_anxious():
    # 输入：无
    # 输出：无；眉间距相对参考值回落 5% 并累计 5 秒后进入 ANXIOUS
    machine = EmotionStateMachine()
    now = 0.0
    _, now = feed(machine, 2.0, 0.46, 0.126, start=now)
    assert machine.brow_reference == 0.126
    state, _ = feed(machine, 6.0, 0.46, 0.117, start=now)
    assert state == EmotionStateMachine.ANXIOUS
    assert machine.anxious_seconds >= config.ANXIOUS_DURATION


@test_case
def test_brief_furrow_does_not_trigger_anxious():
    # 输入：无
    # 输出：无；短暂皱眉后恢复舒展，累计值衰减清零，不误报
    machine = EmotionStateMachine()
    now = 0.0
    _, now = feed(machine, 2.0, 0.46, 0.126, start=now)
    _, now = feed(machine, 2.0, 0.46, 0.117, start=now)
    state, _ = feed(machine, 10.0, 0.46, 0.126, start=now)
    assert state == EmotionStateMachine.NORMAL
    assert machine.anxious_seconds == 0.0


@test_case
def test_tired_takes_priority_over_anxious():
    # 输入：无
    # 输出：无；两者同时满足时优先提示疲劳
    machine = EmotionStateMachine()
    now = 0.0
    _, now = feed(machine, 2.0, 0.46, 0.20, start=now)
    state, _ = feed(machine, 9.0, 0.22, 0.13, start=now)
    assert state == EmotionStateMachine.TIRED


@test_case
def test_time_gap_is_clamped():
    # 输入：无
    # 输出：无；长时间未更新（如人脸丢失）后恢复，单次最多累计 1 秒
    machine = EmotionStateMachine()
    machine.update(0.46, 0.126, 0.0)
    state = machine.update(0.22, 0.126, 1000.0)
    assert state == EmotionStateMachine.NORMAL
    assert machine.tired_seconds <= 1.0


@test_case
def test_reset_clears_accumulation():
    # 输入：无
    # 输出：无；reset 后累计值与皱眉参考全部清空
    machine = EmotionStateMachine()
    feed(machine, 4.0, 0.22, 0.126)
    machine.reset()
    assert machine.state == EmotionStateMachine.NORMAL
    assert machine.tired_seconds == 0.0
    assert machine.anxious_seconds == 0.0
    assert machine.brow_reference is None
    state, _ = feed(machine, 4.0, 0.22, 0.126)
    assert state == EmotionStateMachine.NORMAL


@test_case
def test_emotion_configuration_is_reasonable():
    # 输入：无
    # 输出：无；阈值处于实测有效区间，时长与衰减比例为正且合理
    assert 0 < config.EAR_THRESHOLD < 0.4
    assert 0 < config.BROW_DROP_RATIO < 1
    assert config.TIRED_DURATION > 0
    assert config.ANXIOUS_DURATION > 0
    assert 0 < config.EMOTION_DECAY_RATIO <= 1


def main():
    # 输入：无
    # 输出：退出码；0 表示全部通过，1 表示存在失败用例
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
