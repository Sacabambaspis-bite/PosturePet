import sqlite3
import time
from pathlib import Path

# 数据库文件与模块同目录，全部数据留在本地，不上传任何服务器
DB_PATH = Path(__file__).resolve().parent / "posture_pet.db"

# 写操作遇到 "database is locked" 时的重试次数与间隔
WRITE_RETRIES = 3
RETRY_INTERVAL = 0.1


class Database:
    """本地 SQLite 存储：专注会话与不良姿态事件。"""

    def __init__(self, db_path=None):
        # 输入：可选数据库文件路径 db_path，默认 data/posture_pet.db
        # 输出：无，完成连接并建表
        self.db_path = Path(db_path) if db_path else DB_PATH
        # check_same_thread=False 允许跨线程复用连接，timeout 用于等待写锁
        self.conn = sqlite3.connect(
            str(self.db_path), timeout=5.0, check_same_thread=False
        )
        # WAL 模式让读写并发更稳定
        self.conn.execute("PRAGMA journal_mode=WAL")
        self._create_tables()

    def _create_tables(self):
        # 输入：无
        # 输出：无，若表不存在则创建
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS focus_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                start_time REAL NOT NULL,
                end_time REAL,
                duration_minutes REAL
            );

            CREATE TABLE IF NOT EXISTS posture_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER NOT NULL,
                event_time REAL NOT NULL,
                event_type TEXT NOT NULL,
                FOREIGN KEY (session_id) REFERENCES focus_sessions (id)
            );
            """
        )
        self.conn.commit()

    def _execute_write(self, sql, params=()):
        # 输入：SQL 语句与参数
        # 输出：执行成功的 cursor；连续失败时返回 None
        for attempt in range(WRITE_RETRIES):
            try:
                cursor = self.conn.execute(sql, params)
                self.conn.commit()
                return cursor
            except sqlite3.OperationalError as exc:
                # 并发写入时数据库可能被锁，回滚后短暂等待再重试
                self.conn.rollback()
                if attempt == WRITE_RETRIES - 1:
                    print(f"数据库写入失败：{exc}")
                    return None
                time.sleep(RETRY_INTERVAL)
        return None

    def start_session(self):
        # 输入：无
        # 输出：新建专注会话的 session_id；失败返回 None
        cursor = self._execute_write(
            "INSERT INTO focus_sessions (start_time) VALUES (?)", (time.time(),)
        )
        return cursor.lastrowid if cursor is not None else None

    def end_session(self, session_id, duration):
        # 输入：会话 id session_id、有效专注分钟数 duration
        # 输出：True 表示结算成功，False 表示失败
        cursor = self._execute_write(
            "UPDATE focus_sessions SET end_time = ?, duration_minutes = ? WHERE id = ?",
            (time.time(), duration, session_id),
        )
        return cursor is not None

    def log_bad_posture(self, session_id, posture_type):
        # 输入：会话 id session_id、事件类型 posture_type（'head_forward' 或 'slouch'）
        # 输出：True 表示记录成功，False 表示失败
        if posture_type not in ("head_forward", "slouch"):
            print(f"未知的不良姿态类型：{posture_type}")
            return False
        cursor = self._execute_write(
            "INSERT INTO posture_events (session_id, event_time, event_type) VALUES (?, ?, ?)",
            (session_id, time.time(), posture_type),
        )
        return cursor is not None

    def get_today_summary(self):
        # 输入：无
        # 输出：(今日专注总分钟数, 今日不良姿态事件数)
        now = time.localtime()
        day_start = time.mktime(
            (now.tm_year, now.tm_mon, now.tm_mday, 0, 0, 0, 0, 0, -1)
        )
        try:
            minutes = self.conn.execute(
                "SELECT COALESCE(SUM(duration_minutes), 0) FROM focus_sessions "
                "WHERE start_time >= ?",
                (day_start,),
            ).fetchone()[0]
            events = self.conn.execute(
                "SELECT COUNT(*) FROM posture_events WHERE event_time >= ?",
                (day_start,),
            ).fetchone()[0]
        except sqlite3.OperationalError as exc:
            print(f"数据库读取失败：{exc}")
            return 0, 0
        return minutes, events

    def get_hourly_posture_stats(self):
        # 输入：无
        # 输出：长度 24 的列表，索引为小时（0-23），值为该小时不良姿态次数
        counts = [0] * 24
        now = time.localtime()
        day_start = time.mktime(
            (now.tm_year, now.tm_mon, now.tm_mday, 0, 0, 0, 0, 0, -1)
        )
        try:
            rows = self.conn.execute(
                "SELECT event_time FROM posture_events WHERE event_time >= ?",
                (day_start,),
            ).fetchall()
        except sqlite3.OperationalError as exc:
            print(f"数据库读取失败：{exc}")
            return counts
        for (event_time,) in rows:
            counts[time.localtime(event_time).tm_hour] += 1
        return counts

    def close(self):
        # 输入：无
        # 输出：无，关闭数据库连接
        self.conn.close()
