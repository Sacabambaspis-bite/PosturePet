import os
import sys
import sqlite3
import time
from datetime import datetime, timedelta
from pathlib import Path

# 单文件程序解压目录会在退出时清理，用户数据需单独保存。
if getattr(sys, "frozen", False):
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "PosturePet"
    base.mkdir(parents=True, exist_ok=True)
    DB_PATH = base / "posture_pet.db"
else:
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

            CREATE TABLE IF NOT EXISTS focus_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER,
                start_time REAL NOT NULL,
                end_time REAL NOT NULL,
                target TEXT NOT NULL,
                warning_count INTEGER NOT NULL,
                care_count INTEGER NOT NULL DEFAULT 0,
                comment TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS todos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                text TEXT NOT NULL,
                minutes INTEGER,
                completed INTEGER NOT NULL DEFAULT 0,
                created_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS user_baseline (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                head_forward REAL NOT NULL,
                spine_angle REAL NOT NULL,
                face_width REAL NOT NULL,
                updated_at REAL NOT NULL
            );
            """
        )
        self.conn.commit()
        # 旧版本数据库没有 care_count 字段，这里做一次轻量迁移
        self._ensure_column("focus_records", "care_count", "INTEGER NOT NULL DEFAULT 0")

    def _ensure_column(self, table, column, definition):
        # 输入：表名 table、字段名 column、字段定义 definition
        # 输出：无；字段不存在时执行 ALTER TABLE 补齐
        try:
            rows = self.conn.execute(f"PRAGMA table_info({table})").fetchall()
        except sqlite3.OperationalError as exc:
            print(f"数据库读取失败：{exc}")
            return
        if column in {row[1] for row in rows}:
            return
        try:
            self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
            self.conn.commit()
        except sqlite3.OperationalError as exc:
            print(f"数据库字段迁移失败：{exc}")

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

    def save_focus_record(
        self, session_id, start_time, end_time, target, warning_count, care_count, comment
    ):
        # 输入：会话 id、起止时间戳、目标文案、警告次数、情绪关怀次数、人性化评语
        # 输出：True 表示保存成功，False 表示失败
        cursor = self._execute_write(
            "INSERT INTO focus_records "
            "(session_id, start_time, end_time, target, warning_count, care_count, comment) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (session_id, start_time, end_time, target, warning_count, care_count, comment),
        )
        return cursor is not None

    def get_focus_records(self, limit=100):
        # 输入：最多返回的记录条数 limit
        # 输出：按开始时间倒序的专注汇总列表，每项为 dict
        try:
            rows = self.conn.execute(
                "SELECT start_time, end_time, target, warning_count, care_count, comment "
                "FROM focus_records ORDER BY start_time DESC LIMIT ?",
                (limit,),
            ).fetchall()
        except sqlite3.OperationalError as exc:
            print(f"数据库读取失败：{exc}")
            return []
        return [
            {
                "start_time": row[0],
                "end_time": row[1],
                "target": row[2],
                "warning_count": row[3],
                "care_count": row[4],
                "comment": row[5],
            }
            for row in rows
        ]

    # 日志页支持的时间维度
    PERIOD_TYPES = ("day", "week", "month")

    def _period_bounds(self, period_type, reference=None):
        # 输入：时间维度 period_type（'day' / 'week' / 'month'）、参考时间戳 reference（秒，默认当前）
        # 输出：(当前周期起始, 当前周期结束, 上一周期起始, 上一周期结束)，均为时间戳（秒）
        if period_type not in self.PERIOD_TYPES:
            raise ValueError(f"未知的时间维度：{period_type}")
        now = datetime.fromtimestamp(reference if reference is not None else time.time())
        if period_type == "day":
            current_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
            next_start = current_start + timedelta(days=1)
            prev_start = current_start - timedelta(days=1)
        elif period_type == "week":
            # 以周一 00:00 作为一周的起点
            day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
            current_start = day_start - timedelta(days=day_start.weekday())
            next_start = current_start + timedelta(days=7)
            prev_start = current_start - timedelta(days=7)
        else:
            # 自然月：1 号 00:00 到下个月 1 号 00:00
            current_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            if current_start.month == 12:
                next_start = current_start.replace(year=current_start.year + 1, month=1)
                prev_start = current_start.replace(month=11)
            else:
                next_start = current_start.replace(month=current_start.month + 1)
                if current_start.month == 1:
                    prev_start = current_start.replace(year=current_start.year - 1, month=12)
                else:
                    prev_start = current_start.replace(month=current_start.month - 1)
        return (
            current_start.timestamp(),
            next_start.timestamp(),
            prev_start.timestamp(),
            current_start.timestamp(),
        )

    def _summarize_period(self, start, end):
        # 输入：统计区间起始 start、结束 end（时间戳，秒；左闭右开）
        # 输出：dict，包含专注次数 count、总时长 duration_minutes、总警告次数 warnings
        try:
            row = self.conn.execute(
                "SELECT COUNT(*), "
                "COALESCE(SUM(MAX(end_time - start_time, 0)), 0), "
                "COALESCE(SUM(warning_count), 0) "
                "FROM focus_records WHERE start_time >= ? AND start_time < ?",
                (start, end),
            ).fetchone()
        except sqlite3.OperationalError as exc:
            print(f"数据库读取失败：{exc}")
            return {"count": 0, "duration_minutes": 0.0, "warnings": 0}
        return {
            "count": int(row[0] or 0),
            "duration_minutes": float(row[1] or 0) / 60.0,
            "warnings": int(row[2] or 0),
        }

    def get_period_summary(self, period_type):
        # 输入：时间维度 period_type（'day' / 'week' / 'month'）
        # 输出：当前周期的统计 dict（count / duration_minutes / warnings）
        start, end, _, _ = self._period_bounds(period_type)
        return self._summarize_period(start, end)

    def get_previous_period_summary(self, period_type):
        # 输入：时间维度 period_type（'day' / 'week' / 'month'）
        # 输出：上一周期（昨天 / 上周 / 上个月）的统计 dict，用于生成对比文案
        _, _, prev_start, prev_end = self._period_bounds(period_type)
        return self._summarize_period(prev_start, prev_end)

    def get_period_records(self, period_type, limit=200):
        # 输入：时间维度 period_type（'day' / 'week' / 'month'）、最多返回条数 limit
        # 输出：该时间段内按开始时间倒序的专注记录列表，每项为 dict
        start, end, _, _ = self._period_bounds(period_type)
        try:
            rows = self.conn.execute(
                "SELECT start_time, end_time, target, warning_count, care_count, comment "
                "FROM focus_records WHERE start_time >= ? AND start_time < ? "
                "ORDER BY start_time DESC LIMIT ?",
                (start, end, limit),
            ).fetchall()
        except sqlite3.OperationalError as exc:
            print(f"数据库读取失败：{exc}")
            return []
        return [
            {
                "start_time": row[0],
                "end_time": row[1],
                "target": row[2],
                "warning_count": row[3],
                "care_count": row[4],
                "comment": row[5],
            }
            for row in rows
        ]

    def get_baseline(self):
        # 输入：无
        # 输出：基线 dict（head_forward / spine_angle / face_width）；无记录返回 None
        try:
            row = self.conn.execute(
                "SELECT head_forward, spine_angle, face_width FROM user_baseline "
                "WHERE id = 1"
            ).fetchone()
        except sqlite3.OperationalError as exc:
            print(f"数据库读取失败：{exc}")
            return None
        if row is None:
            return None
        return {
            "head_forward": float(row[0]),
            "spine_angle": float(row[1]),
            "face_width": float(row[2]),
        }

    def save_baseline(self, head, spine, face):
        # 输入：校准得到的头部前伸 head、脊柱角度 spine、面部宽度占比 face
        # 输出：True 表示保存成功；表内固定只有一行（id = 1），重复校准直接覆盖
        cursor = self._execute_write(
            "INSERT OR REPLACE INTO user_baseline "
            "(id, head_forward, spine_angle, face_width, updated_at) "
            "VALUES (1, ?, ?, ?, ?)",
            (float(head), float(spine), float(face), time.time()),
        )
        return cursor is not None

    def add_todo(self, text, minutes=None):
        # 输入：待办内容 text、任务时长 minutes（None 表示未设置）
        # 输出：新待办 id；失败返回 None
        cursor = self._execute_write(
            "INSERT INTO todos (text, minutes, completed, created_at) VALUES (?, ?, 0, ?)",
            (text, minutes, time.time()),
        )
        return cursor.lastrowid if cursor is not None else None

    def update_todo(self, todo_id, text, minutes, completed):
        # 输入：待办 id、内容 text、时长 minutes（可为 None）、是否完成 completed
        # 输出：True 表示更新成功
        cursor = self._execute_write(
            "UPDATE todos SET text = ?, minutes = ?, completed = ? WHERE id = ?",
            (text, minutes, 1 if completed else 0, todo_id),
        )
        return cursor is not None

    def delete_todo(self, todo_id):
        # 输入：待办 id
        # 输出：True 表示删除成功
        cursor = self._execute_write("DELETE FROM todos WHERE id = ?", (todo_id,))
        return cursor is not None

    def get_todos(self):
        # 输入：无
        # 输出：按创建顺序排列的待办列表，每项为 dict
        try:
            rows = self.conn.execute(
                "SELECT id, text, minutes, completed FROM todos ORDER BY id ASC"
            ).fetchall()
        except sqlite3.OperationalError as exc:
            print(f"数据库读取失败：{exc}")
            return []
        return [
            {
                "id": row[0],
                "text": row[1],
                "minutes": row[2],
                "completed": bool(row[3]),
            }
            for row in rows
        ]

    def close(self):
        # 输入：无
        # 输出：无，关闭数据库连接
        self.conn.close()
