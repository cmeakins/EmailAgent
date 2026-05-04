from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.db.database import init_db
from app.scheduler import start_scheduler, stop_scheduler
from app.dashboard.routes import router as dashboard_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    start_scheduler()
    yield
    stop_scheduler()


app = FastAPI(title="Email Intelligence Agent", lifespan=lifespan)

app.mount("/static", StaticFiles(directory="static"), name="static")
app.include_router(dashboard_router)


@app.get("/health")
def health():
    return {"status": "ok"}
