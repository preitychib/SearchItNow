import time

from fastapi import FastAPI, Request

from app.controllers import (
    autocomplete_controller,
    eval_controller,
    health_controller,
    metrics_controller,
    search_controller,
    similar_controller,
)
from app.core.lifespan import lifespan

app = FastAPI(lifespan=lifespan)

app.include_router(health_controller.router)
app.include_router(search_controller.router)
app.include_router(autocomplete_controller.router)
app.include_router(metrics_controller.router)
app.include_router(eval_controller.router)
app.include_router(similar_controller.router)


@app.middleware("http")
async def add_process_time_header(request: Request, call_next):
    start_time = time.time()
    response = await call_next(request)
    response.headers["X-Response-Time"] = str(time.time() - start_time)
    return response