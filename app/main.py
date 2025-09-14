from fastapi import FastAPI
from app.core.config import settings
from app.db.sessions import init_db, get_async_session
from app.routers.routers import router
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import Depends
from app.db.sessions import async_session_maker
# from app.services.seed import seed_if_needed

app = FastAPI(title=settings.APP_NAME, version="1.0.0")

# Роуты
app.include_router(router, tags=["University Assets"])

@app.get("/health")
async def health():
    return {"status": "ok"}


# @app.on_event("startup")
# async def on_startup():
#     async with async_session_maker() as session:
#         await seed_if_needed(session)