import sys
import time

# 注意：必须先导入 camera_thread（内部先加载 mediapipe，再加载 PyQt5）。
# 本环境下若 PyQt5 先被导入，mediapipe 会报 DLL 加载失败。
from core.camera_thread import CameraThread
from PyQt5.QtWidgets import QApplication

from core.pomodoro import Pomodoro
from data.db_manager import Database
from ui.main_window import MainWindow
from ui.pet_widget import PetWidget

# 桌宠距离屏幕边缘的留白（像素）
SCREEN_MARGIN = 30


def main():
    # 输入：无
    # 输出：无，运行 Qt 事件循环直到退出
    app = QApplication(sys.argv)
    # 关闭主窗口只隐藏，靠退出按钮真正结束程序
    app.setQuitOnLastWindowClosed(False)

    db = Database()
    pomodoro = Pomodoro()
    camera_thread = CameraThread()
    main_window = MainWindow(db)
    pet = PetWidget()

    pet.show()
    screen = app.primaryScreen().availableGeometry()
    pet.move(
        screen.right() - pet.width() - SCREEN_MARGIN,
        screen.bottom() - pet.height() - SCREEN_MARGIN,
    )

    # 当前专注会话（用于落库统计）
    session = {"id": None, "start_time": None}

    def start_session():
        session["id"] = db.start_session()
        session["start_time"] = time.time()

    def end_session():
        if session["id"] is None:
            return
        duration = (time.time() - session["start_time"]) / 60
        db.end_session(session["id"], round(duration, 2))
        session["id"] = None
        session["start_time"] = None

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
            start_session()
            pomodoro.start_focus()

    def on_state_changed(state):
        main_window.handle_state_change(state)
        if state == "BREAKING":
            end_session()

    def shutdown():
        # 真正退出：停采集线程并等待其完全结束，再结算会话、关数据库
        main_window.allow_close = True
        main_window.close()
        camera_thread.stop_and_wait()
        end_session()
        db.close()
        app.quit()

    # 桌宠右键打开主窗口
    pet.open_main_window.connect(main_window.show)
    # 番茄钟按钮与显示
    main_window.start_button.clicked.connect(toggle_focus)
    pomodoro.tick.connect(main_window.update_time)
    pomodoro.state_changed.connect(on_state_changed)
    # 姿态状态：更新桌宠 GIF，同时交给番茄钟判断是否需要暂停
    camera_thread.status_changed.connect(pet.set_state)
    camera_thread.status_changed.connect(pomodoro.handle_posture_warning)
    # 专注中被提醒姿态不良时，桌宠气泡提示，按钮切到“继续”
    def on_posture_alert():
        main_window.set_start_text("继续")
        pet.show_bubble("专注中，请保持坐姿！")

    pomodoro.warning_requested.connect(on_posture_alert)
    # 退出
    main_window.quit_requested.connect(shutdown)
    app.aboutToQuit.connect(camera_thread.stop_and_wait)

    camera_thread.start()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
