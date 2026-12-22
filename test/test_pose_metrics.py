import sys
import time
from pathlib import Path

import cv2

# 直接运行本脚本时，把项目根目录加入模块搜索路径，保证能导入 core / utils
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import utils.config as config
from core.pose_detector import PoseDetector
from core.posture_state import PostureStateMachine

# 校准采集帧数：约 3 秒（30fps × 3s）
CALIBRATION_FRAMES = 90
# "校准完成" 提示保持的帧数（约 2 秒）
CALIBRATION_NOTICE_FRAMES = 60

TEXT_COLOR = (0, 255, 0)
BASELINE_COLOR = (255, 255, 0)
STATUS_COLOR = (0, 200, 255)
ALERT_COLOR = (0, 0, 255)


def main():
    # 输入：无
    # 输出：无，实时显示检测指标与校准偏差，按 q 键退出
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("无法打开默认摄像头（设备 0），请检查摄像头连接或系统权限")
        return

    detector = PoseDetector()
    # 本地校准基线：与正式流程一致，仅作为演示，不写数据库
    baseline = dict(config.DEFAULT_BASELINE)
    state_machine = PostureStateMachine(baseline)
    previous_state = PostureStateMachine.NORMAL

    calibrating = False
    calib_sum_head = 0.0
    calib_sum_spine = 0.0
    calib_samples = 0
    notice_frames = 0

    while True:
        ok, frame = cap.read()
        if not ok:
            print("读取摄像头画面失败，退出")
            break

        # 水平镜像，画面方向与用户动作一致
        frame = cv2.flip(frame, 1)
        result = detector.process_frame(frame)

        # 校准采集：只累计检测到人体的帧，避免用 0 污染基线
        if calibrating and result["detected"]:
            calib_sum_head += result["head_forward"]
            calib_sum_spine += result["spine_angle"]
            calib_samples += 1

        if calibrating and calib_samples >= CALIBRATION_FRAMES:
            baseline["head_forward"] = calib_sum_head / calib_samples
            baseline["spine_angle"] = calib_sum_spine / calib_samples
            state_machine.set_baseline(baseline)
            calibrating = False
            notice_frames = CALIBRATION_NOTICE_FRAMES
            print(f"校准完成：head={baseline['head_forward']:.2f}, "
                  f"spine={baseline['spine_angle']:.2f}")

        head_forward = result["head_forward"]
        spine_angle = result["spine_angle"]
        # 无有效检测结果时不做偏差计算，避免把占位值显示成真实姿态
        if result["valid"]:
            head_offset = head_forward - baseline["head_forward"]
            spine_offset = spine_angle - baseline["spine_angle"]
        else:
            head_forward = spine_angle = 0.0
            head_offset = spine_offset = 0.0

        # 状态机：偏差持续超过阈值一段时间后进入 WARNING；无效帧返回 UNKNOWN
        state = state_machine.update(
            result["head_forward"],
            result["spine_angle"],
            time.time(),
            baseline,
            valid=result["valid"],
        )
        if state == PostureStateMachine.WARNING and previous_state != PostureStateMachine.WARNING:
            print("姿态不良，请坐直")
        previous_state = state

        height, width = frame.shape[:2]

        # 画面正中间的水平基准线
        cv2.line(frame, (0, height // 2), (width, height // 2), (0, 255, 0), 1)

        cv2.putText(frame, f"head_forward: {head_forward:.2f}  offset: {head_offset:+.2f}",
                    (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.7, TEXT_COLOR, 2)
        cv2.putText(frame, f"spine_angle: {spine_angle:.2f}  offset: {spine_offset:+.2f}",
                    (20, 75), cv2.FONT_HERSHEY_SIMPLEX, 0.7, TEXT_COLOR, 2)
        cv2.putText(frame,
                    f"baseline  head: {baseline['head_forward']:.2f}  spine: {baseline['spine_angle']:.2f}",
                    (20, 110), cv2.FONT_HERSHEY_SIMPLEX, 0.7, BASELINE_COLOR, 2)

        if calibrating:
            cv2.putText(frame, f"Calibrating... {calib_samples}/{CALIBRATION_FRAMES} (hold still)",
                        (20, 145), cv2.FONT_HERSHEY_SIMPLEX, 0.7, STATUS_COLOR, 2)
        elif notice_frames > 0:
            cv2.putText(frame, "Calibration done",
                        (20, 145), cv2.FONT_HERSHEY_SIMPLEX, 0.8, TEXT_COLOR, 2)
            notice_frames -= 1
        else:
            cv2.putText(frame, "Press 'c' to calibrate, 'q' to quit",
                        (20, 145), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (200, 200, 200), 1)

        cv2.putText(frame, f"State: {state}", (20, 180),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, ALERT_COLOR, 2)
        if not result["valid"]:
            # 无效帧原因在终端打印（OpenCV 不支持中文渲染）
            cv2.putText(frame, "No valid pose", (20, 215),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, ALERT_COLOR, 2)
            print(f"[检测] 无效帧：{result['reason']}")

        cv2.imshow(f"{config.WINDOW_TITLE} - Pose Metrics", frame)

        key = cv2.waitKey(1) & 0xFF
        if key == ord("q"):
            break
        if key == ord("c") and not calibrating:
            calibrating = True
            calib_sum_head = 0.0
            calib_sum_spine = 0.0
            calib_samples = 0
            notice_frames = 0

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
