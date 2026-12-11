from utils.config import THRESHOLD_HEAD, THRESHOLD_SPINE, WARNING_DURATION


class PostureStateMachine:
    """姿态状态机：姿态偏差持续超过阈值一段时间后进入 WARNING。"""

    NORMAL = "NORMAL"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"

    def __init__(self):
        # 输入：无
        # 输出：无，初始状态为 NORMAL
        self.state = self.NORMAL
        self.bad_start_time = None

    def update(self, head_offset, spine_offset, current_time):
        # 输入：头部前伸偏差 head_offset、脊柱角度偏差 spine_offset、当前时间戳 current_time（秒）
        # 输出：当前状态字符串（NORMAL / WARNING）
        is_bad = head_offset > THRESHOLD_HEAD or spine_offset > THRESHOLD_SPINE

        if not is_bad:
            # 脱离阈值：累计时间清零
            self.bad_start_time = None
            self.state = self.NORMAL
            return self.state

        if self.bad_start_time is None:
            self.bad_start_time = current_time

        if current_time - self.bad_start_time > WARNING_DURATION:
            self.state = self.WARNING
        else:
            self.state = self.NORMAL
        return self.state
