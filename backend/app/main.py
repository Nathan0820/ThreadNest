import json
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError

from .routers import activity, auth, comments, health, history, moderation, photos, pictures, posts, users
from .security import get_jwt_secret


@asynccontextmanager
async def lifespan(app: FastAPI):
    get_jwt_secret()
    yield


app = FastAPI(
    title="Threadnest API",
    description="A social network backend for short posts and conversations.",
    lifespan=lifespan,
    openapi_tags=[
        {
            "name": "Access Control",
            "description": "Account registration, login, and current-user authentication.",
        }
    ],
)
app.include_router(health.router)
app.include_router(users.router)
app.include_router(pictures.router)
app.include_router(photos.router)
app.include_router(photos.media_router)
app.include_router(auth.router)
app.include_router(posts.router)
app.include_router(comments.router)
app.include_router(history.router)
app.include_router(activity.router)
app.include_router(moderation.router)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    # FastAPI normally echoes invalid inputs, which can include passwords and tokens.
    errors = [
        {key: error[key] for key in ("type", "loc", "msg") if key in error}
        for error in exc.errors()
    ]
    # json.dumps escapes broken Unicode in a field name, which JSONResponse can't encode.
    return Response(json.dumps({"detail": errors}), status_code=422, media_type="application/json")


@app.get("/")
def root():
    return {"message": "Hello World"}
