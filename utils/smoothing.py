from collections import deque


class MovingAverage:
    """滑动窗口移动平均，用于平滑关键点计算出的原始数值。"""

    def __init__(self, window_size=15):
        # 输入：窗口大小 window_size（保留最近多少帧的数值）
        # 输出：无
        self.window_size = window_size
        self.values = deque(maxlen=window_size)

    def update(self, value):
        # 输入：新的一帧原始数值 value
        # 输出：当前窗口内所有数值的平均值
        self.values.append(value)
        return sum(self.values) / len(self.values)

    def reset(self):
        # 输入：无
        # 输出：无；清空窗口历史，长时间无有效输入后重新开始累计
        self.values.clear()
