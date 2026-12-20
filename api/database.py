import sqlite3

from api.settings import ParametersAPI


class InvalidParametersException(Exception):
    pass

class UserNotFoundException(Exception):
    pass

class MangaNotFoundException(Exception):
    pass

class GenreNotFoundException(Exception):
    pass

class EntriesNotFoundException(Exception):
    pass

param = ParametersAPI().model_dump()

def get_db():
    conn = sqlite3.connect("file:{}?mode=ro".format(param["DB_PATH"]), uri=True)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()

class Where:
    def __init__(self):
        self.clauses = []
        self.params = []

    def add(self, clause, *values):
        if values[0] is not None and values[0] != []:
            self.clauses.append(clause)
            self.params.extend(values[0] if type(values[0]) == list else [values[0]])

    def empty(self):
        return self.clauses == []

    def sql(self):
        return " WHERE " + " AND ".join(self.clauses)

    def parameters(self):
        return self.params

OFFSET_DEFAULT_LIMIT = 100 # Limit used when an offset is given without a limit


def query_users(conn, username:str|None =None, gender:str|None=None, location:str|None=None, min_entries:int|None=None, max_entries:int|None=None, min_birthday:int|None=None, max_birthday:int|None=None,
    #filtering options
    manga_id:int|None=None, min_score:int|None=None, max_score:int|None=None, status:str|None=None, genres:list | None=None,
    # data manip
    order_by_rating:bool=False, limit:int|None=None, offset:int|None=None, counting:bool=False) -> list | int:

    """
        Method to query for users rows from the database.

        :param username: username of the user who's searched
        :type username: str | None

        :param gender: gender of the user searched
        :type gender: str | None

        :param location: location of the user for the entries queried
        :type location: str | None

        :param min_entries: minimum amount of entries required for the user searched
        :type min_entries: int | None

        :param max_entries: maximum amount of entries required for the user searched
        :type max_entries: int | None

        :param min_birthday: minimum birthday year for the user searched
        :type min_birthday: int | None

        :param max_birthday: maximum birthday year for the user searched
        :type max_birthday: int | None

        :param manga_id: id of a manga that should be in the entries of the users queried
        :type manga_id: int | None

        :param min_score: minimum score required for the ratings of entries for the users queried
        :type min_score: int | None

        :param max_score: maximum score required for the ratings of the entries for the users queried
        :type max_score: int | None

        :param status: reading status of the entries in the list of the users queried
        :type status: str | None

        :param genres: list of genre ids, users must have at least one entry whose manga has one of these genres.
            Entry filters (manga_id, scores, status, genres) all apply to the same entry.
        :type genres: list

        :param order_by_rating: order the users by their number of entries (descending)
        :type order_by_rating: bool

        :param limit: maximum number of users returned
        :type limit: int | None

        :param offset: number of users skipped
        :type offset: int | None

        :param counting: boolean variable to indicate if the query should return the count of result or not
        :type counting: bool

        :return: List of the user(s) queried or count
        :rtype: list | int

        :raises UserNotFoundException: if a username is given and doesn't exist
    """
    if genres is None:
        genres = []

    if offset is not None and limit is None: # SQLite needs a LIMIT to use an OFFSET
        limit = OFFSET_DEFAULT_LIMIT

    target = "COUNT(DISTINCT u.user_id)" if counting else "DISTINCT u.*"
    query = f"SELECT {target} FROM users u"

    entry_filters = (manga_id, min_score, max_score, status)
    if genres or any(value is not None for value in entry_filters):
        query += " JOIN entries e ON u.user_id = e.user_id"

    constraints = Where()
    constraints.add("u.username = ?", username)
    constraints.add("u.birthday >= ?", min_birthday)
    constraints.add("u.birthday <= ?", max_birthday)
    constraints.add("u.entries >= ?", min_entries)
    constraints.add("u.entries <= ?", max_entries)
    constraints.add("u.gender = ?", gender)
    constraints.add("u.location = ?", location)
    constraints.add("e.manga_id = ?", manga_id)
    constraints.add("e.score >= ?", min_score)
    constraints.add("e.score <= ?", max_score)
    constraints.add("e.status = ?", status)
    constraints.add("e.manga_id IN (SELECT manga_id FROM manga_genres WHERE genre_id IN ({}))".format(", ".join("?" for genre in genres)), genres)

    if not(constraints.empty()):
        query += constraints.sql()

    if counting:
        return conn.execute(query, tuple(constraints.params)).fetchone()[0]

    query += " ORDER BY u.entries DESC, u.user_id" if order_by_rating else " ORDER BY u.user_id"
    if limit is not None:
        query += " LIMIT ?"
        constraints.params.append(limit)

    if offset is not None:
        query += " OFFSET ?"
        constraints.params.append(offset)

    users = [dict(u) for u in conn.execute(query, tuple(constraints.params)).fetchall()]

    if username is not None and users == []:
        raise UserNotFoundException
    return users

def query_ratings(conn, username:str|None=None, manga_id:int|None=None, min_score:int|None=None, max_score:int|None=None, status=None,
        #join trigerring options
        gender:str|None=None, location:str|None=None, min_entries:int|None=None, max_entries:int|None=None, min_birthday:int|None=None, max_birthday:int|None=None, genres=None,
        #data manip
        min_mean:int|None=None, max_mean:int|None=None, media_type:str|None=None, publishing_status:str|None=None,

        limit:int|None=None, offset:int|None=None,  counting:bool=False, full:bool=False) -> list | int:

    """
        Method to query for ratings rows from the database.

        :param username: username of the user whose entries are searched
        :type username: str | None

        :param manga_id: id of the manga searched for which the entries are searched.
        :type manga_id: int | None

        :param min_score: minimum score required for the ratings of the entries queried
        :type min_score: int | None

        :param max_score: maximum score required for the ratings of the entries queried
        :type max_score: int | None

        :param gender: gender of the user for the entries queried
        :type gender: str | None

        :param location: location of the user for the entries queried
        :type location: str | None

        :param min_entries: minimum amount of entries required for the user of the entries queried
        :type min_entries: int | None

        :param max_entries: maximum amount of entries required for the user of the entries queried
        :type max_entries: int | None

        :param min_birthday: minimum birthday year for the user of the entries queried
        :type min_birthday: int | None

        :param max_birthday: maximum birthday year for the user of the entries queried
        :type max_birthday: int | None

        :param media_type: type of the media(s) queried
        :type media_type: str | None

        :param status: reading status of the entry queried
        :type status: str | None

        :param publishing_status: publishing status of the manga for the entries queried
        :type publishing_status: str | None

        :param min_mean: minimum mean thereshold applied to the query
        :type min_mean: int | None

        :param max_mean: maximum mean thereshold applied to the query
        :type max_mean: int | None

        :param genres: list of genre ids, the manga of the entries must have at least one of them
        :type genres: list

        :param full: if True, each entry holds a "manga" object (manga information and its genres) instead of the manga_id.
        :type full: bool

        :param counting: boolean variable to indicate if the query should return the count of result or not
        :type counting: bool

        :param limit: maximum number of entries returned
        :type limit: int | None

        :param offset: number of entries skipped
        :type offset: int | None

        :return: List of the entries queried or count
        :rtype: list | int

        :raises UserNotFoundException: if a username is given and doesn't exist
        :raises MangaNotFoundException: if a manga id is given and doesn't exist
    """
    if genres is None:
        genres = []

    if offset is not None and limit is None: # SQLite needs a LIMIT to use an OFFSET
        limit = OFFSET_DEFAULT_LIMIT

    constraints = Where()
    if username is not None:
        req_id = conn.execute("SELECT user_id FROM users WHERE username = ?", (username,)).fetchone()
        if req_id is None :
            raise UserNotFoundException
        constraints.add("e.user_id = ?", req_id[0])

    if manga_id is not None and conn.execute("SELECT 1 FROM manga WHERE manga_id = ?", (manga_id,)).fetchone() is None:
        raise MangaNotFoundException

    user_filters = (gender, location, min_entries, max_entries, min_birthday, max_birthday)
    manga_filters = (min_mean, max_mean, media_type, publishing_status)
    join_users = any(value is not None for value in user_filters)
    join_manga = full or any(value is not None for value in manga_filters) # full: keeps only the entries whose manga exists

    if counting:
        target = "COUNT(*)"
    else:
        # Only the entries columns are returned: the users and manga joins are only used for filtering (WHERE)
        target = "e.*"

    query = f"SELECT {target} FROM entries e"
    if join_users:
        query += " JOIN users u ON u.user_id = e.user_id"
    if join_manga:
        query += " JOIN manga m ON e.manga_id = m.manga_id"

    constraints.add("e.score >= ?", min_score)
    constraints.add("e.score <= ?", max_score)
    constraints.add("e.status = ?", status)
    constraints.add("e.manga_id = ?", manga_id)
    constraints.add("u.birthday >= ?", min_birthday)
    constraints.add("u.birthday <= ?", max_birthday)
    constraints.add("u.entries >= ?", min_entries)
    constraints.add("u.entries <= ?", max_entries)
    constraints.add("u.gender = ?", gender)
    constraints.add("u.location = ?", location)
    constraints.add("m.mean_score >= ?", min_mean)
    constraints.add("m.mean_score <= ?", max_mean)
    constraints.add("m.media_type = ?", media_type)
    constraints.add("m.status = ?", publishing_status)
    constraints.add("e.manga_id IN (SELECT manga_id FROM manga_genres WHERE genre_id IN ({}))".format(", ".join("?" for genre in genres)), genres)

    if not(constraints.empty()):
        query += constraints.sql()

    if counting:
        return conn.execute(query, tuple(constraints.params)).fetchone()[0]

    query += " ORDER BY e.user_id, e.manga_id"
    if limit is not None:
        query += " LIMIT ?"
        constraints.params.append(limit)

    if offset is not None:
        query += " OFFSET ?"
        constraints.params.append(offset)

    ratings = [dict(r) for r in conn.execute(query, tuple(constraints.params)).fetchall()]

    if not full:
        return ratings

    # Full entries: every column of the manga table, fetched in a second query to avoid name clashes with the entries columns
    manga_ids = list({r["manga_id"] for r in ratings})
    placeholders = ", ".join("?" for manga_id in manga_ids)
    mangas = {}
    for manga in conn.execute(f"SELECT * FROM manga WHERE manga_id IN ({placeholders})", manga_ids).fetchall():
        mangas[manga["manga_id"]] = dict(manga, genres=[])
    for genre in conn.execute(f"""SELECT mg.manga_id, mg.genre_id, g.genre_name FROM manga_genres mg LEFT JOIN genres g ON g.genre_id = mg.genre_id
                                  WHERE mg.manga_id IN ({placeholders}) ORDER BY mg.genre_id""", manga_ids).fetchall():
        mangas[genre["manga_id"]]["genres"].append({"genre_id" : genre["genre_id"], "genre_name" : genre["genre_name"]})

    for entry in ratings:
        entry["manga"] = mangas[entry.pop("manga_id")]
    return ratings

def query_genres(conn, genre_id:int|None=None, counting:bool=False) -> list | int:
    """
        Method to query for genre rows from the database.

        :param genre_id: id of the genre searched
        :type genre_id: int | None

        :param counting: boolean variable to indicate if the query should return the count of result or not
        :type counting: bool

        :return: List of the genre(s) queried or count
        :rtype: list | int

        :raises GenreNotFoundException: if a genre id is given and doesn't exist
    """

    target = "COUNT(*)" if counting else "*"
    query = f"SELECT {target} FROM genres"

    constraints = Where()
    constraints.add("genre_id = ?", genre_id)

    if not(constraints.empty()):
        query += constraints.sql()

    if genre_id is not None and conn.execute("SELECT 1 FROM genres WHERE genre_id = ?", (genre_id,)).fetchone() is None:
        raise GenreNotFoundException

    if counting:
        return conn.execute(query, tuple(constraints.params)).fetchone()[0]

    query += " ORDER BY genre_id"
    return [dict(r) for r in conn.execute(query, tuple(constraints.params)).fetchall()]

def query_manga(conn, manga_id:int|None=None, media_type:str|None=None, status:str|None=None, min_mean:int|None=None, max_mean:int|None=None,
                #filter triggering
                genres:list | None=None, full:bool=False,
                #data manip
                limit:int|None=None, offset:int|None=None, counting:bool=False) -> list | int:

    """
        Method to query for a manga rows from the database.

        :param manga_id: id of the manga searched
        :type manga_id: int | None

        :param media_type: type of the media(s) queried
        :type media_type: str | None

        :param status: publishing status of the manga queried
        :type status: str | None

        :param min_mean: minimum mean thereshold applied to the query
        :type min_mean: int | None

        :param max_mean: maximum mean thereshold applied to the query
        :type max_mean: int | None

        :param genres: list of genre ids, the manga(s) must have at least one of them
        :type genres: list

        :param full: if True, each manga holds the list of its genres.
        :type full: bool

        :param counting: boolean variable to indicate if the query should return the count of result or not
        :type counting: bool

        :param limit: maximum number of manga returned
        :type limit: int | None

        :param offset: number of manga skipped
        :type offset: int | None

        :return: List of the manga(s) queried or count
        :rtype: list | int

        :raises MangaNotFoundException: if a manga id is given and doesn't exist
    """
    if genres is None:
        genres = []

    if offset is not None and limit is None: # SQLite needs a LIMIT to use an OFFSET
        limit = OFFSET_DEFAULT_LIMIT

    if manga_id is not None and conn.execute("SELECT 1 FROM manga WHERE manga_id = ?", (manga_id,)).fetchone() is None:
        raise MangaNotFoundException

    target = "COUNT(*)" if counting else "m.*"
    query = f"SELECT {target} FROM manga m"

    constraints = Where()
    constraints.add("m.manga_id = ?", manga_id)
    constraints.add("m.media_type = ?", media_type)
    constraints.add("m.status = ?", status)
    constraints.add("m.mean_score >= ?", min_mean)
    constraints.add("m.mean_score <= ?", max_mean)
    constraints.add("m.manga_id IN (SELECT manga_id FROM manga_genres WHERE genre_id IN ({}))".format(", ".join("?" for genre in genres)), genres)

    if not(constraints.empty()):
        query += constraints.sql()

    if counting:
        return conn.execute(query, tuple(constraints.params)).fetchone()[0]

    query += " ORDER BY m.manga_id"
    if limit is not None:
        query += " LIMIT ?"
        constraints.params.append(limit)

    if offset is not None:
        query += " OFFSET ?"
        constraints.params.append(offset)

    mangas = [dict(manga) for manga in conn.execute(query, tuple(constraints.params)).fetchall()]

    if full:
        mangas_per_id = {manga["manga_id"] : manga for manga in mangas}
        manga_ids = list(mangas_per_id)
        for manga in mangas:
            manga["genres"] = []
        for genre in conn.execute(f"""SELECT mg.manga_id, mg.genre_id, g.genre_name FROM manga_genres mg LEFT JOIN genres g ON g.genre_id = mg.genre_id
                                      WHERE mg.manga_id IN ({", ".join("?" for manga_id in manga_ids)}) ORDER BY mg.genre_id""", manga_ids).fetchall():
            mangas_per_id[genre["manga_id"]]["genres"].append({"genre_id" : genre["genre_id"], "genre_name" : genre["genre_name"]})

    return mangas

def search_manga(conn, string:str, limit:int=15):
    """
    Method to query for a manga title. The search query is currently really naïve.

    The search manga currently uses a naïve search (assuming that the string isn't complete and in the middle of the string searched.)
    Titles are searched in order (title, then title_english, then title_other): the first one matching returns.

    :param string: string of characters inputed to search for a manga
    :type string: str

    :param limit: numerical limit for the likely answers
    :type limit: int

    :return: List of the n most likely answers (n=limit)
    :rtype: list
    """
    escaped = string.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    params = (f"%{escaped}%", limit)
    for title_type in ["title", "title_english", "title_other"]:
        req = f"SELECT manga_id, title FROM manga WHERE {title_type} LIKE ? ESCAPE '\\' ORDER BY manga_id LIMIT ?"
        output = conn.execute(req, params).fetchall()

        if output != []:
            return [{'title' : manga[1], 'manga_id' : manga[0]} for manga in output]
    return []

def search_user(conn, string:str, limit:int=15):
    """
    Method to query for a username. The search query is currently really naïve.

    The search uses a naïve search (assuming that the string isn't complete and in the middle of the string searched.)

    :param string: string of characters inputed to search for a user
    :type string: str

    :param limit: numerical limit for the likely answers
    :type limit: int

    :return: List of the n most likely answers (n=limit)
    :rtype: list
    """
    escaped = string.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    params = (f"%{escaped}%", limit)
    req = "SELECT username FROM users WHERE username LIKE ? ESCAPE '\\' ORDER BY user_id LIMIT ?"

    rows = conn.execute(req, params).fetchall()

    return [row[0] for row in rows]

if __name__ == "__main__":
    conn = sqlite3.connect("file:{}?mode=ro".format(param["DB_PATH"]), uri=True)
    conn.row_factory = sqlite3.Row
    print(query_manga(conn, counting=True))
    conn.close()
