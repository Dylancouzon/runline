import asyncio

import numpy as np
from fastapi.responses import JSONResponse

from app import app, stats
from route import find

if stats()["tiles"] != 99388:
    raise RuntimeError("Runline index is incomplete")
# Warm the graph cache and compile the router before accepting traffic.
find(np.array([[0, 0], [1, 1], [0, 1], [0, 0]]))
slots = asyncio.Semaphore(3)


@app.middleware("http")
async def limit_work(request, call_next):
    if request.method == "POST":
        size = request.headers.get("content-length", "")
        if not size.isdecimal() or int(size) > 150000:
            return JSONResponse({"detail": "Drawing too large"}, status_code=413)
    if request.url.path == "/stats":
        return await call_next(request)
    if slots.locked():
        return JSONResponse(
            {"detail": "Busy, retry shortly"},
            status_code=429,
            headers={"Retry-After": "2"},
        )
    async with slots:
        return await call_next(request)
