import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from api.v1.router import router as api_router
from core.exceptions import custom_http_exception_handler
from services.ws_manager import manager

app = FastAPI(
    title="Dating App API", description="Backend for Telegram Dating Mini-App", version="0.1.0"
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Type", "Content-Length", "Accept-Ranges", "Content-Range"],
)
app.add_exception_handler(HTTPException, custom_http_exception_handler)
# ========== СТАТИЧЕСКИЕ ФАЙЛЫ ==========
# Для тестового фронта
app.mount("/static", StaticFiles(directory="static"), name="static")

# Для загруженных файлов (фото, видео, голос)
uploads_dir = os.path.join(os.path.dirname(__file__), "uploads")
if not os.path.exists(uploads_dir):
    os.makedirs(uploads_dir)
app.mount("/uploads", StaticFiles(directory=uploads_dir), name="uploads")
# ========================================

app.include_router(api_router, prefix="/api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    yield
    # Shutdown
    await manager.shutdown()


@app.get("/")
async def root():
    return {"message": "Dating App API is running!", "status": "ok", "docs": "/docs"}


@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": "dating-api"}


@app.get("/ping")
async def ping():
    return {"pong": True}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
