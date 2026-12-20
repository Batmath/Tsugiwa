import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from api.database import MangaNotFoundException, get_db, query_manga, search_manga

Conn = Annotated[sqlite3.Connection, Depends(get_db)]
Limit = Annotated[int|None, Query(ge=0)] # ge -> greater or equal to X (here 0 to have limit stricly > 0)
Offset = Annotated[int|None, Query(ge=0)]

router = APIRouter(prefix="/mangas", tags=["mangas"])

@router.get("/")
def get_manga(conn:Conn, min_mean:float|None=None, max_mean:float|None=None, genres:str|None=None, status:str|None=None, media_type:str|None= None,
              counting:bool=False, full:bool=False, limit:Limit=200, offset:Offset=0):

    try:
        genres_list = [int(x) for x in genres.split(",")] if genres is not None else []
    except ValueError:
        raise HTTPException(status_code=422, detail="genres must be a list of comma separated integers")
    try:
        mangas = query_manga(conn, min_mean=min_mean, max_mean=max_mean, genres=genres_list, status=status, media_type=media_type, counting=counting,
                             full=full, offset=offset, limit=limit)
    except sqlite3.Error:
        raise HTTPException(status_code=500, detail="Server error encountered, try again")
    return {"data" : mangas}

@router.get("/search")
def get_search_manga(conn:Conn, q:str = "", limit:Annotated[int, Query(ge=0)] = 15):
    try:
        manga_names = search_manga(conn, q, limit)
    except sqlite3.Error:
        raise HTTPException(status_code=500, detail="Server error encountered, try again")
    return {'data' : manga_names}

@router.get("/{manga_id}")
def get_manga_per_id(manga_id:int, conn:Conn, counting:bool=False):
    try:
        mangas = query_manga(conn, manga_id=manga_id, counting=counting)
    except MangaNotFoundException:
        raise HTTPException(status_code=404, detail="Manga id could not be found")
    except sqlite3.Error:
        raise HTTPException(status_code=500, detail="Server error encountered, try again")
    return {"data" : mangas}

@router.get("/{manga_id}/full")
def get_manga_full_per_id(manga_id:int, conn:Conn, counting:bool=False):
    try:
        mangas = query_manga(conn, manga_id=manga_id, counting=counting, full=True)
    except MangaNotFoundException:
        raise HTTPException(status_code=404, detail="Manga id could not be found")
    except sqlite3.Error:
        raise HTTPException(status_code=500, detail="Server error encountered, try again")
    return {"data" : mangas}
