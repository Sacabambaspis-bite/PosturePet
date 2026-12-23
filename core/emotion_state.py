from utils.config import (
    ANXIOUS_DURATION,
    BROW_DROP_RATIO,
    EAR_THRESHOLD,
    EMOTION_DECAY_RATIO,
    TIRED_DURATION,
)


class EmotionStateMachine:
    """轻量级情绪/疲劳状态机：基于 EAR 与皱眉相对回落累计时长判定状态。

    条件满足时按帧间隔累计，条件解除时按比例衰减；眨眼、轻微抖动等短暂
    恢复不会把累计值清零，解决原先必须连续 15/20 秒而几乎无法触发的问题。
    """

    NORMAL = "NORMAL"
    TIRED = "TIRED"
    ANXIOUS = "ANXIOUS"

    def __init__(self):
        # 输入：无
        # 输出：无，初始状态为 NORMAL
        self.state = self.NORMAL
        self.tired_seconds = 0.0
        self.anxious_seconds = 0.0
        # 本次会话观察到的最舒展眉间距（按面部宽度归一化），作为皱眉参考
        self.brow_reference = None
        self._last_time = None

    def update(self, ear, brow_ratio, current_time):
        # 输入：眼睛纵横比 ear、皱眉比例 brow_ratio（眉到鼻梁 / 面部宽度）、
        #      当前时间戳 current_time（秒）
        # 输出：当前状态字符串（NORMAL / TIRED / ANXIOUS）
        now = float(current_time)
        if self._last_time is None:
            delta = 0.0
        else:
            # 人脸丢失或线程卡顿后恢复时，单次最多累计 1 秒，避免瞬间跳变
            delta = min(max(now - self._last_time, 0.0), 1.0)
        self._last_time = now

        # 眼睛持续下垂累计疲劳时长；睁眼时只回退不清零，眨眼不会打断累计
        if ear is not None and ear < EAR_THRESHOLD:
            self.tired_seconds += delta
        else:
            self.tired_seconds = max(
                0.0, self.tired_seconds - delta * EMOTION_DECAY_RATIO
            )

        # 以本次会话最舒展的眉间距为参考，实时值明显回落才视为皱眉，
        # 避免固定绝对值随坐姿距离 / 摄像头视场角漂移造成漏报或误报
        if brow_ratio is not None:
            if self.brow_reference is None or brow_ratio > self.brow_reference:
                self.brow_reference = brow_ratio
        furrowed = (
            brow_ratio is not None
            and self.brow_reference
            and brow_ratio < self.brow_reference * BROW_DROP_RATIO
        )
        if furrowed:
            self.anxious_seconds += delta
        else:
            self.anxious_seconds = max(
                0.0, self.anxious_seconds - delta * EMOTION_DECAY_RATIO
            )

        tired = self.tired_seconds >= TIRED_DURATION
        anxious = self.anxious_seconds >= ANXIOUS_DURATION

        # 疲劳更紧急，两个条件同时满足时优先提示休息
        if tired:
            self.state = self.TIRED
        elif anxious:
            self.state = self.ANXIOUS
        else:
            self.state = self.NORMAL
        return self.state

    def reset(self):
        # 输入：无
        # 输出：无，清空累计与参考值并回到 NORMAL（未检测到人脸或关闭识别时调用）
        self.state = self.NORMAL
        self.tired_seconds = 0.0
        self.anxious_seconds = 0.0
        self.brow_reference = None
        self._last_time = None
