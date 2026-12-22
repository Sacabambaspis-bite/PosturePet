import os
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

# 直接运行本脚本时，把项目根目录加入模块搜索路径
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# 本用例只验证纯逻辑与关键点校验，无需显示器与摄像头
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import utils.config as config
from core.pose_detector import PoseDetector, is_frame_valid
from core.posture_state import (
    PostureInputGate,
    PostureStateMachine,
    hunchback_index,
)

TESTS = []

# MediaPipe PoseLandmark 索引
LEFT_EAR, RIGHT_EAR = 7, 8
LEFT_SHOULDER, RIGHT_SHOULDER = 11, 12
LEFT_HIP, RIGHT_HIP = 23, 24

# 一组几何正常、可见度良好的关键点
VALID_LANDMARKS = {
    LEFT_EAR: (0.45, 0.30, 0.9),
    LEFT_SHOULDER: (0.30, 0.50, 0.9),
    RIGHT_SHOULDER: (0.70, 0.50, 0.9),
    LEFT_HIP: (0.35, 0.80, 0.9),
    RIGHT_HIP: (0.65, 0.80, 0.9),
}

_DETECTOR = None


def test_case(func):
    # 输入：测试函数 func
    # 输出：原样返回 func，同时登记到测试列表
    TESTS.append(func)
    return func


def frame_with_texture():
    # 输入：无
    # 输出：带纹理的 BGR 帧，保证先通过画面有效性校验
    return np.random.default_rng(0).integers(0, 256, (240, 320, 3), dtype=np.uint8)


def shared_detector():
    # 输入：无
    # 输出：复用同一个检测器实例（只加载一次模型），并清空平滑历史
    global _DETECTOR
    if _DETECTOR is None:
        _DETECTOR = PoseDetector()
    _DETECTOR.head_forward_smoother.reset()
    _DETECTOR.spine_angle_smoother.reset()
    _DETECTOR._lost_frames = 0
    return _DETECTOR


def fake_pose(overrides, detected=True):
    # 输入：关键点覆盖表 overrides、是否模拟检出人体 detected
    # 输出：与 MediaPipe 结果同结构的对象
    if not detected:
        return SimpleNamespace(pose_landmarks=None)
    points = [SimpleNamespace(x=0.5, y=0.5, z=0.0, visibility=0.9) for _ in range(33)]
    for index, values in overrides.items():
        points[index] = SimpleNamespace(
            x=values[0], y=values[1], z=0.0, visibility=values[2]
        )
    return SimpleNamespace(pose_landmarks=SimpleNamespace(landmark=points))


def detect(overrides=None, detected=True):
    # 输入：关键点覆盖表、是否模拟检出人体
    # 输出：检测结果字典
    detector = shared_detector()
    detector.pose.process = lambda _rgb: fake_pose(overrides or {}, detected)
    return detector.process_frame(frame_with_texture())


@test_case
def test_frame_validity_rejects_dark_and_flat_frames():
    # 输入：无
    # 输出：无；纯黑与纯灰画面被判为无效，带纹理画面有效
    black = np.zeros((240, 320, 3), dtype=np.uint8)
    gray = np.full((240, 320, 3), 127, dtype=np.uint8)
    assert is_frame_valid(black) == (False, "画面过暗")
    assert is_frame_valid(gray) == (False, "画面无有效纹理")
    assert is_frame_valid(frame_with_texture()) == (True, None)


@test_case
def test_invalid_frame_returns_none_metrics():
    # 输入：无
    # 输出：无；摄像头遮挡时数值为 None，不再用 0 冒充真实测量值
    result = PoseDetector().process_frame(
        np.zeros((240, 320, 3), dtype=np.uint8)
    )
    assert result["valid"] is False
    assert result["detected"] is False
    assert result["head_forward"] is None
    assert result["spine_angle"] is None
    assert result["reason"] == "画面过暗"


@test_case
def test_no_person_returns_invalid_result():
    # 输入：无
    # 输出：无；未检测到人体时标记无效并给出原因
    result = detect(detected=False)
    assert result["valid"] is False
    assert result["detected"] is False
    assert result["head_forward"] is None
    assert result["reason"] == "未检测到人体"


@test_case
def test_low_visibility_landmarks_rejected():
    # 输入：无
    # 输出：无；耳部 / 肩部可见度不足时整帧无效，避免用不可信关键点做判定
    landmarks = dict(VALID_LANDMARKS)
    landmarks[LEFT_EAR] = (0.10, 0.30, 0.2)
    result = detect(landmarks)
    assert result["valid"] is False
    assert result["reason"] == "关键点可见度不足"


@test_case
def test_out_of_frame_landmarks_rejected():
    # 输入：无
    # 输出：无；头部 / 肩部关键点明显超出画面时整帧无效
    landmarks = dict(VALID_LANDMARKS)
    landmarks[LEFT_EAR] = (1.40, 0.30, 0.9)
    result = detect(landmarks)
    assert result["valid"] is False
    assert result["reason"] == "关键点超出画面"


@test_case
def test_extrapolated_hips_accepted_for_upper_body_framing():
    # 输入：无
    # 输出：无；桌面摄像头只拍到上半身时，髋部合理外推不再导致整帧失效
    landmarks = dict(VALID_LANDMARKS)
    landmarks[LEFT_HIP] = (0.36, 1.30, 0.55)
    landmarks[RIGHT_HIP] = (0.64, 1.32, 0.55)
    result = detect(landmarks)
    assert result["valid"] is True
    assert result["head_forward"] is not None
    assert result["spine_angle"] is not None

    # 髋部可见度偏低但坐标仍在允许范围：同样保留本帧，保证姿势识别可用
    landmarks[LEFT_HIP] = (0.36, 1.20, 0.20)
    landmarks[RIGHT_HIP] = (0.64, 1.22, 0.20)
    assert detect(landmarks)["valid"] is True

    # 髋部被外推到极端位置时仍需拦截
    landmarks[RIGHT_HIP] = (0.64, 2.10, 0.20)
    assert detect(landmarks)["reason"] == "关键点超出画面"


@test_case
def test_degenerate_geometry_rejected():
    # 输入：无
    # 输出：无；肩宽为 0 或肩髋同高时不再算出 0 / 90° 伪姿态
    overlapped = dict(VALID_LANDMARKS)
    overlapped[RIGHT_SHOULDER] = (0.30, 0.50, 0.9)
    assert detect(overlapped)["reason"] == "肩部关键点过于集中"

    same_height = dict(VALID_LANDMARKS)
    same_height[LEFT_HIP] = (0.35, 0.50, 0.9)
    same_height[RIGHT_HIP] = (0.65, 0.50, 0.9)
    assert detect(same_height)["reason"] == "肩髋纵向跨度不足"


@test_case
def test_valid_landmarks_produce_metrics():
    # 输入：无
    # 输出：无；几何正常的有效帧仍能输出头部前伸比例与脊柱角
    result = detect(VALID_LANDMARKS)
    assert result["valid"] is True
    assert result["detected"] is True
    assert abs(result["head_forward"] - 0.375) < 1e-6
    assert abs(result["spine_angle"]) < 1e-6


@test_case
def test_smoothing_ignores_invalid_and_resets_after_loss():
    # 输入：无
    # 输出：无；无效帧不进入平滑窗口，连续丢失后清空历史
    detector = shared_detector()
    detector.pose.process = lambda _rgb: fake_pose(VALID_LANDMARKS)
    detector.process_frame(frame_with_texture())
    assert len(detector.head_forward_smoother.values) == 1

    detector.pose.process = lambda _rgb: fake_pose({}, detected=False)
    for _ in range(config.SMOOTHING_RESET_FRAMES - 1):
        detector.process_frame(frame_with_texture())
    assert len(detector.head_forward_smoother.values) == 1
    assert len(detector.spine_angle_smoother.values) == 1

    detector.process_frame(frame_with_texture())
    assert len(detector.head_forward_smoother.values) == 0
    assert len(detector.spine_angle_smoother.values) == 0


@test_case
def test_state_machine_returns_unknown_for_invalid_input():
    # 输入：无
    # 输出：无；无效输入返回 UNKNOWN，不累计不良姿态时长，也不触发 WARNING
    machine = PostureStateMachine({"head_forward": 0.28, "spine_angle": -2.4})
    for index in range(30):
        assert machine.update(0.0, 0.0, index * 0.1, valid=False) == (
            PostureStateMachine.UNKNOWN
        )
        assert machine.bad_start_time is None
    assert machine.state == PostureStateMachine.UNKNOWN
    # 数值缺失时同样安全，不会抛异常
    assert machine.update(None, None, 5.0) == PostureStateMachine.UNKNOWN


@test_case
def test_invalid_scenarios_never_trigger_warning():
    # 输入：无
    # 输出：无；遮挡 / 离开 / 出框等无有效数据场景下状态机始终不输出 WARNING
    machine = PostureStateMachine({"head_forward": 0.28, "spine_angle": -2.4})
    gate = PostureInputGate()
    states = []
    for index in range(75):
        now = index / 15.0
        usable, _ = gate.update(False, now)
        states.append(machine.update(None, None, now, valid=usable))
    assert PostureStateMachine.WARNING not in states
    assert set(states) == {PostureStateMachine.UNKNOWN}


@test_case
def test_gate_requires_consecutive_valid_frames():
    # 输入：无
    # 输出：无；连续有效帧达到阈值后才允许参与判定，中间丢帧会重新累计
    gate = PostureInputGate(min_valid_frames=3)
    assert gate.update(True, 0.0) == (False, False)
    assert gate.update(True, 0.03) == (False, False)
    assert gate.update(True, 0.06) == (True, False)
    assert gate.update(True, 0.09) == (True, False)
    # 丢一帧后重新从零累计
    assert gate.update(False, 0.12) == (False, False)
    assert gate.update(True, 0.15) == (False, False)
    assert gate.update(True, 0.18) == (False, False)
    assert gate.update(True, 0.21) == (True, False)


@test_case
def test_gate_blocks_slouch_when_too_close():
    # 输入：无
    # 输出：无；离屏过近时优先距离提醒，姿态输入被阻断且不触发无数据超时
    gate = PostureInputGate(min_valid_frames=1)
    for index in range(30):
        usable, timed_out = gate.update(True, index * 0.1, blocked=True)
        assert usable is False
        assert timed_out is False


@test_case
def test_gate_reports_no_data_timeout_once():
    # 输入：无
    # 输出：无；连续无有效姿态超过阈值时给出一次超时信号，复位后不再重复
    gate = PostureInputGate(min_valid_frames=1, no_data_timeout=3.0)
    assert gate.update(True, 0.0) == (True, False)
    assert gate.update(False, 1.0) == (False, False)
    assert gate.update(False, 2.9) == (False, False)
    assert gate.update(False, 3.0) == (False, True)
    gate.reset()
    assert gate.update(False, 4.0) == (False, False)


@test_case
def test_valid_posture_still_warns_after_invalid_frames():
    # 输入：无
    # 输出：无；无效数据被拦截后，真实驼背仍能正常触发 WARNING
    machine = PostureStateMachine({"head_forward": 0.28, "spine_angle": 0.0})
    assert machine.update(None, None, 0.0) == PostureStateMachine.UNKNOWN
    # 头部前伸偏移 0.32，超过阈值并持续 2.5 秒后进入 WARNING
    assert machine.update(0.60, 0.0, 1.0) == PostureStateMachine.NORMAL
    assert machine.update(0.60, 0.0, 3.5) == PostureStateMachine.WARNING


@test_case
def test_hunchback_index_matches_threshold_semantics():
    # 输入：无
    # 输出：无；驼背指数以 100 为阈值线，头部与脊柱取较大偏差
    assert hunchback_index(0.0, 0.0) == 0.0
    assert hunchback_index(-0.2, -3.0) == 0.0
    assert hunchback_index(config.THRESHOLD_HEAD, 0.0) == 100.0
    assert hunchback_index(0.0, config.THRESHOLD_SPINE) == 100.0
    assert hunchback_index(config.THRESHOLD_HEAD * 2, 0.0) == 200.0
    assert hunchback_index(
        config.THRESHOLD_HEAD, config.THRESHOLD_SPINE * 1.5
    ) == 150.0
    # 无有效检测结果时不产生指数
    assert hunchback_index(None, 0.0) is None


@test_case
def test_too_close_and_log_configuration():
    # 输入：无
    # 输出：无；相对阈值倍数、兜底阈值与实时输出间隔均为有效配置
    assert config.FACE_TOO_CLOSE_RATIO > 1
    assert 0 < config.FACE_TOO_CLOSE_THRESHOLD < 1
    assert config.POSTURE_LOG_INTERVAL > 0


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
