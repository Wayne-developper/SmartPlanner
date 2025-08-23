# SmartPlanner (MVP)
An intelligent day planner that schedules tasks inside hard work windows using a backtracking (DFS) engine with simple branch-and-bound pruning.
This repository exposes the public core: the planning algorithm (Python) and a tiny API (FastAPI) that talks to SQL Server to fetch tasks and store planned blocks.
> **Status:** MVP – usable, smoke-tested, actively evolving.
>
---

## Why SmartPlanner?

- **Hard guarantees**: nothing goes outside the work windows you set (e.g., 09:00–12:00, 13:30–17:30).

- **Flexible preferences**: priorities, soft deadlines, and breaks influence the score but never violate rules.

- **Practical control**: priorities, must-do tasks, deterministic variants via seed, and lock & replan.

---

## What’s in this repo (public)

- `timemanager.py: TimeManager class (Python) with:

   - Hard work windows + no overlaps

   - Soft / hard deadlines

   - Break policy (allowed durations, preferred interval, caps)

   - Subset selection when capacity is tight

   - Seed for deterministic alternative plans

   - Lock & replan to pin tasks to exact times

   - Simple branch-and-bound pruning for performance

- db_repo.py: SQL access (pyodbc) + wrappers for sp.GetNextTasksV2 and inserting planned blocks.

- plan_today.py: “Plan my day” pipeline (SQL → TimeManager → SQL).

- api.py: minimal FastAPI exposing:

   - GET /users/{user_id}/tasks/next (Next-tasks view from the stored procedure)

   - POST /plan/today (builds & saves today’s plan)

- requirements.txt: minimal Python deps.

>**Private / out of scope** : production-grade SQL schema and deployment scripts. The sections below include a starter schema good enough to test locally.
>
---

## Architecture (high level)

[SQL Server]  <--pyodbc-->  [db_repo.py]  -->  [TimeManager (timemanager.py)]
     ^                                                    |
     |                                  (writes)          v
     +----------------------- [plan_today.py] ---->  sp.TimeBlocks
                                 ^
                                 |
                           [FastAPI api.py]

---

## Prerequisites

- **Python 3.10+** (tested on 3.12)
- **SQL Server** (Express is fine) + **ODBC Driver 18 for SQL Server**
- Windows: **SSMS** recommended
---

## Setup
**clone**
git clone https://github.com/WAYNE-developper/SmartPlanner.git
cd SmartPlanner

**virtual env (Windows)**
python -m venv .venv
.\.venv\Scripts\activate

**dependencies**
pip install -r requirements.txt

---

## SQL configuration (MVP)
> If you already have a DB (e.g., SmartPlannerDev) with sp.GetNextTasksV2 installed, jump to Testing.
>

# 1. Create DB + schema in SSMS:
CREATE DATABASE SmartPlannerDev;
GO
USE SmartPlannerDev;
GO
CREATE SCHEMA sp;
GO
# 2 Minimal tables (starter schema)
-- Users
CREATE TABLE sp.Users(
  user_id INT IDENTITY(1,1) PRIMARY KEY,
  email NVARCHAR(225) NOT NULL UNIQUE,
  display_name NVARCHAR(120) NULL,
  created_at DATETIME2(0) NOT NULL DEFAULT SYSUTCDATETIME()
);

-- Projects
CREATE TABLE sp.Projects(
  project_id INT IDENTITY(1,1) PRIMARY KEY,
  user_id INT NOT NULL REFERENCES sp.Users(user_id),
  name NVARCHAR(120) NOT NULL,
  created_at DATETIME2(0) NOT NULL DEFAULT SYSUTCDATETIME(),
  UNIQUE(user_id, name)
);

-- Tasks
CREATE TABLE sp.Tasks(
  task_id BIGINT IDENTITY(1,1) PRIMARY KEY,
  user_id INT NOT NULL REFERENCES sp.Users(user_id),
  project_id INT NULL REFERENCES sp.Projects(project_id),
  title NVARCHAR(200) NOT NULL,
  description NVARCHAR(MAX) NULL,
  status TINYINT NOT NULL DEFAULT 0,      -- 0=todo,1=doing,2=done,3=archived
  priority TINYINT NOT NULL DEFAULT 3,    -- 1 (highest) … 5 (lowest)
  effort_minutes SMALLINT NULL,
  due_at DATETIME2(0) NULL,
  scheduled_start DATETIME2(0) NULL,
  scheduled_end   DATETIME2(0) NULL,
  created_at DATETIME2(0) NOT NULL DEFAULT SYSUTCDATETIME(),
  completed_at DATETIME2(0) NULL
);

-- Tags
CREATE TABLE sp.Tags(
  tag_id INT IDENTITY(1,1) PRIMARY KEY,
  user_id INT NOT NULL REFERENCES sp.Users(user_id),
  name NVARCHAR(64) NOT NULL,
  UNIQUE(user_id, name)
);

-- Task <-> Tag
CREATE TABLE sp.TaskTags(
  task_id BIGINT NOT NULL REFERENCES sp.Tasks(task_id) ON DELETE CASCADE,
  tag_id INT NOT NULL REFERENCES sp.Tags(tag_id) ON DELETE CASCADE,
  PRIMARY KEY(task_id, tag_id)
);

-- Task dependencies
CREATE TABLE sp.TaskDeps(
  task_id BIGINT NOT NULL REFERENCES sp.Tasks(task_id) ON DELETE CASCADE,
  depends_on_task_id BIGINT NOT NULL REFERENCES sp.Tasks(task_id) ON DELETE NO ACTION,
  CONSTRAINT PK_TaskDeps PRIMARY KEY(task_id, depends_on_task_id),
  CONSTRAINT CK_TaskDeps_NoSelf CHECK (task_id <> depends_on_task_id)
);

-- Planned blocks (actual calendar)
CREATE TABLE sp.TimeBlocks(
  block_id BIGINT IDENTITY(1,1) PRIMARY KEY,
  user_id INT NOT NULL REFERENCES sp.Users(user_id),
  task_id BIGINT NULL REFERENCES sp.Tasks(task_id),
  start_at DATETIME2(0) NOT NULL,
  end_at   DATETIME2(0) NOT NULL,
  source TINYINT NOT NULL DEFAULT 0,      -- 0=manual, 1=auto, 2=import
  location NVARCHAR(120) NULL
);

-- Helpful indexes
CREATE INDEX IX_Tasks_User_Status_Due   ON sp.Tasks(user_id, status, due_at);
CREATE INDEX IX_Tasks_User_SchedStart   ON sp.Tasks(user_id, scheduled_start);
CREATE INDEX IX_TimeBlocks_User_Start   ON sp.TimeBlocks(user_id, start_at);

# 3 Stored Procedure sp.GetNextTasksV2
A flexible selector (window days, tags CSV, modes ANY/ALL, search, min/max effort, compact mode, etc.).
Install your latest version of the procedure (kept with your DB scripts).

# 4 Seed data (quick demo)
USE SmartPlannerDev;
GO

INSERT INTO sp.Users(email, display_name) VALUES (N'wayne@example.com', N'Wayne');
DECLARE @uid INT = SCOPE_IDENTITY();

INSERT INTO sp.Projects(user_id, name) VALUES (@uid, N'SmartPlanner');
DECLARE @pid INT = SCOPE_IDENTITY();

INSERT INTO sp.Tasks(user_id, project_id, title, priority, effort_minutes, due_at) VALUES
(@uid, @pid, N'Set up the database',      1, 30,  DATEADD(day, 1, SYSUTCDATETIME())),
(@uid, @pid, N'Write API endpoints',      2, 120, DATEADD(day, 3, SYSUTCDATETIME())),
(@uid, @pid, N'Polish SQL schema',        3, 60,  DATEADD(day, 2, SYSUTCDATETIME())),
(@uid, @pid, N'Unit tests for API',       2, 90,  DATEADD(day, 5, SYSUTCDATETIME())),
(@uid, @pid, N'Analytics windows study',  4, 120, NULL);

---

## SQL connection (Python)

db_repo.py defaults to Windows Auth on localhost\SQLEXPRESS, database SmartPlannerDev.

You can override using env var SQL_CONN:
DRIVER={ODBC Driver 18 for SQL Server};
SERVER=localhost\SQLEXPRESS;
DATABASE=SmartPlannerDev;
Trusted_Connection=yes;Encrypt=no;

## Test the core (no SQL)
from timemanager import TimeManager

tm = TimeManager(time_unit=15)
tm.add_work_window(12*60, 17*60)  # 12:00 -> 17:00
tm.set_break_policy(allowed_durations=[15,30], preferred_interval_minutes=90)

tm.add_task("Study",     duration=60,  priority=5)
tm.add_task("Exercises", duration=90,  priority=4)
tm.add_task("Project",   duration=120, priority=3)
tm.add_task("Email",     duration=45,  priority=2)

res = tm.plan(seed=1337)
print(res["stats"], "score:", res["score_total"])
for it in res["plan_items"]:
    print(it)
print("unplanned:", res["unplanned"])

## Test the end-to-end pipeline (SQL)
**1. Run the CLI**
Python plan_today.py

**Expected shape**:
{'saved_blocks': 5,
 'unplanned': [{'task_id': 6, 'reason': 'not_selected_or_no_slot'}],
 'stats': {'nodes': 53061, 'prunes': 27052, 'runtime_ms': 880}}

**2 Verify stored TimeBlocks (UTC → local time) in SSMS:**
DECLARE @uid INT = (SELECT user_id FROM sp.Users WHERE email = N'wayne@example.com');
DECLARE @d0 DATETIME2(0) = CONVERT(date, SYSUTCDATETIME());
DECLARE @d1 DATETIME2(0) = DATEADD(day, 1, @d0);

SELECT
  tb.block_id, tb.start_at, tb.end_at,
  (tb.start_at AT TIME ZONE 'UTC') AT TIME ZONE 'Eastern Standard Time' AS start_local,
  (tb.end_at   AT TIME ZONE 'UTC') AT TIME ZONE 'Eastern Standard Time' AS end_local,
  t.title, tb.source, tb.location
FROM sp.TimeBlocks tb
LEFT JOIN sp.Tasks t ON t.task_id = tb.task_id
WHERE tb.user_id = @uid AND tb.start_at >= @d0 AND tb.start_at < @d1
ORDER BY tb.start_at;

---

## Run the API (FastAPI)
uvicorn api:app --reload
- Interactive docs: http://127.0.0.1:8000/docs

**Endpoints**
GET /users/{user_id}/tasks/next

Returns “next tasks” via sp.GetNextTasksV2.

**Query params (main):**

limit (int, default 20)

compact (bool, default true) — fewer columns for mobile lists

**Example**
GET http://127.0.0.1:8000/users/1/tasks/next?limit=20&compact=true

---

**POST/plan/today**
Builds today’s plan, purges previous auto blocks for the day, inserts new blocks (source = 1).

**Body**
{ "email": "wayne@example.com" }

**Response (example)**
{
  "saved_blocks": 5,
  "unplanned": [],
  "stats": { "nodes": 53601, "prunes": 27052, "runtime_ms": 880 }
}

---

# Project layout

SmartPlanner/
├─ api.py               # FastAPI (endpoints)
├─ db_repo.py           # SQL access + wrappers
├─ plan_today.py        # Day planning pipeline
├─ timemanager.py       # Core scheduling algorithm
├─ requirements.txt     # fastapi, uvicorn, pyodbc
├─ .gitignore
└─ LICENSE

---

## Troubleshooting

pyodbc IM002 (“data source not found”)
→ Install ODBC Driver 18 for SQL Server and restart the terminal.
→ Ensure DRIVER={ODBC Driver 18 for SQL Server} in your connection string.

Can’t connect to SQL Server
→ Double-check your SSMS server name (e.g., LAPTOP-OF-WAYNE\SQLEXPRESS).
→ Override with SQL_CONN if you’re not on localhost\SQLEXPRESS.
→ With SQL Express + Windows Auth, Trusted_Connection=yes.

INSERT into TimeBlocks fails (FK conflict)
→ You’re inserting a task_id that doesn’t exist (or was deleted).
→ The pipeline purges today’s “auto” blocks before inserting; re-run.

Cascade cycles on TaskDeps
→ Use ON DELETE NO ACTION for the second FK (already set above).

---

## Security

- Don’t commit secrets.
- Use SQL_CONN env var for per-machine connection strings.
- .env and .venv are git-ignored.

---

## Roadmap (short)

Additional scoring variants & heuristics
Store user preferences (windows, timezone, break policy) in DB
Full CRUD API (Users/Projects/Tasks/Tags)
Calendar integrations (ICS / Outlook)
Unit tests & benchmarks

--- 

## License

MIT — see LICENSE.

---

## Thanks

Thanks to everyone helping test the MVP ✨
