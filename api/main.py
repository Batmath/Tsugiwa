import sqlite3
from typing import Annotated

import uvicorn
from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse

from api.database import get_db, param, query_ratings, query_users
from api.routes import entries, genres, manga, users

app = FastAPI()

app.include_router(users.router)
app.include_router(entries.router)
app.include_router(genres.router)
app.include_router(manga.router)

Conn = Annotated[sqlite3.Connection, Depends(get_db)]

@app.exception_handler(sqlite3.Error)
def database_error_handler(request: Request, exc: sqlite3.Error):
    # Catches errors raised outside of the routes' own handling (e.g. when the connection can't be opened)
    return JSONResponse(status_code=500, content={"detail" : "Server error encountered, try again"})

@app.get("/progress")
def get_progress(conn: Conn):
    users = query_users(conn,counting=True)
    ratings = query_ratings(conn,counting=True)
    return {"users": users, "ratings": ratings}

@app.get("/health")
def get_health(conn: Conn):
    conn.execute("SELECT 1")
    return {"status": "ok"}

if __name__ == "__main__":
    uvicorn.run("api.main:app", host=param["HOST_IP_ADDRESS"], port=param["API_PORT"])
