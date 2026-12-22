import sys
import time

# 注意：必须先导入 camera_thread（内部先加载 mediapipe，再加载 PyQt5）。
# 本环境下若 PyQt5 先被导入，mediapipe 会报 DLL 加载失败。
from core.camera_thread import CameraThread
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import (
    QApplication,
    QMenu,
    QMessageBox,
    QSystemTrayIcon,
)

import utils.config as config
from core.pomodoro import Pomodoro
from data.db_manager import Database
from ui.calibration_dialog import CalibrationDialog
from ui.font_setup import load_application_font
from ui.main_window import MainWindow
from ui.pet_widget import PetWidget
from utils.media import MediaManager

# 桌宠距离屏幕边缘的留白（像素）
SCREEN_MARGIN = 30


def build_comment(warning_count, care_count=0):
    # 输入：本次专注的警告次数 warning_count、情绪关怀次数 care_count
    # 输出：根据次数生成的人性化评语
    if warning_count == 0:
        comment = "坐姿保持良好，太棒了，继续加油！"
    elif warning_count <= 3:
        comment = "坐姿基本端正，偶尔需要注意一下哦。"
    else:
        comment = "坐姿有待提高，长期这样颈椎会抗议的，挺直腰板吧！"
    if care_count > 0:
        comment += f"期间提醒了 {care_count} 次注意休息。"
    return comment


def enable_high_dpi():
    # 输入：无
    # 输出：无；保留高分屏位图，关闭自动逻辑缩放以维持旧版窗口物理尺寸
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, False)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    try:
        # Qt 5.14+：允许 125% / 150% 等非整数缩放，避免被取整导致布局偏差
        QApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )
    except AttributeError:
        # 旧版本 Qt 没有该策略，忽略即可
        pass


def main():
    # 输入：无
    # 输出：无，运行 Qt 事件循环直到退出
    # 高 DPI 相关属性必须早于 QApplication 实例化
    enable_high_dpi()
    app = QApplication(sys.argv)
    # 关闭主窗口只隐藏，靠托盘菜单真正结束程序
    app.setQuitOnLastWindowClosed(False)
    # 全局字体：加载本地字体文件，失败自动回退系统字体
    font_family = load_application_font(app)

    db = Database()
    pomodoro = Pomodoro()
    camera_thread = CameraThread()
    # 校准基线：数据库有记录则直接应用；无记录时暂用默认值并强制首启校准
    baseline = db.get_baseline()
    camera_thread.set_baseline(baseline or config.DEFAULT_BASELINE)
    main_window = MainWindow(db, font_family=font_family)
    pet = PetWidget()
    media = MediaManager()
    media.set_volume(config.VOLUME)

    pet.show()
    screen = app.primaryScreen().availableGeometry()
    pet.move(
        screen.right() - pet.width() - SCREEN_MARGIN,
        screen.bottom() - pet.height() - SCREEN_MARGIN,
    )
    pet.set_scale_percent(config.PET_SCALE)

    # 当前专注会话：id、开始时间、警告次数、情绪关怀次数、目标文案
    session = {
        "id": None,
        "start_time": None,
        "warning_count": 0,
        "care_count": 0,
        "target": main_window.target_text,
    }

    def apply_baseline(baseline_data):
        # 输入：校准向导产出的基线 dict（head_forward / spine_angle / face_width）
        # 输出：无；更新检测线程基线，下一帧生效
        camera_thread.set_baseline(baseline_data)
        print(
            f"[校准] 已应用新基线：head={baseline_data['head_forward']:.3f}, "
            f"spine={baseline_data['spine_angle']:.2f}, "
            f"face={baseline_data['face_width']:.3f}"
        )

    def open_calibration(first_run=False):
        # 输入：是否首次启动强制校准 first_run
        # 输出：无；弹出模态校准向导，采集期间摄像头线程继续实时上报指标
        # 校准必须有人脸数据，若坐姿识别被关闭则先自动开启
        if not main_window.posture_checkbox.isChecked():
            main_window.posture_checkbox.setChecked(True)
        dialog = CalibrationDialog(db, main_window)
        # 跨线程信号默认队列连接：handle_metrics 在 UI 主线程执行，
        # 累加操作与摄像头线程解耦，无需额外加锁
        camera_thread.metrics_ready.connect(dialog.handle_metrics)
        dialog.calibration_finished.connect(apply_baseline)
        # 校准期间冻结状态判定：旧基线可能与当前穿着/角度不符，
        # 避免弹窗背后误报警告、播放音效或暂停番茄钟
        camera_thread.set_calibrating(True)
        try:
            dialog.start()
            dialog.exec_()
        finally:
            camera_thread.set_calibrating(False)
            camera_thread.metrics_ready.disconnect(dialog.handle_metrics)
            dialog.deleteLater()
        if first_run and db.get_baseline() is None:
            print("[校准] 首次启动未完成校准，暂用默认基线，下次启动会再次提示")

    def begin_session():
        # 输入：无
        # 输出：无，新建数据库会话并重置本次统计
        session["id"] = db.start_session()
        session["start_time"] = time.time()
        session["warning_count"] = 0
        session["care_count"] = 0
        session["target"] = main_window.target_text

    def finalize_session(show_log=False, notify=True):
        # 输入：是否跳到日志页 show_log、是否弹气泡 notify
        # 输出：无，结算时长并把本次总结写入数据库
        if session["id"] is None or session["start_time"] is None:
            return
        end_time = time.time()
        duration = max((end_time - session["start_time"]) / 60, 0)
        db.end_session(session["id"], round(duration, 2))
        comment = build_comment(session["warning_count"], session["care_count"])
        db.save_focus_record(
            session["id"],
            session["start_time"],
            end_time,
            session["target"],
            session["warning_count"],
            session["care_count"],
            comment,
        )
        session["id"] = None
        session["start_time"] = None
        main_window.refresh_log()
        if show_log:
            main_window.show_log_page()
        if notify:
            pet.show_bubble(comment)

    def toggle_focus():
        # 开始 / 暂停 / 恢复 三态切换
        if pomodoro.is_focusing:
            if pomodoro.timer.isActive():
                pomodoro.pause()
                main_window.set_start_text("继续")
            else:
                pomodoro.resume()
                main_window.set_start_text("暂停")
        else:
            begin_session()
            pomodoro.start_focus()

    def on_focus_started():
        # 输入：无
        # 输出：无；计时启动瞬间同步播放 start 动效与音效，任一失败不影响另一项
        try:
            pet.show_start()
        except Exception as exc:
            print(f"[启动] 动效播放失败：{exc}")
        try:
            media.play_start()
        except Exception as exc:
            print(f"[启动] 音效播放失败：{exc}")

    def on_state_changed(state):
        # 输入：番茄钟状态 state
        # 输出：无；专注自然结束时结算并播放完成动图/视频
        # 同步计时状态到桌宠：计时中点击不切换 idle，待机时允许点击切换
        pet.set_timing_active(state in (Pomodoro.FOCUSING, Pomodoro.BREAKING))
        main_window.handle_state_change(state)
        if state == "BREAKING":
            finalize_session()
            # 正常完成：第一段动图 + finished.mp4，视频过半后切第二段动图
            pet.start_task_completed()
            if not media.play_completion(pet):
                pet.clear_override()

    def on_early_end():
        # 输入：无
        # 输出：无，提前结束：停止计时、结算并切到总结页
        pomodoro.reset()
        finalize_session(show_log=True)
        # 提前完成：仅展示 earlier.gif，不播放任何音效
        media.stop_completion()
        pet.show_earlier()

    def on_user_away():
        # 输入：无
        # 输出：无；用户离开时自动暂停专注计时并弹气泡提示
        # 仅专注计时真正运行中响应，待机 / 休息 / 已暂停时静默，避免提示与实际不符
        if not pomodoro.is_focusing or not pomodoro.timer.isActive():
            return
        pomodoro.pause()
        main_window.set_start_text("继续")
        pet.show_bubble("看不到你啦，已为你自动暂停计时。")
        print("[番茄钟] 检测到用户离开，已自动暂停计时")

    def on_user_return():
        # 输入：无
        # 输出：无；仅提示用户已回归，不自动恢复计时，必须由用户手动点击「继续」
        if not pomodoro.is_focusing or pomodoro.timer.isActive():
            return
        pet.show_bubble("欢迎回来，别忘了点击「继续」恢复计时~")

    def on_status_changed(state):
        # 输入：姿态/距离状态 state
        # 输出：无；更新桌宠，并在状态刚切换时弹出对应气泡与音效
        pet.set_state(state)
        # 交给番茄钟判断是否需要暂停；True 表示本次警告确实暂停了正在运行的计时
        paused = pomodoro.handle_posture_warning(state)
        # status_changed 只在切换瞬间发出，这里不会每帧重复弹气泡/音效
        if state == "WARNING":
            text = "坐直一点哦，要驼背啦！"
            if paused:
                # 明确提示番茄钟已被暂停，避免用户不知情而忘记手动继续计时
                text += "\n番茄钟已暂停，记得点击「继续」恢复计时哦！"
            pet.show_bubble(text)
            media.play_sfx("warning")
        elif state == "TOO_CLOSE":
            pet.show_bubble("离屏幕太近啦，退后一点！")
            media.play_sfx("warning")
        if state == "WARNING" and pomodoro.is_focusing and session["id"] is not None:
            session["warning_count"] += 1

    def on_emotion_changed(state):
        # 输入：情绪状态 state（NORMAL / TIRED / ANXIOUS）
        # 输出：无；情绪关怀优先级低于姿态警告，交给 PetWidget 判定是否静默
        if not pet.handle_emotion_care(state):
            return
        # 只统计真正弹出过关怀气泡的次数，并播放对应音效
        if state in ("TIRED", "ANXIOUS"):
            media.play_sfx(state.lower())
            if pomodoro.is_focusing and session["id"] is not None:
                session["care_count"] += 1

    def on_posture_alert():
        # 输入：无
        # 输出：无，坐姿警告达到暂停阈值时切换按钮（气泡由状态切换处统一处理）
        main_window.set_start_text("继续")

    def on_skip_break():
        # 输入：无
        # 输出：无；休息阶段跳过剩余时间直接回到待机（专注已在进入休息时结算）
        if pomodoro.skip_break():
            print("[番茄钟] 已跳过休息")

    def on_target_updated(text, minutes):
        # 输入：新的目标文本 text、新的专注分钟数 minutes
        # 输出：无；待机时立即生效，专注中则下次生效
        session["target"] = text
        if not pomodoro.set_focus_minutes(minutes):
            QMessageBox.information(
                main_window, "提示", "当前正在专注，新的时长将在下一次专注开始时生效。"
            )

    def on_todo_start(text, minutes):
        # 输入：待办文本 text、任务时长 minutes
        # 输出：无；空闲时以该待办为目标直接启动专注
        if pomodoro.state != pomodoro.IDLE:
            QMessageBox.information(
                main_window, "提示", "当前有进行中的专注，请先结束或等待其完成。"
            )
            return
        main_window.apply_target(text, minutes)
        pomodoro.set_focus_minutes(minutes)
        begin_session()
        pomodoro.start_focus()

    def on_posture_toggled(enabled):
        # 输入：复选框状态 enabled
        # 输出：无，开关后台坐姿识别
        camera_thread.set_enabled(enabled)
        if not enabled:
            pet.reset_emotion()
            pet.set_state("NORMAL")

    def on_volume_changed(value):
        # 输入：音量滑块值 value（0-100）
        # 输出：无；同步到全局配置及当前正在播放的音效/视频
        config.VOLUME = value
        media.set_volume(value)

    def shutdown():
        # 真正退出：停采集线程并等待其完全结束，再结算会话、关数据库
        main_window.allow_close = True
        main_window.close()
        camera_thread.stop_and_wait()
        finalize_session(notify=False)
        media.stop_all()
        tray.hide()
        db.close()
        app.quit()

    def show_main_window():
        # 输入：无
        # 输出：无；从桌宠 / 托盘打开主窗口时统一回到番茄钟主页，避免停留在日志页
        main_window.show_main_page()
        main_window.show()

    # 桌宠单击 / 右键打开主窗口
    pet.open_main_window.connect(show_main_window)
    # 完成任务视频：过半切第二段动图，播完恢复常态
    media.completion_half.connect(pet.show_completion_second_half)
    media.completion_finished.connect(pet.clear_override)
    # 番茄钟按钮与显示
    main_window.start_button.clicked.connect(toggle_focus)
    pomodoro.tick.connect(main_window.update_time)
    # 同步剩余秒数到桌宠：计时中悬停/点击时实时显示在气泡里
    pomodoro.tick.connect(pet.set_remaining_time)
    pomodoro.state_changed.connect(on_state_changed)
    pomodoro.focus_started.connect(on_focus_started)
    # 坐姿暂停期间持续 WARNING；手动继续 / 结束当前专注时由状态机解除
    pomodoro.posture_pause_changed.connect(pet.set_posture_pause_active)
    # 提前结束、编辑目标
    main_window.early_end_confirmed.connect(on_early_end)
    main_window.break_skip_requested.connect(on_skip_break)
    main_window.target_updated.connect(on_target_updated)
    main_window.todo_start_requested.connect(on_todo_start)
    # 姿态状态：更新桌宠 GIF，累计警告次数，并交给番茄钟判断是否暂停
    camera_thread.status_changed.connect(on_status_changed)
    # 情绪/疲劳状态：切换瞬间触发一次关怀气泡
    camera_thread.emotion_changed.connect(on_emotion_changed)
    # 用户离开 / 回归：离开自动暂停并提示，回归仅提示不自动恢复计时
    camera_thread.user_away.connect(on_user_away)
    camera_thread.user_return.connect(on_user_return)
    pomodoro.warning_requested.connect(on_posture_alert)
    # 设置项
    main_window.pet_scale_changed.connect(pet.set_scale_percent)
    main_window.volume_changed.connect(on_volume_changed)
    main_window.posture_detection_toggled.connect(on_posture_toggled)
    # 设置区「重新校准」：手动再次弹出校准向导
    main_window.recalibration_requested.connect(lambda: open_calibration())

    # 系统托盘：真正的退出入口
    tray = QSystemTrayIcon(
        QIcon(config.resource_path("assests/images/bg_main.png")), app
    )
    tray_menu = QMenu()
    show_action = tray_menu.addAction("显示主界面")
    show_action.triggered.connect(show_main_window)
    quit_action = tray_menu.addAction("退出")
    quit_action.triggered.connect(shutdown)
    tray.setContextMenu(tray_menu)
    tray.setToolTip(config.WINDOW_TITLE)
    tray.show()

    main_window.quit_requested.connect(shutdown)
    app.aboutToQuit.connect(camera_thread.stop_and_wait)

    camera_thread.start()
    if baseline is None:
        # 首次启动强制校准：等采集线程产出首批指标后再弹出向导
        QTimer.singleShot(500, lambda: open_calibration(first_run=True))
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
