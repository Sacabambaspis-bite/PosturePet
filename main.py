import sys
import time

# 注意：必须先导入 camera_thread（内部先加载 mediapipe，再加载 PyQt5）。
# 本环境下若 PyQt5 先被导入，mediapipe 会报 DLL 加载失败。
from core.camera_thread import CameraThread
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
from ui.font_setup import load_application_font
from ui.main_window import MainWindow
from ui.pet_widget import PetWidget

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


def main():
    # 输入：无
    # 输出：无，运行 Qt 事件循环直到退出
    app = QApplication(sys.argv)
    # 关闭主窗口只隐藏，靠托盘菜单真正结束程序
    app.setQuitOnLastWindowClosed(False)
    # 全局字体：加载本地字体文件，失败自动回退系统字体
    font_family = load_application_font(app)

    db = Database()
    pomodoro = Pomodoro()
    camera_thread = CameraThread()
    main_window = MainWindow(db, font_family=font_family)
    pet = PetWidget()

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

    def on_state_changed(state):
        # 输入：番茄钟状态 state
        # 输出：无；专注自然结束时结算并记录总结
        main_window.handle_state_change(state)
        if state == "BREAKING":
            finalize_session()

    def on_early_end():
        # 输入：无
        # 输出：无，提前结束：停止计时、结算并切到总结页
        pomodoro.reset()
        finalize_session(show_log=True)

    def on_status_changed(state):
        # 输入：姿态/距离状态 state
        # 输出：无；更新桌宠，并在状态刚切换时弹出对应气泡
        pet.set_state(state)
        # status_changed 只在切换瞬间发出，这里不会每帧重复弹气泡
        if state == "WARNING":
            pet.show_bubble("坐直一点哦，要驼背啦！")
        elif state == "TOO_CLOSE":
            pet.show_bubble("离屏幕太近啦，退后一点！")
        if state == "WARNING" and pomodoro.is_focusing and session["id"] is not None:
            session["warning_count"] += 1
        pomodoro.handle_posture_warning(state)

    def on_emotion_changed(state):
        # 输入：情绪状态 state（NORMAL / TIRED / ANXIOUS）
        # 输出：无；情绪关怀优先级低于姿态警告，交给 PetWidget 判定是否静默
        if not pet.handle_emotion_care(state):
            return
        # 只统计真正弹出过关怀气泡的次数
        if state in ("TIRED", "ANXIOUS") and pomodoro.is_focusing and session["id"] is not None:
            session["care_count"] += 1

    def on_posture_alert():
        # 输入：无
        # 输出：无，专注中收到姿态警告时切换按钮（气泡由状态切换处统一处理）
        main_window.set_start_text("继续")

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
            pet.set_state("NORMAL")

    def shutdown():
        # 真正退出：停采集线程并等待其完全结束，再结算会话、关数据库
        main_window.allow_close = True
        main_window.close()
        camera_thread.stop_and_wait()
        finalize_session(notify=False)
        tray.hide()
        db.close()
        app.quit()

    # 桌宠右键打开主窗口
    pet.open_main_window.connect(main_window.show)
    # 番茄钟按钮与显示
    main_window.start_button.clicked.connect(toggle_focus)
    pomodoro.tick.connect(main_window.update_time)
    pomodoro.state_changed.connect(on_state_changed)
    # 提前结束、编辑目标
    main_window.early_end_confirmed.connect(on_early_end)
    main_window.target_updated.connect(on_target_updated)
    main_window.todo_start_requested.connect(on_todo_start)
    # 姿态状态：更新桌宠 GIF，累计警告次数，并交给番茄钟判断是否暂停
    camera_thread.status_changed.connect(on_status_changed)
    # 情绪/疲劳状态：切换瞬间触发一次关怀气泡
    camera_thread.emotion_changed.connect(on_emotion_changed)
    pomodoro.warning_requested.connect(on_posture_alert)
    # 设置项
    main_window.pet_scale_changed.connect(pet.set_scale_percent)
    main_window.volume_changed.connect(lambda value: setattr(config, "VOLUME", value))
    main_window.posture_detection_toggled.connect(on_posture_toggled)

    # 系统托盘：真正的退出入口
    tray = QSystemTrayIcon(
        QIcon(config.resource_path("assests/images/bg_main.png")), app
    )
    tray_menu = QMenu()
    show_action = tray_menu.addAction("显示主界面")
    show_action.triggered.connect(
        lambda: (main_window.show_main_page(), main_window.show())
    )
    quit_action = tray_menu.addAction("退出")
    quit_action.triggered.connect(shutdown)
    tray.setContextMenu(tray_menu)
    tray.setToolTip(config.WINDOW_TITLE)
    tray.show()

    main_window.quit_requested.connect(shutdown)
    app.aboutToQuit.connect(camera_thread.stop_and_wait)

    camera_thread.start()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
