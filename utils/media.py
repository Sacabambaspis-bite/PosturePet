import os
from pathlib import Path

# 强制使用 Windows Media Foundation 后端：finished.mp4 为 H.265/HEVC + AAC，
# Qt 默认的 DirectShow 后端会直接报 InvalidMedia；WMF 配合系统 HEVC 扩展可正常播放。
os.environ.setdefault(
    "QT_MULTIMEDIA_PREFERRED_PLUGINS", "windowsmediafoundation"
)

import utils.config as config
from PyQt5.QtCore import QObject, Qt, QTimer, QUrl, pyqtSignal
from PyQt5.QtMultimedia import QMediaContent, QMediaPlayer
from PyQt5.QtMultimediaWidgets import QVideoWidget
from PyQt5.QtWidgets import QApplication, QVBoxLayout, QWidget

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assests"
SFX_DIR = ASSETS_DIR / "bgms"

# 各场景音效 / 视频资源
SFX_FILES = {
    "warning": SFX_DIR / "warning.mp3",
    "tired": SFX_DIR / "tired.mp3",
    "anxious": SFX_DIR / "anxious.mp3",
    "start": SFX_DIR / "start.mp3",
}
COMPLETION_VIDEO = SFX_DIR / "finished.mp4"

# 庆祝视频窗口与桌宠的间距、最大显示宽度
VIDEO_GAP = 10
VIDEO_MAX_WIDTH = 640
VIDEO_ASPECT = 1920 / 1080


class CompletionVideoWindow(QWidget):
    """完成任务庆祝视频窗口：无边框、置顶、不抢焦点。"""

    def __init__(self):
        # 输入：无
        # 输出：无，创建隐藏的视频播放窗口
        super().__init__(
            None,
            Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
            | Qt.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.video = QVideoWidget(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.video)
        self.hide()

    def show_above(self, anchor):
        # 输入：作为锚点的桌宠 anchor
        # 输出：无；按屏幕空间把视频居中放在桌宠上方
        screen = QApplication.primaryScreen().availableGeometry()
        width = min(VIDEO_MAX_WIDTH, max(screen.width() // 2, 320))
        height = int(width / VIDEO_ASPECT)
        self.resize(width, height)
        self.video.setMinimumSize(width, height)

        center = anchor.mapToGlobal(anchor.rect().center())
        x = center.x() - width // 2
        x = max(screen.left(), min(x, screen.right() - width))
        y = anchor.mapToGlobal(anchor.rect().topLeft()).y() - height - VIDEO_GAP
        if y < screen.top():
            # 桌宠上方空间不足时退回屏幕居中，避免跑出屏幕
            x = screen.left() + (screen.width() - width) // 2
            y = screen.top() + (screen.height() - height) // 2
        self.move(x, y)


class MediaManager(QObject):
    """统一管理音效与完成任务视频，并跟随全局音量滑块。"""

    # 视频播放到一半（用于切换桌宠第二段完成动图）
    completion_half = pyqtSignal()
    # 视频播放结束或无法播放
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

        self._video_window = CompletionVideoWindow()
        self._video = QMediaPlayer(self)
        self._video.setVideoOutput(self._video_window.video)
        self._video.setVolume(self._volume)
        self._video.positionChanged.connect(self._on_video_position)
        self._video.mediaStatusChanged.connect(self._on_video_status)
        self._half_emitted = False
        # 解码器初始化期间先不显示视频窗口，避免出现黑屏
        self._pending_show = False
        # 预热 start 音效解码管线：事件循环启动后静音短暂播放再停止，
        # 消除首次触发时的启动延迟；失败不影响正常播放
        QTimer.singleShot(0, self._prime_start_sfx)

    def set_volume(self, value):
        # 输入：音量 value（0-100）
        # 输出：无；立即同步到所有音效与视频播放器
        self._volume = max(0, min(int(value), 100))
        for player in self._sfx_players.values():
            player.setVolume(self._volume)
        self._video.setVolume(self._volume)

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

    def play_completion(self, anchor, video_path=COMPLETION_VIDEO):
        # 输入：锚点桌宠 anchor、视频路径 video_path
        # 输出：True 表示已开始播放；False 表示资源缺失
        video_path = Path(video_path)
        if not video_path.exists():
            print(f"[视频] 文件不存在：{video_path}")
            return False
        self.stop_completion()
        self._half_emitted = False
        self._video.setMedia(QMediaContent(QUrl.fromLocalFile(str(video_path))))
        self._video.setVolume(self._volume)
        # 先算好位置但不显示，等首帧真正开始播放后再弹出窗口
        self._video_window.show_above(anchor)
        self._pending_show = True
        self._video.play()
        return True

    def stop_completion(self):
        # 输入：无
        # 输出：无；停止视频并隐藏窗口（不触发完成信号）
        self._pending_show = False
        self._video.stop()
        self._video_window.hide()

    def stop_all(self):
        # 输入：无
        # 输出：无；退出程序前停止全部声音
        for player in self._sfx_players.values():
            player.stop()
        self.stop_completion()

    def _on_video_position(self, position):
        # 输入：当前播放位置 position（毫秒）
        # 输出：无；首帧开始后显示窗口，播放到一半时发出一次切换信号
        if self._pending_show and position > 0:
            self._pending_show = False
            self._video_window.show()
            self._video_window.raise_()
        if self._half_emitted:
            return
        duration = self._video.duration()
        if duration > 0 and position >= duration // 2:
            self._half_emitted = True
            self.completion_half.emit()

    def _on_video_status(self, status):
        # 输入：播放器媒体状态 status
        # 输出：无；结束或失败时隐藏窗口并通知 UI 收尾
        if status == QMediaPlayer.EndOfMedia:
            if not self._half_emitted:
                # 极短视频兜底，保证两段动图都能展示
                self._half_emitted = True
                self.completion_half.emit()
            self._pending_show = False
            self._video_window.hide()
            self.completion_finished.emit()
        elif status == QMediaPlayer.InvalidMedia:
            print("[视频] finished.mp4 无法播放，已跳过庆祝视频")
            self._pending_show = False
            self._video_window.hide()
            self.completion_finished.emit()
