import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from api.database import (
    MangaNotFoundException,
    UserNotFoundException,
    get_db,
    query_ratings,
)

Conn = Annotated[sqlite3.Connection, Depends(get_db)]
Limit = Annotated[int|None, Query(ge=0)]
Offset = Annotated[int|None, Query(ge=0)]

router = APIRouter(prefix="/entries", tags=["entries"])


@router.get("/manga/{manga_id}")
def get_manga_entries(manga_id:int, conn:Conn, min_score: int|None=None, max_score: int|None=None, limit: Limit=200,
                      offset: Offset=None, status: str|None=None, counting:bool=False, gender: str|None=None,
                      location: str|None=None, min_entries:int|None=None, max_entries:int|None=None, min_birthday:int|None=None,
                      max_birthday:int|None=None) -> dict:
    try:
        entries = query_ratings(conn, manga_id=manga_id, min_score=min_score, max_score=max_score, limit=limit, offset=offset, status=status, counting=counting,
                                gender=gender,location=location, min_entries=min_entries, max_entries=max_entries, min_birthday=min_birthday, max_birthday=max_birthday)
    except MangaNotFoundException:
        raise HTTPException(status_code=404, detail="Error when fetching entries : Manga id couldn't be found.")
    except sqlite3.Error:
        raise HTTPException(status_code=500, detail="Server error encountered, try again")
    return {"data" : entries}

@router.get("/")
def get_entries(conn:Conn, min_score:int|None=None, max_score: int|None=None, limit: Limit=200,
                offset: Offset=None, status:str|None=None, counting:bool=False, gender: str|None=None,
                location: str|None=None, min_entries: int|None=None, max_entries: int|None=None,
                min_birthday: int|None=None, max_birthday: int|None=None, genres: str|None=None):

    try:
        genres_list = [int(x) for x in genres.split(",")] if genres is not None else []
    except ValueError:
        raise HTTPException(status_code=422, detail="genres must be a list of comma separated integers")
    try:
        entries = query_ratings(conn, min_score=min_score, max_score=max_score, limit=limit, offset=offset, status=status, counting=counting,
                                gender=gender,location=location, min_entries=min_entries, max_entries=max_entries, min_birthday=min_birthday,
                                max_birthday=max_birthday, genres=genres_list)
    except sqlite3.Error:
        raise HTTPException(status_code=500, detail="Server error encountered, try again")
    return {"data" : entries}

@router.get("/user/{username}")
def get_user_ratings(username:str, conn:Conn, min_score: int|None=None, max_score: int|None=None, limit: Limit=None, offset: Offset=None, status: str|None=None, counting:bool=False,
                     genres: str|None=None):

    try:
        genres_list = [int(x) for x in genres.split(",")] if genres is not None else []
    except ValueError:
        raise HTTPException(status_code=422, detail="genres must be a list of comma separated integers")
    try:
        ratings = query_ratings(conn, username=username, min_score=min_score, max_score=max_score, limit=limit, offset=offset, status=status, counting=counting,
                                genres=genres_list)
    except UserNotFoundException:
        raise HTTPException(status_code=404, detail="Error when fetching entries : User couldn't be found.")
    except sqlite3.Error:
        raise HTTPException(status_code=500, detail="Server error encountered, try again")
    return {"data" : ratings}

@router.get("/user/{username}/full")
def get_full_user_ratings(username: str, conn:Conn, min_score: int|None=None, max_score: int|None=None, limit: Limit=None, offset: Offset=None, status: str|None=None, genres: str|None=None):
    try:
        genres_list = [int(x) for x in genres.split(",")] if genres is not None else []
    except ValueError:
        raise HTTPException(status_code=422, detail="genres must be a list of comma separated integers")
    try:
        ratings = query_ratings(conn, username=username, min_score=min_score, max_score=max_score, limit=limit, offset=offset, status=status,
                                genres=genres_list, full=True)
    except UserNotFoundException:
        raise HTTPException(status_code=404, detail="Error when fetching entries : User couldn't be found.")
    except sqlite3.Error:
        raise HTTPException(status_code=500, detail="Server error encountered, try again")
    return {"data" : ratings}
