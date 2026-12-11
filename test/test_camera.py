import cv2
import mediapipe as mp

# 关键点圆圈样式（OpenCV 使用 BGR，红色为 (0, 0, 255)）
CIRCLE_COLOR = (0, 0, 255)
CIRCLE_RADIUS = 5
CIRCLE_THICKNESS = -1


def main():
    # 输入：无
    # 输出：无，实时显示标注画面，按 q 键退出
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("无法打开默认摄像头（设备 0），请检查摄像头连接或系统权限")
        return

    mp_pose = mp.solutions.pose
    with mp_pose.Pose(
        model_complexity=1,
        min_detection_confidence=0.5,
        min_tracking_confidence=0.5,
    ) as pose:
        while True:
            ok, frame = cap.read()
            if not ok:
                print("读取摄像头画面失败，退出")
                break

            # 水平镜像，画面方向与用户动作一致
            frame = cv2.flip(frame, 1)
            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            results = pose.process(rgb_frame)

            if results.pose_landmarks:
                height, width = frame.shape[:2]
                for landmark in results.pose_landmarks.landmark:
                    center = (int(landmark.x * width), int(landmark.y * height))
                    cv2.circle(frame, center, CIRCLE_RADIUS, CIRCLE_COLOR, CIRCLE_THICKNESS)

            cv2.imshow("PosturePet - Camera Test", frame)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
