from fastapi import FastAPI, HTTPException, Depends
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, Field
from sqlalchemy import select

from database import Task, User, create_database
from cache import create_cache
from routers.auth import router as auth_router
from dependencies import get_current_user


class TaskCreate(BaseModel):
    title: str = Field(min_length=1)


class TaskUpdate(BaseModel):
    title: str = Field(min_length=1)


def task_to_dict(task):
    return {
        "id": task.id,
        "title": task.title,
        "completed": task.completed,
        "created_at": task.created_at.isoformat(),
    }


def create_app(db_path=None):
    engine, SessionLocal = create_database(db_path)
    cache = create_cache()

    app = FastAPI(
        title="Python Todo API",
        version="1.5.0",
    )

    app.state.cache = cache
    app.state.SessionLocal = SessionLocal

    # 注册用户认证路由
    app.include_router(auth_router)

    # 1. 健康检查
    @app.get("/health")
    def health():
        return {"status": "ok"}

    # 2. 查询当前用户的任务
    @app.get("/tasks")
    def get_tasks(
        current_user: User = Depends(get_current_user),
    ):
        user_id = current_user.id

        # 查询当前用户的缓存
        cached_tasks = cache.get_tasks(user_id)

        if cached_tasks is not None:
            return cached_tasks

        # 缓存未命中，查询数据库
        with SessionLocal() as session:
            tasks = session.scalars(
                select(Task)
                .where(Task.user_id == user_id)
                .order_by(Task.id)
            ).all()

            result = [
                {
                    "id": task.id,
                    "title": task.title,
                    "completed": task.completed,
                    "created_at": task.created_at,
                }
                for task in tasks
            ]

            result = jsonable_encoder(result)

        # 写入当前用户的缓存
        cache.set_tasks(user_id, result)

        return result

    # 3. 创建任务
    @app.post("/tasks", status_code=201)
    def create_task(
        payload: TaskCreate,
        current_user: User = Depends(get_current_user),
    ):
        title = payload.title.strip()

        if not title:
            raise HTTPException(
                status_code=422,
                detail="任务内容不能为空",
            )

        with SessionLocal.begin() as session:
            task = Task(
                title=title,
                user_id=current_user.id,
            )

            session.add(task)
            session.flush()
            session.refresh(task)

            result = task_to_dict(task)

        # 仅删除当前用户的缓存
        cache.invalidate(current_user.id)

        return result

    # 4. 修改任务
    @app.put("/tasks/{task_id}")
    def update_task(
        task_id: int,
        payload: TaskUpdate,
        current_user: User = Depends(get_current_user),
    ):
        title = payload.title.strip()

        if not title:
            raise HTTPException(
                status_code=422,
                detail="任务内容不能为空",
            )

        with SessionLocal.begin() as session:
            task = session.scalar(
                select(Task).where(
                    Task.id == task_id,
                    Task.user_id == current_user.id,
                )
            )

            if task is None:
                raise HTTPException(
                    status_code=404,
                    detail="任务不存在",
                )

            task.title = title
            result = task_to_dict(task)

        cache.invalidate(current_user.id)

        return result

    # 5. 标记任务完成
    @app.patch("/tasks/{task_id}/complete")
    def complete_task(
        task_id: int,
        current_user: User = Depends(get_current_user),
    ):
        with SessionLocal.begin() as session:
            task = session.scalar(
                select(Task).where(
                    Task.id == task_id,
                    Task.user_id == current_user.id,
                )
            )

            if task is None:
                raise HTTPException(
                    status_code=404,
                    detail="任务不存在",
                )

            task.completed = True
            result = task_to_dict(task)

        cache.invalidate(current_user.id)

        return result

    # 6. 删除任务
    @app.delete("/tasks/{task_id}")
    def delete_task(
        task_id: int,
        current_user: User = Depends(get_current_user),
    ):
        with SessionLocal.begin() as session:
            task = session.scalar(
                select(Task).where(
                    Task.id == task_id,
                    Task.user_id == current_user.id,
                )
            )

            if task is None:
                raise HTTPException(
                    status_code=404,
                    detail="任务不存在",
                )

            title = task.title
            session.delete(task)

        cache.invalidate(current_user.id)

        return {
            "message": "任务已删除",
            "title": title,
        }

    return app


app = create_app()