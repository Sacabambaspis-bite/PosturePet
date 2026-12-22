import os
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path

# 直接运行本脚本时，把项目根目录加入模块搜索路径，保证能导入 core / data / ui
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# 无显示器环境下用 offscreen 平台运行
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# 注意：必须先导入 camera_thread（内部先加载 mediapipe 再加载 PyQt5）
import utils.config as config
from core.camera_thread import CameraThread
from core.posture_state import PostureStateMachine
from data.db_manager import Database

from PyQt5.QtCore import QEvent, QObject, Qt, pyqtSlot
from PyQt5.QtGui import QKeyEvent
from PyQt5.QtWidgets import QApplication, QDialogButtonBox

import ui.calibration_dialog as calibration_dialog
from ui.calibration_dialog import CALIBRATION_DURATION_MS, CalibrationDialog
from ui.main_window import MainWindow, TargetDialog

TESTS = []


def test_case(func):
    # 输入：测试函数 func
    # 输出：原样返回 func，同时登记到测试列表
    TESTS.append(func)
    return func


def new_db():
    # 输入：无
    # 输出：指向临时目录的全新数据库实例
    path = os.path.join(tempfile.mkdtemp(prefix="posture_calib_"), "test.db")
    return Database(path)


def pump_events(msec):
    # 输入：等待时长 msec（毫秒）
    # 输出：无；持续处理事件循环，让 QTimer 正常触发
    end = time.time() + msec / 1000.0
    while time.time() < end:
        QApplication.processEvents()
        time.sleep(0.02)


def valid_metrics(head, spine, face):
    # 输入：头部前伸 head、脊柱角度 spine、面部宽度占比 face
    # 输出：一份“检测到人”的指标字典
    return {
        "head_forward": head,
        "spine_angle": spine,
        "face_width": face,
        "pose_detected": True,
        "face_detected": True,
    }


@test_case
def test_database_baseline_roundtrip():
    # 输入：无
    # 输出：无；无记录返回 None，保存后可读取，重复保存覆盖而非追加
    db = new_db()
    assert db.get_baseline() is None
    assert db.save_baseline(0.31, 1.5, 0.22)
    got = db.get_baseline()
    assert got is not None
    assert abs(got["head_forward"] - 0.31) < 1e-9
    assert abs(got["spine_angle"] - 1.5) < 1e-9
    assert abs(got["face_width"] - 0.22) < 1e-9

    assert db.save_baseline(0.4, -2.0, 0.5)
    got = db.get_baseline()
    assert abs(got["head_forward"] - 0.4) < 1e-9
    assert abs(got["spine_angle"] + 2.0) < 1e-9
    rows = db.conn.execute("SELECT COUNT(*) FROM user_baseline").fetchone()[0]
    assert rows == 1, rows


@test_case
def test_state_machine_uses_calibrated_baseline():
    # 输入：无
    # 输出：无；偏差按传入基线计算，基线放大后同样姿态不再报警
    machine = PostureStateMachine({"head_forward": 0.60, "spine_angle": 3.0})
    # 原始 0.62 相对基线仅 +0.02（小于 0.05 阈值），持续 3 秒也不警告
    for t in (0.0, 1.0, 2.0, 3.0):
        assert machine.update(0.62, 3.1, t) == PostureStateMachine.NORMAL
    # 原始 0.70 相对基线 +0.10，超过阈值并持续 2 秒后进入 WARNING
    assert machine.update(0.70, 3.1, 4.0) == PostureStateMachine.NORMAL
    assert machine.update(0.70, 3.1, 6.1) == PostureStateMachine.WARNING


@test_case
def test_state_machine_per_call_baseline():
    # 输入：无
    # 输出：无；update 显式传入基线时按该基线计算，不影响机器自身基线
    machine = PostureStateMachine()
    baseline = {"head_forward": 0.50, "spine_angle": 0.0, "face_width": 0.2}
    assert machine.update(0.52, 0.0, 0.0, baseline) == PostureStateMachine.NORMAL
    assert machine.update(0.52, 0.0, 2.5, baseline) == PostureStateMachine.NORMAL
    assert machine.baseline["head_forward"] == config.DEFAULT_BASELINE["head_forward"]


@test_case
def test_calibration_dialog_collects_and_saves_baseline():
    # 输入：无
    # 输出：无；连续有效指标满 3 秒后求均值写入数据库并发出完成信号
    db = new_db()
    dialog = CalibrationDialog(db)
    finished = []
    dialog.calibration_finished.connect(finished.append)
    dialog.start()

    start = time.time()
    # 以 50ms 间隔持续喂入恒定的有效指标，模拟跨线程实时数据
    while time.time() - start < (CALIBRATION_DURATION_MS + 600) / 1000.0:
        dialog.handle_metrics(valid_metrics(0.33, 1.25, 0.24))
        QApplication.processEvents()
        time.sleep(0.05)
        if finished:
            break

    assert finished, "校准应在 3 秒后完成"
    data = finished[0]
    assert abs(data["head_forward"] - 0.33) < 1e-6
    assert abs(data["spine_angle"] - 1.25) < 1e-6
    assert abs(data["face_width"] - 0.24) < 1e-6
    saved = db.get_baseline()
    assert saved is not None
    assert abs(saved["head_forward"] - 0.33) < 1e-6
    assert abs(saved["spine_angle"] - 1.25) < 1e-6
    assert abs(saved["face_width"] - 0.24) < 1e-6
    assert not dialog._active


@test_case
def test_calibration_pauses_without_person():
    # 输入：无
    # 输出：无；未检测到人时倒计时不推进、不采集样本，并给出提示
    db = new_db()
    dialog = CalibrationDialog(db)
    dialog.start()
    dialog.handle_metrics(
        {
            "head_forward": 0.0,
            "spine_angle": 0.0,
            "face_width": 0.0,
            "pose_detected": False,
            "face_detected": False,
        }
    )
    pump_events(700)
    assert dialog._active
    assert dialog._remaining_ms == CALIBRATION_DURATION_MS
    assert dialog._sample_count == 0
    assert "未检测到人" in dialog.status_label.text()
    dialog.reject()

    # 有有效数据后又离开画面：超过防抖窗口后倒计时停止推进
    dialog2 = CalibrationDialog(db)
    dialog2.start()
    dialog2.handle_metrics(valid_metrics(0.3, 1.0, 0.2))
    dialog2._last_valid_time = time.monotonic() - 1.0
    remaining_before = dialog2._remaining_ms
    pump_events(500)
    assert dialog2._active
    assert dialog2._remaining_ms == remaining_before, (
        remaining_before,
        dialog2._remaining_ms,
    )
    dialog2.reject()


@test_case
def test_calibration_reports_pose_reason_when_face_visible():
    # 输入：无
    # 输出：无；人脸正常但上半身未识别时，提示不再误报"未检测到人脸"
    db = new_db()
    dialog = CalibrationDialog(db)
    dialog.start()
    dialog.handle_metrics(
        {
            "head_forward": None,
            "spine_angle": None,
            "face_width": 0.22,
            "pose_detected": False,
            "pose_reason": "关键点超出画面",
            "face_detected": True,
        }
    )
    assert "未检测到上半身" in dialog.status_label.text()
    assert "关键点超出画面" in dialog.status_label.text()
    assert dialog._sample_count == 0
    dialog.reject()


class MetricsReceiver(QObject):
    """主线程接收者：模拟校准向导的槽，记录收到的数据与执行线程。"""

    def __init__(self):
        super().__init__()
        self.data = []
        self.in_main_thread = []

    @pyqtSlot(dict)
    def on_metrics(self, data):
        # 输入：跨线程信号携带的指标字典
        # 输出：无；记录数据以及是否在 UI 主线程执行
        self.data.append(data)
        self.in_main_thread.append(threading.current_thread() is threading.main_thread())


@test_case
def test_metrics_ready_cross_thread_delivery():
    # 输入：无
    # 输出：无；从子线程发射 metrics_ready，主线程槽能完整收到且不丢数据
    thread = CameraThread()
    receiver = MetricsReceiver()
    thread.metrics_ready.connect(receiver.on_metrics)
    payload = valid_metrics(0.28, 0.5, 0.21)

    def emit_from_worker():
        thread.metrics_ready.emit(dict(payload))

    worker = threading.Thread(target=emit_from_worker)
    worker.start()
    worker.join()

    deadline = time.time() + 2.0
    while time.time() < deadline and not receiver.data:
        QApplication.processEvents()
        time.sleep(0.01)

    assert len(receiver.data) == 1, receiver.data
    assert receiver.data[0] == payload
    assert receiver.in_main_thread == [True], "跨线程信号应在 UI 主线程执行槽"
    thread.set_baseline({"head_forward": 0.41, "spine_angle": 2.0, "face_width": 0.3})
    assert abs(thread._baseline["head_forward"] - 0.41) < 1e-9


@test_case
def test_main_window_recalibration_button():
    # 输入：无
    # 输出：无；设置区「重新校准」按钮点击后发出 recalibration_requested 信号
    db = new_db()
    window = MainWindow(db, font_family="Microsoft YaHei")
    fired = []
    window.recalibration_requested.connect(lambda: fired.append(1))
    assert window.recalibrate_button.text() == "重新校准"
    window.recalibrate_button.click()
    assert fired == [1], fired
    window.allow_close = True
    window.close()


@contextmanager
def fast_calibration(duration_ms=400, tick_ms=40):
    # 输入：临时缩短的采集总时长 duration_ms、定时器步进 tick_ms
    # 输出：上下文管理器；用例结束后恢复模块常量，避免影响其他用例
    old_duration = calibration_dialog.CALIBRATION_DURATION_MS
    old_tick = calibration_dialog.CALIBRATION_TICK_MS
    calibration_dialog.CALIBRATION_DURATION_MS = duration_ms
    calibration_dialog.CALIBRATION_TICK_MS = tick_ms
    try:
        yield
    finally:
        calibration_dialog.CALIBRATION_DURATION_MS = old_duration
        calibration_dialog.CALIBRATION_TICK_MS = old_tick


def run_until_finished(dialog, feed_fn, timeout=3.0, interval=0.02):
    # 输入：校准弹窗 dialog、每帧指标生成函数 feed_fn、超时与喂帧间隔
    # 输出：calibration_finished 收到的数据列表（空表示未完成）
    finished = []
    dialog.calibration_finished.connect(finished.append)
    dialog.start()
    start = time.time()
    while not finished and time.time() - start < timeout:
        if feed_fn is not None:
            dialog.handle_metrics(feed_fn())
        QApplication.processEvents()
        time.sleep(interval)
    return finished


@test_case
def test_dialog_start_resets_progress_and_count():
    # 输入：无
    # 输出：无；取消后再次 start 会重置进度、倒计时与样本计数
    db = new_db()
    dialog = CalibrationDialog(db)
    dialog.start()
    initial_remaining = dialog._remaining_ms
    dialog.handle_metrics(valid_metrics(0.3, 1.0, 0.2))
    pump_events(250)
    assert dialog.progress_bar.value() > 0
    assert dialog._sample_count > 0

    dialog.reject()
    assert not dialog._timer.isActive()
    assert not dialog._active

    dialog.start()
    assert dialog._active
    assert dialog._remaining_ms == initial_remaining
    assert dialog.progress_bar.value() == 0
    assert dialog.countdown_label.text() == "3"
    assert dialog._sample_count == 0
    dialog.reject()


@test_case
def test_dialog_ignores_invalid_frames_in_average():
    # 输入：无
    # 输出：无；未检测到人或面部宽度为 0 的帧不计入均值，完成后进度满格且计时器停止
    db = new_db()
    counter = {"index": 0}

    def feed():
        counter["index"] += 1
        if counter["index"] % 3 == 0:
            # 干扰帧：数值异常但无人脸，必须被完全忽略
            return {
                "head_forward": 9.9,
                "spine_angle": 99.0,
                "face_width": 0.0,
                "pose_detected": True,
                "face_detected": False,
            }
        return valid_metrics(0.30, 1.0, 0.20)

    with fast_calibration():
        dialog = CalibrationDialog(db)
        finished = run_until_finished(dialog, feed)
        assert finished, "校准应完成"
        data = finished[0]
        assert abs(data["head_forward"] - 0.30) < 1e-6, data
        assert abs(data["spine_angle"] - 1.0) < 1e-6, data
        assert abs(data["face_width"] - 0.20) < 1e-6, data
        assert dialog.progress_bar.value() == 100
        assert dialog.countdown_label.text() == "完成"
        assert not dialog._timer.isActive()
        # 完成后继续喂数据不得重复发出完成信号
        pump_events(200)
        assert len(finished) == 1, finished


@test_case
def test_dialog_cancel_does_not_save_or_emit():
    # 输入：无
    # 输出：无；取消校准不写库、不发完成信号、停止计时
    db = new_db()
    dialog = CalibrationDialog(db)
    finished = []
    dialog.calibration_finished.connect(finished.append)
    dialog.start()
    dialog.handle_metrics(valid_metrics(0.3, 1.0, 0.2))
    pump_events(200)
    dialog.reject()
    assert not dialog._active
    assert not dialog._timer.isActive()
    assert finished == []
    assert db.get_baseline() is None


@test_case
def test_dialog_pauses_then_resumes_after_person_returns():
    # 输入：无
    # 输出：无；人离开时倒计时暂停，回来后继续计时直至完成
    db = new_db()
    with fast_calibration(duration_ms=600, tick_ms=40):
        dialog = CalibrationDialog(db)
        events = []
        dialog.calibration_finished.connect(events.append)
        dialog.start()
        for _ in range(4):
            dialog.handle_metrics(valid_metrics(0.3, 1.0, 0.2))
            QApplication.processEvents()
            time.sleep(0.02)
        assert dialog.progress_bar.value() > 0
        before = dialog._remaining_ms

        # 模拟离开画面：最近有效数据超时
        dialog._last_valid_time = time.monotonic() - 1.0
        pump_events(200)
        assert dialog._active
        assert dialog._remaining_ms == before, (before, dialog._remaining_ms)

        # 回到画面后继续采集直至完成
        start = time.time()
        while not events and time.time() - start < 3.0:
            dialog.handle_metrics(valid_metrics(0.3, 1.0, 0.2))
            QApplication.processEvents()
            time.sleep(0.02)
        assert events, "恢复后人脸稳定应能完成校准"
        assert db.get_baseline() is not None


@test_case
def test_is_valid_requires_pose_and_face():
    # 输入：无
    # 输出：无；必须同时检测到人体与有效人脸才算有效样本
    is_valid = CalibrationDialog._is_valid
    assert is_valid(valid_metrics(0.3, 1.0, 0.2))
    assert not is_valid(
        {
            "head_forward": 0.3,
            "spine_angle": 1.0,
            "face_width": 0.0,
            "pose_detected": True,
            "face_detected": False,
        }
    )
    assert not is_valid(
        {
            "head_forward": 0.3,
            "spine_angle": 1.0,
            "face_width": 0.2,
            "pose_detected": False,
            "face_detected": True,
        }
    )
    assert not is_valid({})
    assert not is_valid(None)


@test_case
def test_state_machine_set_baseline_resets_warning():
    # 输入：无
    # 输出：无；应用新基线后历史累计清零，警告状态回到 NORMAL
    machine = PostureStateMachine({"head_forward": 0.30, "spine_angle": 0.0})
    machine.update(0.40, 0.0, 0.0)
    assert machine.update(0.40, 0.0, 2.5) == PostureStateMachine.WARNING
    machine.set_baseline({"head_forward": 0.50, "spine_angle": 3.0})
    assert machine.state == PostureStateMachine.NORMAL
    assert machine.bad_start_time is None
    assert machine.baseline["head_forward"] == 0.50
    # 新基线下同样姿态不再报警
    assert machine.update(0.52, 3.1, 3.0, machine.baseline) == PostureStateMachine.NORMAL


@test_case
def test_camera_set_baseline_normalizes():
    # 输入：无
    # 输出：无；基线缺失字段补默认值，未知字段忽略，传 None 回到默认基线
    thread = CameraThread()
    thread.set_baseline({"head_forward": 0.5, "spine_angle": None, "extra": 123})
    assert abs(thread._baseline["head_forward"] - 0.5) < 1e-9
    assert thread._baseline["spine_angle"] == config.DEFAULT_BASELINE["spine_angle"]
    assert thread._baseline["face_width"] == config.DEFAULT_BASELINE["face_width"]
    assert "extra" not in thread._baseline
    thread.set_baseline(None)
    assert thread._baseline == config.DEFAULT_BASELINE


@test_case
def test_dialog_enter_does_not_cancel():
    # 输入：无
    # 输出：无；校准过程中按回车不会误触「取消」，Esc 才可退出
    db = new_db()
    dialog = CalibrationDialog(db)
    dialog.start()
    dialog.show()
    QApplication.processEvents()
    dialog.cancel_button.setFocus()
    dialog.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Return, Qt.NoModifier))
    QApplication.processEvents()
    assert dialog._active, "回车不应取消校准"
    assert dialog.isVisible()
    assert not dialog.cancel_button.autoDefault()
    assert not dialog.cancel_button.isDefault()
    dialog.reject()


@test_case
def test_dialog_shows_completion_before_close():
    # 输入：无
    # 输出：无；完成后先展示「完成 / 100%」，约 0.5 秒后自动关闭
    db = new_db()
    with fast_calibration(duration_ms=300, tick_ms=30):
        dialog = CalibrationDialog(db)
        finished = []
        dialog.calibration_finished.connect(finished.append)
        dialog.start()
        dialog.show()
        start = time.time()
        while not finished and time.time() - start < 3.0:
            dialog.handle_metrics(valid_metrics(0.3, 1.0, 0.2))
            QApplication.processEvents()
            time.sleep(0.02)
        assert finished, "校准应完成"
        assert dialog.countdown_label.text() == "完成"
        assert dialog.progress_bar.value() == 100
        assert dialog.isVisible(), "完成后应先展示结果再关闭"
        pump_events(700)
        assert not dialog.isVisible(), "完成提示展示后应自动关闭"


@test_case
def test_open_main_window_resets_to_main_page():
    # 输入：无
    # 输出：无；从日志页隐藏后，经桌宠入口打开应回到番茄钟主页
    db = new_db()
    window = MainWindow(db, font_family="Microsoft YaHei")
    window.show()
    window.show_log_page()
    assert window.stack.currentIndex() == 1
    window.hide()
    # 与 main.py 中 show_main_window() 行为一致：先回主页再显示
    window.show_main_page()
    window.show()
    QApplication.processEvents()
    assert window.stack.currentIndex() == 0
    assert window.isVisible()
    window.allow_close = True
    window.close()


@test_case
def test_breaking_state_exposes_skip_break():
    # 输入：无
    # 输出：无；休息阶段「提前结束」变为可点击的「跳过休息」并发出请求
    db = new_db()
    window = MainWindow(db, font_family="Microsoft YaHei")
    fired = []
    window.break_skip_requested.connect(lambda: fired.append(1))

    window.handle_state_change("BREAKING")
    assert window.end_button.text() == "跳过休息"
    assert window.end_button.isEnabled()
    assert not window.start_button.isEnabled()
    window.end_button.click()
    assert fired == [1], fired

    window.handle_state_change("IDLE")
    assert window.end_button.text() == "提前结束"
    assert not window.end_button.isEnabled()
    window.allow_close = True
    window.close()


@test_case
def test_dialog_uses_compact_typography():
    # 输入：无
    # 输出：无；子对话框收敛为 18px 字号，取消按钮使用次要样式
    db = new_db()
    window = MainWindow(db, font_family="Microsoft YaHei")
    window.show()
    dialog = TargetDialog("写周报", 25, window)
    dialog.show()
    QApplication.processEvents()
    assert dialog.font().pixelSize() == 18, dialog.font().pixelSize()

    box = dialog.findChild(QDialogButtonBox)
    assert box is not None
    assert box.button(QDialogButtonBox.Cancel).objectName() == "ghostButton"
    assert box.button(QDialogButtonBox.Ok).objectName() != "ghostButton"
    # 主界面样式不受影响
    assert window.time_label.font().pixelSize() == 90
    dialog.close()
    window.allow_close = True
    window.close()


@test_case
def test_keyboard_focus_is_visible():
    # 输入：无
    # 输出：无；关键控件可获取键盘焦点，且样式表包含焦点可视规则
    db = new_db()
    window = MainWindow(db, font_family="Microsoft YaHei")
    window.show()
    QApplication.processEvents()

    assert window.start_button.focusPolicy() != Qt.NoFocus
    window.start_button.setFocus()
    assert window.focusWidget() is window.start_button

    sheet = window.styleSheet()
    assert "QPushButton:focus" in sheet
    assert "QSlider:focus::groove:horizontal" in sheet
    assert "QCheckBox:focus" in sheet
    window.allow_close = True
    window.close()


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
