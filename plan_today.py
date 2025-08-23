from datetime import datetime, timedelta, timezone
from timemanager import TimeManager
import db_repo as repo

def round_up_to_unit(minutes: int, unit: int) -> int:
    return ((minutes + unit - 1) // unit) * unit

def plan_today_for_user(email: str, window_days: int = 7, limit: int = 60):
    uid = repo.get_user_id_by_email(email)
    tasks = repo.get_next_tasks_v2(uid, window_days=window_days, limit=limit, compact=False)

    tm = TimeManager(time_unit=15)
    tm.add_work_window(9*60, 12*60)
    tm.add_work_window(13*60 + 30, 17*60 + 30)
    tm.set_break_policy(allowed_durations=[15, 30], preferred_interval_minutes=90,
                        max_total_break_minutes=60, max_breaks=3, weight_bonus=1.0)

    id_map = {}                                

    for t in tasks:
        dur = round_up_to_unit((t.get("effort_minutes") or 30), tm.time_unit)
        tm_id = tm.add_task(                    
            title=t["title"],
            duration=int(dur),
            priority=int(t["priority"]),
            deadline=t.get("due_at"),
            deadline_hard=False,
            must_do=(int(t["priority"]) == 1)
        )
        id_map[tm_id] = int(t["task_id"])       

    out = tm.plan(time_limit_ms=1500, node_cap=200000)

    
    day0 = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    rows = []
    for it in out["plan_items"]:
        if it["kind"] != "task":
            continue                             
        db_task_id = id_map[it["task_id"]]       
        rows.append({
            "kind": "task",
            "task_id": db_task_id,
            "start_dt": day0 + timedelta(minutes=it["start_min"]),
            "end_dt":   day0 + timedelta(minutes=it["end_min"]),
        })

    repo.clear_today_auto_blocks(uid)
    if rows:
        repo.save_timeblocks(uid, rows, location="Planner")

    return {
        "saved_blocks": len(rows),
        "unplanned": out["unplanned"],
        "stats": out["stats"]
    }

if __name__ == "__main__":
    print(plan_today_for_user("wayne@example.com"))