import os
from pathlib import Path

# 强制使用 Windows Media Foundation 后端：完成提示音为 M4A 容器内的 AAC 音轨，
# WMF 后端可直接解码；这里不再涉及任何视频渲染。
os.environ.setdefault(
    "QT_MULTIMEDIA_PREFERRED_PLUGINS", "windowsmediafoundation"
)

import utils.config as config
from PyQt5.QtCore import QObject, QTimer, QUrl, pyqtSignal
from PyQt5.QtMultimedia import QMediaContent, QMediaPlayer

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assests"
SFX_DIR = ASSETS_DIR / "bgms"

# 各场景音效 / 完成提示音资源
SFX_FILES = {
    "warning": SFX_DIR / "warning.mp3",
    "tired": SFX_DIR / "tired.mp3",
    "anxious": SFX_DIR / "anxious.mp3",
    "start": SFX_DIR / "start.mp3",
}
# 完成提示音：仅包含 AAC 音频轨，不含视频轨，避免出现黑框与 HEVC 解码依赖
COMPLETION_AUDIO = SFX_DIR / "finished_audio.m4a"


class MediaManager(QObject):
    """统一管理音效与完成提示音，并跟随全局音量滑块。"""

    # 完成提示音播放到一半（用于切换桌宠第二段完成动图）
    completion_half = pyqtSignal()
    # 完成提示音播放结束或无法播放
    completion_finished = pyqtSignal()

    def __init__(self, parent=None):
        # 输入：可选父对象 parent
        # 输出：无，预加载音效以降低首次播放延迟
        super().__init__(parent)
        self._volume = max(0, min(int(config.VOLUME), 100))

        # 每种音效使用独立播放器并预加载，互不干扰、切换无延迟
        self._sfx_players = {}
        for key, path in SFX_FILES.items():
            player = QMediaPlayer(self)
            player.setVolume(self._volume)
            if path.exists():
                player.setMedia(QMediaContent(QUrl.fromLocalFile(str(path))))
            else:
                print(f"[音效] 文件不存在：{path}")
            self._sfx_players[key] = player

        # 完成提示音播放器：不调用 setVideoOutput，避免无画面音频被渲染成黑框
        self._completion_player = QMediaPlayer(self)
        self._completion_player.setVolume(self._volume)
        self._completion_player.positionChanged.connect(
            self._on_completion_position
        )
        self._completion_player.mediaStatusChanged.connect(
            self._on_completion_status
        )
        self._half_emitted = False
        # 预热 start 音效解码管线：事件循环启动后静音短暂播放再停止，
        # 消除首次触发时的启动延迟；失败不影响正常播放
        QTimer.singleShot(0, self._prime_start_sfx)

    def set_volume(self, value):
        # 输入：音量 value（0-100）
        # 输出：无；立即同步到所有音效与完成提示音播放器
        self._volume = max(0, min(int(value), 100))
        for player in self._sfx_players.values():
            player.setVolume(self._volume)
        self._completion_player.setVolume(self._volume)

    def play_sfx(self, key):
        # 输入：音效标识 key（warning / tired / anxious）
        # 输出：无；停止其他音效并从头播放指定音效
        player = self._sfx_players.get(key)
        if player is None:
            print(f"[音效] 未知音效：{key}")
            return
        for other_key, other in self._sfx_players.items():
            if other_key != key:
                other.stop()
        player.stop()
        player.setVolume(self._volume)
        player.play()

    def play_start(self):
        # 输入：无
        # 输出：无；计时启动时播放 start.mp3（已预加载），失败不抛异常
        try:
            self.play_sfx("start")
        except Exception as exc:
            print(f"[音效] start 播放失败：{exc}")

    def _prime_start_sfx(self):
        # 输入：无
        # 输出：无；静音预热 start 音效的解码管线，失败不影响正常播放
        player = self._sfx_players.get("start")
        if player is None or not SFX_FILES["start"].exists():
            return
        try:
            saved = player.volume()
            player.setVolume(0)
            player.play()
            QTimer.singleShot(80, lambda p=player, v=saved: self._finish_prime(p, v))
        except Exception as exc:
            print(f"[音效] start 预热失败：{exc}")

    def _finish_prime(self, player, saved_volume):
        # 输入：预热用播放器 player、原音量 saved_volume
        # 输出：无；停止预热并恢复音量
        try:
            player.stop()
        finally:
            player.setVolume(saved_volume)

    def play_completion(self, audio_path=COMPLETION_AUDIO):
        # 输入：完成提示音路径 audio_path（默认 finished.mp4，仅含音频）
        # 输出：True 表示已开始播放；False 表示资源缺失
        audio_path = Path(audio_path)
        if not audio_path.exists():
            print(f"[完成音效] 文件不存在：{audio_path}")
            return False
        self.stop_completion()
        self._half_emitted = False
        self._completion_player.setMedia(
            QMediaContent(QUrl.fromLocalFile(str(audio_path)))
        )
        self._completion_player.setVolume(self._volume)
        self._completion_player.play()
        return True

    def stop_completion(self):
        # 输入：无
        # 输出：无；停止完成提示音（不触发完成信号）
        self._completion_player.stop()

    def stop_all(self):
        # 输入：无
        # 输出：无；退出程序前停止全部声音
        for player in self._sfx_players.values():
            player.stop()
        self.stop_completion()

    def _on_completion_position(self, position):
        # 输入：当前播放位置 position（毫秒）
        # 输出：无；播放到一半时发出一次切换信号，用于切换第二段动图
        if self._half_emitted:
            return
        duration = self._completion_player.duration()
        if duration > 0 and position >= duration // 2:
            self._half_emitted = True
            self.completion_half.emit()

    def _on_completion_status(self, status):
        # 输入：播放器媒体状态 status
        # 输出：无；结束或失败时通知 UI 收尾
        if status == QMediaPlayer.EndOfMedia:
            if not self._half_emitted:
                # 极短音频兜底，保证两段动图都能展示
                self._half_emitted = True
                self.completion_half.emit()
            self.completion_finished.emit()
        elif status == QMediaPlayer.InvalidMedia:
            print("[完成音效] finished.mp4 无法播放，已跳过")
            self.completion_finished.emit()
