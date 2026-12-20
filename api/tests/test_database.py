"""
    Tests of the query methods of api.database on the small fixture dataset (fixtures/test_data.json):

    users   : 115 User1 (F, 1972), 282 User4 (M, 2005, France), 755 User8 (F, 1970), 760 User3 (M, 1984)
    entries : 9 entries over 9 manga, manga 1 (Monster) is in nobody's list
    genres  : the 23 genres of these 10 manga
"""
import sqlite3

import pytest

from api import database as db
from api.tests.conftest import conn, data
from api.database import (
    GenreNotFoundException,
    MangaNotFoundException,
    UserNotFoundException,
    Where,
    query_genres,
    query_manga,
    query_ratings,
    query_users,
    search_manga,
    search_user,
)

ALL_USER_IDS = [115, 282, 755, 760]
# Columns of the entries table: plain entries must hold these only, never columns of the joined tables
ENTRY_COLUMNS = ["user_id", "manga_id", "status", "read_chapters", "score", "start_date_string", "end_date_string", "scraped_at"]
ALL_MANGA_IDS = [1, 2, 3866, 75989, 91941, 104565, 107500, 112236, 127699, 146914]


def user_ids(users):
    return [u["user_id"] for u in users]

def manga_ids(mangas):
    return [m["manga_id"] for m in mangas]

def entry_keys(entries):
    return [(e["user_id"], e["manga_id"]) for e in entries]

def manga_with_genres(data, genres):
    """ ids of the manga of the fixture having at least one of the genres """
    return {row["manga_id"] for row in data["manga_genres"] if row["genre_id"] in genres}

def genres_of(data, manga_id):
    return sorted(row["genre_id"] for row in data["manga_genres"] if row["manga_id"] == manga_id)


class TestConnectivity:
    def test_get_db_connects_to_configured_database(self, conn):
        assert conn.execute("SELECT 1").fetchone()[0] == 1
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"users", "entries", "manga", "genres", "manga_genres"} <= tables

    def test_get_db_rows_are_accessible_by_name(self, conn):
        row = conn.execute("SELECT username FROM users WHERE user_id = 115").fetchone()
        assert row["username"] == "User1"

    def test_get_db_is_read_only(self, conn):
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            conn.execute("INSERT INTO genres (genre_id, genre_name) VALUES (1000, 'Test')")

    def test_get_db_closes_connection(self):
        gen = db.get_db()
        connection = next(gen)
        gen.close()
        with pytest.raises(sqlite3.ProgrammingError):
            connection.execute("SELECT 1")

    def test_get_db_missing_database(self, monkeypatch, tmp_path):
        monkeypatch.setitem(db.param, "DB_PATH", tmp_path / "missing.db")
        with pytest.raises(sqlite3.OperationalError):
            next(db.get_db())


class TestHelpers:
    def test_where_ignores_none_and_empty_lists(self):
        where = Where()
        where.add("a = ?", None)
        where.add("b IN (?)", [])
        assert where.empty()

    def test_where_keeps_falsy_values(self):
        where = Where()
        where.add("a >= ?", 0)
        assert where.sql() == " WHERE a >= ?"
        assert where.parameters() == [0]

    def test_where_joins_clauses_and_flattens_lists(self):
        where = Where()
        where.add("a = ?", 1)
        where.add("b IN (?, ?)", [2, 3])
        assert where.sql() == " WHERE a = ? AND b IN (?, ?)"
        assert where.parameters() == [1, 2, 3]


class TestOffsetWithoutLimit:
    """ An offset given without a limit falls back on OFFSET_DEFAULT_LIMIT (100), lowered to 1 here to see it """

    @pytest.mark.parametrize(("query", "key", "expected"), [
        (query_users, "user_id", [282]),
        (query_ratings, "user_id", [115]),   # 2nd entry: (115, 104565)
        (query_manga, "manga_id", [2]),
    ])
    def test_default_limit_applied(self, conn, monkeypatch, query, key, expected):
        monkeypatch.setattr(db, "OFFSET_DEFAULT_LIMIT", 1)
        assert [row[key] for row in query(conn, offset=1)] == expected

    @pytest.mark.parametrize("query", [query_users, query_ratings, query_manga])
    def test_no_limit_without_offset(self, conn, monkeypatch, query):
        monkeypatch.setattr(db, "OFFSET_DEFAULT_LIMIT", 1)
        assert len(query(conn)) > 1 # without offset nothing is limited

    def test_default_value(self):
        assert db.OFFSET_DEFAULT_LIMIT == 100


class TestQueryUsers:
    def test_all_users(self, conn, data):
        users = query_users(conn)
        assert user_ids(users) == ALL_USER_IDS
        assert set(users[0].keys()) == set(data["users"][0].keys()) | {"scraped_at"}

    def test_counting(self, conn):
        assert query_users(conn, counting=True) == 4

    def test_username(self, conn):
        users = query_users(conn, username="User4")
        assert len(users) == 1
        assert users[0]["user_id"] == 282
        assert users[0]["location"] == "France"

    def test_unknown_username(self, conn):
        with pytest.raises(UserNotFoundException):
            query_users(conn, username="Nobody")

    @pytest.mark.parametrize(("filters", "expected"), [
        ({"gender": "Female"}, [115, 755]),
        ({"location": "France"}, [282]),
        ({"min_birthday": 1972, "max_birthday": 1984}, [115, 760]),
        ({"min_entries": 2}, [115, 282, 760]),
        ({"max_entries": 1}, [755]),
        ({"gender": "Unknown"}, []),
    ])
    def test_user_filters(self, conn, filters, expected):
        assert user_ids(query_users(conn, **filters)) == expected
        assert query_users(conn, counting=True, **filters) == len(expected)

    @pytest.mark.parametrize(("filters", "expected"), [
        ({"manga_id": 2}, [282]),
        ({"manga_id": 1}, []),
        ({"min_score": 9}, [282, 755, 760]),
        ({"max_score": 7}, [282]),
        ({"min_score": 0}, [282, 755, 760]), # 0 is falsy but must still trigger the join
        ({"status": "Completed"}, [115, 760]),
        ({"gender": "Male", "status": "Reading"}, [282, 760]),
    ])
    def test_entries_join(self, conn, filters, expected):
        assert user_ids(query_users(conn, **filters)) == expected
        assert query_users(conn, counting=True, **filters) == len(expected)

    @pytest.mark.parametrize(("genres", "expected"), [
        ([55], [115]),            # Delinquents: Tokyo Revengers only
        ([24], [282, 760]),       # Sci-Fi
        ([55, 24], [115, 282, 760]), # genres are combined with OR
        ([8], [282, 760]),        # Drama: User4 and User3 have several drama entries, each user is returned once
        ([999], []),
    ])
    def test_genres_join(self, conn, genres, expected):
        assert user_ids(query_users(conn, genres=genres)) == expected
        assert query_users(conn, genres=genres, counting=True) == len(expected)

    def test_genres_and_score_apply_to_same_entry(self, conn):
        # User8 rated Kuroshitsuji (Mythology) 9, User3 rated nothing with Mythology
        assert user_ids(query_users(conn, genres=[6], min_score=9)) == [755]
        assert user_ids(query_users(conn, genres=[8], min_score=9)) == [282, 760]

    def test_order_by_rating(self, conn):
        # number of entries: User3 4, User1 2, User4 2, User8 1 (ties by user_id)
        assert user_ids(query_users(conn, order_by_rating=True)) == [760, 115, 282, 755]

    def test_order_by_rating_with_limit(self, conn):
        assert user_ids(query_users(conn, order_by_rating=True, limit=2)) == [760, 115]

    @pytest.mark.parametrize(("limit", "offset", "expected"), [
        (2, None, [115, 282]),
        (2, 2, [755, 760]),
        (None, 3, [760]), # OFFSET without LIMIT
        (0, None, []),
        (10, 10, []),
    ])
    def test_pagination(self, conn, limit, offset, expected):
        assert user_ids(query_users(conn, limit=limit, offset=offset)) == expected

    def test_counting_ignores_pagination(self, conn):
        assert query_users(conn, limit=1, offset=1, counting=True) == 4


class TestQueryRatings:
    def test_all_entries(self, conn, data):
        entries = query_ratings(conn)
        expected = sorted((e["user_id"], e["manga_id"]) for e in data["entries"])
        assert entry_keys(entries) == expected
        assert list(entries[0].keys()) == ENTRY_COLUMNS

    def test_counting(self, conn, data):
        assert query_ratings(conn, counting=True) == len(data["entries"])

    def test_username(self, conn):
        entries = query_ratings(conn, username="User3")
        assert manga_ids(entries) == [107500, 112236, 127699, 146914]
        assert {e["user_id"] for e in entries} == {760}

    def test_unknown_username(self, conn):
        with pytest.raises(UserNotFoundException):
            query_ratings(conn, username="Nobody")

    def test_manga_id(self, conn):
        assert entry_keys(query_ratings(conn, manga_id=2)) == [(282, 2)]

    def test_manga_without_entries(self, conn):
        assert query_ratings(conn, manga_id=1) == []
        assert query_ratings(conn, manga_id=1, counting=True) == 0

    def test_unknown_manga(self, conn):
        with pytest.raises(MangaNotFoundException):
            query_ratings(conn, manga_id=999999)

    @pytest.mark.parametrize(("filters", "expected"), [
        ({"min_score": 8, "max_score": 8}, [(760, 107500), (760, 146914)]),
        ({"status": "Completed"}, [(115, 104565), (760, 127699)]),
        ({"username": "User4", "min_score": 8}, [(282, 2)]),
        ({"manga_id": 2, "status": "Reading"}, []),
    ])
    def test_entry_filters(self, conn, filters, expected):
        assert entry_keys(query_ratings(conn, **filters)) == expected
        assert query_ratings(conn, counting=True, **filters) == len(expected)

    @pytest.mark.parametrize(("filters", "expected_users"), [
        ({"gender": "Female"}, {115, 755}),
        ({"location": "France"}, {282}),
        ({"min_birthday": 1980}, {282, 760}),
        ({"max_birthday": 1971}, {755}),
        ({"min_entries": 4}, {760}),
        ({"max_entries": 1}, {755}),
    ])
    def test_users_join(self, conn, data, filters, expected_users):
        entries = query_ratings(conn, **filters)
        expected = sorted((e["user_id"], e["manga_id"]) for e in data["entries"] if e["user_id"] in expected_users)
        assert entry_keys(entries) == expected
        assert list(entries[0].keys()) == ENTRY_COLUMNS # joined columns aren't returned
        assert query_ratings(conn, counting=True, **filters) == len(expected)

    @pytest.mark.parametrize(("filters", "expected"), [
        ({"media_type": "Manhwa"}, [(760, 127699)]),
        ({"publishing_status": "Discontinued"}, [(760, 112236)]),
        ({"min_mean": 8.5}, [(282, 2), (282, 91941)]),
        ({"max_mean": 7.5}, [(760, 107500), (760, 127699), (760, 146914)]),
        ({"min_mean": 8, "publishing_status": "Publishing", "gender": "Female"}, [(755, 3866)]),
    ])
    def test_manga_join(self, conn, filters, expected):
        entries = query_ratings(conn, **filters)
        assert entry_keys(entries) == expected
        assert list(entries[0].keys()) == ENTRY_COLUMNS
        assert query_ratings(conn, counting=True, **filters) == len(expected)

    def test_entry_status_not_shadowed_by_manga_status(self, conn):
        # Berserk is "Publishing", User4's entry is "Dropped"
        entries = query_ratings(conn, manga_id=2, publishing_status="Publishing")
        assert entries[0]["status"] == "Dropped"

    @pytest.mark.parametrize("genres", [[24], [8], [1, 2], [55, 24], [999]])
    def test_genres(self, conn, data, genres):
        matching = manga_with_genres(data, genres)
        expected = sorted((e["user_id"], e["manga_id"]) for e in data["entries"] if e["manga_id"] in matching)
        entries = query_ratings(conn, genres=genres)
        assert entry_keys(entries) == expected # each entry returned once, even if its manga has several of the genres
        assert query_ratings(conn, genres=genres, counting=True) == len(expected)

    def test_genres_with_username(self, conn):
        assert manga_ids(query_ratings(conn, username="User3", genres=[8])) == [112236, 127699, 146914]

    def test_genres_with_pagination(self, conn):
        # Drama entries: (282, 2), (282, 91941), (760, 112236), (760, 127699), (760, 146914)
        assert entry_keys(query_ratings(conn, genres=[8], limit=2, offset=1)) == [(282, 91941), (760, 112236)]

    def test_full(self, conn, data):
        entries = query_ratings(conn, username="User4", full=True)
        assert len(entries) == 2
        berserk = entries[0]
        assert set(berserk.keys()) == (set(ENTRY_COLUMNS) - {"manga_id"}) | {"manga"}
        assert berserk["user_id"] == 282
        assert berserk["status"] == "Dropped"
        assert berserk["score"] == 9

        manga = berserk["manga"]
        manga_data = next(m for m in data["manga"] if m["manga_id"] == 2)
        assert manga["manga_id"] == 2
        assert manga["title"] == "Berserk"
        # every column of the manga table is returned, with its genres
        assert set(manga.keys()) == set(manga_data.keys()) | {"genres"}
        assert all(manga[col] == value for col, value in manga_data.items() if col != "synopsis")
        assert [g["genre_id"] for g in manga["genres"]] == genres_of(data, 2)
        genre_names = {g["genre_id"]: g["genre_name"] for g in data["genres"]}
        assert all(g["genre_name"] == genre_names[g["genre_id"]] for g in manga["genres"])

    def test_full_with_genres_keeps_every_genre_of_the_manga(self, conn, data):
        entries = query_ratings(conn, username="User4", genres=[24], full=True) # only Made in Abyss is Sci-Fi
        assert [e["manga"]["manga_id"] for e in entries] == [91941]
        assert [g["genre_id"] for g in entries[0]["manga"]["genres"]] == genres_of(data, 91941)

    def test_full_pagination(self, conn):
        entries = query_ratings(conn, username="User3", full=True, limit=2, offset=1)
        assert [e["manga"]["manga_id"] for e in entries] == [112236, 127699]

    @pytest.mark.parametrize("page_size", [1, 2, 4])
    def test_pages_cover_every_entry(self, conn, page_size):
        total = query_ratings(conn, counting=True)
        pages = []
        for offset in range(0, total, page_size):
            pages += entry_keys(query_ratings(conn, limit=page_size, offset=offset))
        assert pages == entry_keys(query_ratings(conn))

    def test_offset_without_limit(self, conn):
        assert entry_keys(query_ratings(conn, offset=7)) == [(760, 127699), (760, 146914)]

    def test_counting_ignores_pagination(self, conn, data):
        assert query_ratings(conn, limit=1, offset=3, counting=True) == len(data["entries"])


class TestQueryGenres:
    def test_all_genres(self, conn, data):
        assert query_genres(conn) == sorted(data["genres"], key=lambda g: g["genre_id"])

    def test_counting(self, conn, data):
        assert query_genres(conn, counting=True) == len(data["genres"])

    def test_genre_id(self, conn):
        assert query_genres(conn, genre_id=8) == [{"genre_id": 8, "genre_name": "Drama"}]
        assert query_genres(conn, genre_id=8, counting=True) == 1

    def test_unknown_genre(self, conn):
        with pytest.raises(GenreNotFoundException):
            query_genres(conn, genre_id=999)
        with pytest.raises(GenreNotFoundException):
            query_genres(conn, genre_id=999, counting=True)


class TestQueryManga:
    def test_all_manga(self, conn):
        mangas = query_manga(conn)
        assert manga_ids(mangas) == ALL_MANGA_IDS
        assert "genres" not in mangas[0]

    def test_counting(self, conn):
        assert query_manga(conn, counting=True) == len(ALL_MANGA_IDS)

    def test_manga_id(self, conn):
        mangas = query_manga(conn, manga_id=2)
        assert len(mangas) == 1
        assert mangas[0]["title"] == "Berserk"
        assert query_manga(conn, manga_id=2, counting=True) == 1

    def test_unknown_manga(self, conn):
        with pytest.raises(MangaNotFoundException):
            query_manga(conn, manga_id=999999)
        with pytest.raises(MangaNotFoundException):
            query_manga(conn, manga_id=999999, counting=True)

    @pytest.mark.parametrize(("filters", "expected"), [
        ({"media_type": "Manhwa"}, [127699]),
        ({"status": "Publishing"}, [2, 3866, 91941, 107500]),
        ({"min_mean": 9}, [1, 2]),
        ({"max_mean": 7.5}, [107500, 127699, 146914]),
        ({"min_mean": 7.5, "max_mean": 8, "status": "Finished"}, [75989, 104565]),
        ({"media_type": "Novel"}, []),
    ])
    def test_filters(self, conn, filters, expected):
        assert manga_ids(query_manga(conn, **filters)) == expected
        assert query_manga(conn, counting=True, **filters) == len(expected)

    @pytest.mark.parametrize("genres", [[8], [1, 2], [55], [999]])
    def test_genres(self, conn, data, genres):
        expected = sorted(manga_with_genres(data, genres))
        assert manga_ids(query_manga(conn, genres=genres)) == expected # each manga once, even with several matching genres
        assert query_manga(conn, genres=genres, counting=True) == len(expected)

    def test_genres_with_other_filters(self, conn):
        assert manga_ids(query_manga(conn, genres=[8], status="Publishing")) == [2, 91941]

    def test_genres_with_pagination(self, conn):
        # Drama: 1, 2, 91941, 112236, 127699, 146914 (the limit applies to manga, not to manga x genre rows)
        assert manga_ids(query_manga(conn, genres=[8], limit=2)) == [1, 2]
        assert manga_ids(query_manga(conn, genres=[8], limit=2, offset=2)) == [91941, 112236]

    def test_full(self, conn, data):
        mangas = query_manga(conn, manga_id=3866, full=True)
        assert len(mangas) == 1
        genre_names = {g["genre_id"]: g["genre_name"] for g in data["genres"]}
        assert mangas[0]["genres"] == [{"genre_id": gid, "genre_name": genre_names[gid]} for gid in genres_of(data, 3866)]

    def test_full_with_genres_keeps_every_genre_of_the_manga(self, conn, data):
        mangas = query_manga(conn, genres=[55], full=True)
        assert manga_ids(mangas) == [104565]
        assert [g["genre_id"] for g in mangas[0]["genres"]] == genres_of(data, 104565)

    def test_full_list(self, conn, data):
        mangas = query_manga(conn, full=True)
        assert manga_ids(mangas) == ALL_MANGA_IDS
        for manga in mangas:
            assert [g["genre_id"] for g in manga["genres"]] == genres_of(data, manga["manga_id"])

    @pytest.mark.parametrize(("limit", "offset", "expected"), [
        (3, None, [1, 2, 3866]),
        (3, 8, [127699, 146914]),
        (None, 9, [146914]),
    ])
    def test_pagination(self, conn, limit, offset, expected):
        assert manga_ids(query_manga(conn, limit=limit, offset=offset)) == expected


class TestSearch:
    @pytest.mark.parametrize(("q", "expected"), [
        ("berserk", [{"title": "Berserk", "manga_id": 2}]),            # title, case insensitive
        ("black butler", [{"title": "Kuroshitsuji", "manga_id": 3866}]), # falls back on the english title
        ("黒執事", [{"title": "Kuroshitsuji", "manga_id": 3866}]),       # then on the other title
        ("%", []),                                                       # wildcards are escaped
        ("_", []),
        ("nothing like this", []),
    ])
    def test_search_manga(self, conn, q, expected):
        assert search_manga(conn, q) == expected

    def test_search_manga_limit(self, conn):
        # "er" is in Monster, Berserk, Boku no Hero Academia, ...
        assert search_manga(conn, "er", limit=2) == [{"title": "Monster", "manga_id": 1}, {"title": "Berserk", "manga_id": 2}]

    @pytest.mark.parametrize(("q", "limit", "expected"), [
        ("User", 15, ["User1", "User4", "User8", "User3"]),
        ("user1", 15, ["User1"]),
        ("User", 2, ["User1", "User4"]),
        ("_", 15, []),
        ("", 15, ["User1", "User4", "User8", "User3"]),
    ])
    def test_search_user(self, conn, q, limit, expected):
        assert search_user(conn, q, limit) == expected
