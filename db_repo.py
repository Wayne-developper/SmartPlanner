import os
import pyodbc
from datetime import datetime, timedelta, timezone

# 1) string via variable env, otherwise defaut value
CONN_STR = os.getenv(
    "SQL_CONN",
    "DRIVER={ODBC Driver 18 for SQL Server};"
    "SERVER=localhost\\SQLEXPRESS;"
    "DATABASE=SmartPlannerDev;"
    "Trusted_Connection=yes;Encrypt=no;"
)

# 2) Global connection (OK for dev)
CNX = pyodbc.connect(CONN_STR)
CNX.autocommit = True

def _rows_to_dicts(cur, rows):
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, r)) for r in rows]

def get_user_id_by_email(email: str) -> int:
    cur = CNX.cursor()
    r = cur.execute("SELECT user_id FROM sp.Users WHERE email=?", email).fetchone()
    if not r:
        raise RuntimeError("User not found")
    return int(r[0])

def get_next_tasks_v2(user_id:int, project_id=None, tags_csv=None, tags_mode='ANY',
                      search=None, window_days=14, include_todo=True, include_doing=True,
                      include_overdue=True, min_effort=None, max_effort=None,
                      limit=40, offset=0, compact=False):
    cur = CNX.cursor()
    rows = cur.execute("""
        EXEC sp.GetNextTasksV2
          @UserId=?, @ProjectId=?, @TagsCsv=?, @TagsMode=?,
          @Search=?, @WindowDays=?, @IncludeTodo=?, @IncludeDoing=?, @IncludeOverdue=?,
          @MinEffort=?, @MaxEffort=?, @Limit=?, @Offset=?, @Now=NULL, @Compact=?;
    """, user_id, project_id, tags_csv, tags_mode, search, window_days,
         1 if include_todo else 0, 1 if include_doing else 0, 1 if include_overdue else 0,
         min_effort, max_effort, limit, offset, 1 if compact else 0).fetchall()
    return _rows_to_dicts(cur, rows)

def save_timeblocks(user_id:int, rows:list[dict], location="Planner"):
    values = [
        (user_id, r["task_id"], r["start_dt"], r["end_dt"], 1, location)
        for r in rows if r["kind"] == "task"
    ]
    if not values:
        return 0
    cur = CNX.cursor()
    cur.fast_executemany = True
    cur.executemany("""
        INSERT INTO sp.TimeBlocks(user_id, task_id, start_at, end_at, source, location)
        VALUES (?, ?, ?, ?, ?, ?)
    """, values)
    return len(values)

def clear_today_auto_blocks(user_id: int):
    cur = CNX.cursor()
    d0 = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    d1 = d0 + timedelta(days=1)
    cur.execute("""
        DELETE FROM sp.TimeBlocks
        WHERE user_id=? AND source=1 AND start_at>=? AND start_at<?
    """, user_id, d0, d1)