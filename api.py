from fastapi import FastAPI
import db_repo as repo
from plan_today import plan_today_for_user

app = FastAPI()

@app.get("/users/{user_id}/tasks/next")
def next_tasks(user_id: int, limit: int = 20, compact: bool = True):
    return repo.get_next_tasks_v2(user_id, limit=limit, compact=compact)

@app.post("/plan/today")
def plan_today(email: str):
    return plan_today_for_user(email)