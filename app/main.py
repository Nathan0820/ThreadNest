from fastapi import FastAPI, Response, status, HTTPException, Depends
from contextlib import asynccontextmanager
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.responses import JSONResponse
from fastapi import Request
from sqlalchemy.orm import Session
from . import models
from .database import engine, get_db
from . import schemas
from .routers import auth, users
from .security import get_jwt_secret


@asynccontextmanager
async def lifespan(app: FastAPI):
    get_jwt_secret()
    models.Base.metadata.create_all(bind=engine)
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
app.include_router(users.router)
app.include_router(auth.router)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    if request.url.path.rstrip("/") in {"/users", "/login"}:
        # FastAPI normally echoes invalid inputs, which can include passwords.
        errors = [
            {key: error[key] for key in ("type", "loc", "msg") if key in error}
            for error in exc.errors()
        ]
        return JSONResponse(status_code=422, content={"detail": errors})
    return await request_validation_exception_handler(request, exc)


db = [
    {"title": "Title1", "content": "Content1", "id": 1},
    {"title": "Title2", "content": "Content2", "id": 2},
]


def find_post(id):
    for post in db:
        if post["id"] == id:
            return post


def find_post_index(id):
    for i, post in enumerate(db):
        if post["id"] == id:
            return i


@app.get("/")
def root():
    return {"message": "Hello World"}


@app.get("/posts")
def list_posts(db: Session = Depends(get_db)):
    posts = db.query(models.Post).all()
    return posts


@app.get("/posts/latest")
def get_latest_post():
    if not db:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="no posts found"
        )
    post = db[-1]
    return {"data": post}


@app.post("/posts", status_code=status.HTTP_201_CREATED)
def create_post(post: schemas.PostCreate, db: Session = Depends(get_db)):
    new_post = models.Post(**post.model_dump())
    db.add(new_post)
    db.commit()
    db.refresh(new_post)
    return {"data": new_post}


@app.get("/posts/{id}")
def get_post(id: int, db: Session = Depends(get_db)):
    post = db.query(models.Post).filter(models.Post.id == id).first()

    if not post:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, detail=f"cannot find post with id {id}"
        )
    return {"data": post}


@app.delete("/posts/{id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_post(id: int, db: Session = Depends(get_db)):
    post = db.query(models.Post).filter(models.Post.id == id)
    if post.first() is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, detail=f"cannot find post with id {id}"
        )
    post.delete()
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.put("/posts/{id}")
def update_post(id: int, post: schemas.PostCreate, db: Session = Depends(get_db)):
    post_query = db.query(models.Post).filter(models.Post.id == id)
    ori_post = post_query.first()
    if ori_post is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, detail=f"cannot find post with id {id}"
        )
    post_query.update(post.model_dump(), synchronize_session=False) # type: ignore
    db.commit()

    return {"data": post_query.first()}
