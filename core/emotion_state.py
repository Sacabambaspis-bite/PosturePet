from utils.config import (
    ANXIOUS_DURATION,
    BROW_THRESHOLD,
    EAR_THRESHOLD,
    TIRED_DURATION,
)


class EmotionStateMachine:
    """轻量级情绪/疲劳状态机：基于 EAR 与皱眉指数的持续时长判定状态。"""

    NORMAL = "NORMAL"
    TIRED = "TIRED"
    ANXIOUS = "ANXIOUS"

    def __init__(self):
        # 输入：无
        # 输出：无，初始状态为 NORMAL
        self.state = self.NORMAL
        self.tired_start_time = None
        self.anxious_start_time = None

    def update(self, ear, brow_furrow, current_time):
        # 输入：眼睛纵横比 ear、皱眉指数 brow_furrow、当前时间戳 current_time（秒）
        # 输出：当前状态字符串（NORMAL / TIRED / ANXIOUS）
        # 长时间不眨眼、EAR 持续偏低 → 疲劳 / 干眼
        if ear < EAR_THRESHOLD:
            if self.tired_start_time is None:
                self.tired_start_time = current_time
        else:
            self.tired_start_time = None

        # 眉头持续压低 → 焦虑 / 困惑
        if brow_furrow < BROW_THRESHOLD:
            if self.anxious_start_time is None:
                self.anxious_start_time = current_time
        else:
            self.anxious_start_time = None

        tired = (
            self.tired_start_time is not None
            and current_time - self.tired_start_time >= TIRED_DURATION
        )
        anxious = (
            self.anxious_start_time is not None
            and current_time - self.anxious_start_time >= ANXIOUS_DURATION
        )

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
        # 输出：无，清空连续计时并回到 NORMAL（未检测到人脸或关闭识别时调用）
        self.state = self.NORMAL
        self.tired_start_time = None
        self.anxious_start_time = None
