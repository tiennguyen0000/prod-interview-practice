# api/main.py

from fastapi import FastAPI
from backend.api.router import router
from prometheus_fastapi_instrumentator import Instrumentator

app = FastAPI(
    title="Interview Practice API",
    description="API for interview practice with quiz generation and learning progress",
    version="1.0.0",
)


app.include_router(router, prefix="/api/v1")
Instrumentator().instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8008, reload=True)
