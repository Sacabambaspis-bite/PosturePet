from utils.config import (
    DEFAULT_BASELINE,
    THRESHOLD_HEAD,
    THRESHOLD_SPINE,
    WARNING_COOLDOWN_SECONDS,
    WARNING_DURATION,
)


class PostureStateMachine:
    """姿态状态机：姿态偏差持续超过阈值一段时间后进入 WARNING。

    偏差 = 实时指标 - 校准基线，基线由校准向导写入数据库后传入，
    不再依赖写死的全局常量，从而适配穿衣厚度、摄像头角度等个体差异。
    """

    NORMAL = "NORMAL"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"

    def __init__(self, baseline=None):
        # 输入：可选校准基线 baseline（head_forward / spine_angle / face_width）
        # 输出：无，初始状态为 NORMAL
        self.state = self.NORMAL
        self.bad_start_time = None
        self.baseline = self._normalize_baseline(baseline)

    @staticmethod
    def _normalize_baseline(baseline):
        # 输入：基线字典 baseline（允许缺字段或为 None）
        # 输出：补齐默认值后的新基线字典
        merged = dict(DEFAULT_BASELINE)
        if baseline:
            for key in merged:
                value = baseline.get(key)
                if value is not None:
                    merged[key] = float(value)
        return merged

    def set_baseline(self, baseline):
        # 输入：新的校准基线 baseline
        # 输出：无；基线变化后历史偏差不再可比，清空持续计时并回到 NORMAL
        self.baseline = self._normalize_baseline(baseline)
        self.reset()

    def update(self, head_forward, spine_angle, current_time, baseline=None):
        # 输入：原始头部前伸 head_forward、原始脊柱角度 spine_angle、
        #      当前时间戳 current_time（秒）、可选基线 baseline（不传则用已设置的基线）
        # 输出：当前状态字符串（NORMAL / WARNING）
        effective = (
            self._normalize_baseline(baseline) if baseline is not None else self.baseline
        )
        head_offset = head_forward - effective["head_forward"]
        spine_offset = spine_angle - effective["spine_angle"]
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

    def reset(self):
        # 输入：无
        # 输出：无，清空持续计时并回到 NORMAL（冷却期或关闭识别时调用）
        self.state = self.NORMAL
        self.bad_start_time = None


class CooldownGate:
    """警告冷却锁：任一 WARNING 类状态消失后，锁定 NORMAL 至少一段时间。

    冷却期内所有状态判定与切换请求都被屏蔽，冷却结束后由调用方重新执行
    完整的状态条件评估，从而避免桌宠在警告与常态之间频繁切换（抽搐）。
    """

    def __init__(self, cooldown_seconds=WARNING_COOLDOWN_SECONDS):
        # 输入：冷却时长 cooldown_seconds（秒），不传则取全局配置
        # 输出：无，初始未锁定
        self.cooldown_seconds = float(cooldown_seconds)
        self.lock_until = None

    def trigger(self, current_time):
        # 输入：当前时间戳 current_time（秒）
        # 输出：本次冷却的结束时间戳
        self.lock_until = current_time + self.cooldown_seconds
        return self.lock_until

    def is_locked(self, current_time):
        # 输入：当前时间戳 current_time（秒）
        # 输出：True 表示仍处于冷却期，需屏蔽状态切换
        return self.lock_until is not None and current_time < self.lock_until

    def remaining(self, current_time):
        # 输入：当前时间戳 current_time（秒）
        # 输出：剩余冷却秒数，未锁定时为 0.0
        if not self.is_locked(current_time):
            return 0.0
        return self.lock_until - current_time

    def reset(self):
        # 输入：无
        # 输出：无，立即解除冷却锁
        self.lock_until = None
