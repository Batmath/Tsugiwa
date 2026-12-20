"""
    Tests of the API endpoints (responses and status codes) on the small fixture dataset (fixtures/test_data.json).
"""
import pytest

from api import database as db
from api.tests.conftest import client, data

ALL_USER_IDS = [115, 282, 755, 760]
ALL_MANGA_IDS = [1, 2, 3866, 75989, 91941, 104565, 107500, 112236, 127699, 146914]
ENTRY_KEYS = {"user_id", "manga_id", "status", "read_chapters", "score", "start_date_string", "end_date_string", "scraped_at"}
FULL_ENTRY_KEYS = (ENTRY_KEYS - {"manga_id"}) | {"manga"}


def get_data(client, url, status_code=200):
    response = client.get(url)
    assert response.status_code == status_code, response.text
    return response.json()["data"]


class TestConnectivity:
    def test_health(self, client):
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}

    def test_progress(self, client, data):
        response = client.get("/progress")
        assert response.status_code == 200
        assert response.json() == {"users": len(data["users"]), "ratings": len(data["entries"])}

    @pytest.mark.parametrize("url", ["/health", "/progress", "/users/", "/entries/", "/genres/", "/mangas/", "/mangas/2"])
    def test_database_unreachable(self, client, monkeypatch, tmp_path, url):
        monkeypatch.setitem(db.param, "DB_PATH", tmp_path / "missing.db")
        response = client.get(url)
        assert response.status_code == 500
        assert response.json() == {"detail": "Server error encountered, try again"}

    def test_unknown_route(self, client):
        assert client.get("/unknown").status_code == 404

    def test_method_not_allowed(self, client):
        assert client.post("/health").status_code == 405

    def test_openapi_schema(self, client):
        response = client.get("/openapi.json")
        assert response.status_code == 200
        assert {"/users/", "/entries/", "/genres/", "/mangas/"} <= set(response.json()["paths"])


class TestUsersEndpoints:
    def test_get_users(self, client):
        users = get_data(client, "/users/")
        assert [u["user_id"] for u in users] == ALL_USER_IDS
        assert {"user_id", "username", "gender", "birthday", "location", "entries", "scraped_at"} == set(users[0])

    def test_get_users_counting(self, client):
        assert get_data(client, "/users/?counting=true") == 4

    @pytest.mark.parametrize(("query", "expected"), [
        ("gender=Female", [115, 755]),
        ("location=France", [282]),
        ("min_birthday=1972&max_birthday=1984", [115, 760]),
        ("min_entries=2&max_entries=2", [115, 282]),
        ("manga_id=2", [282]),
        ("min_score=9", [282, 755, 760]),
        ("max_score=7", [282]),
        ("status=Completed", [115, 760]),
        ("genres=24", [282, 760]),
        ("genres=55,24", [115, 282, 760]),
        ("genres=8&min_score=9&gender=Male", [282, 760]),
        ("order_by_rating=true", [760, 115, 282, 755]),
        ("limit=2&offset=1", [282, 755]),
        ("limit=0", []),
        ("gender=Unknown", []),
    ])
    def test_get_users_parameters(self, client, query, expected):
        assert [u["user_id"] for u in get_data(client, f"/users/?{query}")] == expected

    def test_get_users_manga_counting(self, client):
        # used by the manga page of the dashboard
        assert get_data(client, "/users/?manga_id=2&counting=true") == 1
        assert get_data(client, "/users/?genres=8&counting=true") == 2

    @pytest.mark.parametrize("query", [
        "genres=abc", "genres=1,a", "limit=-1", "offset=-1", "limit=abc", "manga_id=abc", "min_score=high", "counting=maybe",
    ])
    def test_get_users_invalid_parameters(self, client, query):
        response = client.get(f"/users/?{query}")
        assert response.status_code == 422
        assert "detail" in response.json()

    def test_get_user(self, client):
        user = get_data(client, "/users/User4")
        assert user["user_id"] == 282
        assert user["username"] == "User4"
        assert user["gender"] == "Male"

    def test_get_unknown_user(self, client):
        response = client.get("/users/Nobody")
        assert response.status_code == 404
        assert response.json() == {"detail": "Error when fetching user : username not found."}

    @pytest.mark.parametrize(("query", "expected"), [
        ("q=User", ["User1", "User4", "User8", "User3"]),
        ("q=user8", ["User8"]),
        ("q=User&limit=2", ["User1", "User4"]),
        ("q=%25", []),
        ("q=Nobody", []),
    ])
    def test_search_user(self, client, query, expected):
        assert get_data(client, f"/users/search?{query}") == expected

    def test_search_user_invalid_limit(self, client):
        assert client.get("/users/search?q=User&limit=-1").status_code == 422


class TestEntriesEndpoints:
    def test_get_entries(self, client, data):
        entries = get_data(client, "/entries/")
        assert len(entries) == len(data["entries"])
        assert set(entries[0]) == ENTRY_KEYS

    def test_get_entries_counting(self, client, data):
        assert get_data(client, "/entries/?counting=true") == len(data["entries"])

    @pytest.mark.parametrize(("query", "expected"), [
        ("min_score=8&max_score=8", [(760, 107500), (760, 146914)]),
        ("status=Completed", [(115, 104565), (760, 127699)]),
        ("gender=Female&status=Reading", [(115, 75989), (755, 3866)]),
        ("location=France", [(282, 2), (282, 91941)]),
        ("min_birthday=1980&min_score=9", [(282, 2), (760, 127699)]),
        ("min_entries=4&max_entries=4&status=Reading", [(760, 107500), (760, 146914)]),
        ("genres=24", [(282, 91941), (760, 146914)]),
        ("genres=1,2", [(115, 75989), (115, 104565), (282, 2), (282, 91941), (755, 3866), (760, 112236)]),
        ("genres=8&limit=2&offset=1", [(282, 91941), (760, 112236)]),
        ("offset=7", [(760, 127699), (760, 146914)]),
        ("genres=999", []),
    ])
    def test_get_entries_parameters(self, client, query, expected):
        assert [(e["user_id"], e["manga_id"]) for e in get_data(client, f"/entries/?{query}")] == expected

    def test_get_entries_counting_with_genres(self, client):
        assert get_data(client, "/entries/?genres=8&counting=true") == 5

    @pytest.mark.parametrize("query", ["genres=abc", "limit=-5", "offset=-1", "min_score=abc"])
    def test_get_entries_invalid_parameters(self, client, query):
        assert client.get(f"/entries/?{query}").status_code == 422

    def test_get_manga_entries(self, client):
        entries = get_data(client, "/entries/manga/2")
        assert [(e["user_id"], e["manga_id"]) for e in entries] == [(282, 2)]
        assert set(entries[0]) == ENTRY_KEYS

    @pytest.mark.parametrize(("query", "expected"), [
        ("counting=true", 1),
        ("counting=true&min_score=1", 1),
        ("counting=true&gender=Female", 0),
        ("counting=true&status=Reading", 0),
    ])
    def test_get_manga_entries_counting(self, client, query, expected):
        assert get_data(client, f"/entries/manga/2?{query}") == expected

    def test_get_manga_entries_trailing_slash(self, client):
        # the dashboard calls /entries/manga/{id}/?...: the redirect must lead to the same response
        assert get_data(client, "/entries/manga/2/?counting=true&min_score=1") == 1

    def test_get_manga_entries_manga_without_entries(self, client):
        assert get_data(client, "/entries/manga/1") == []

    def test_get_manga_entries_unknown_manga(self, client):
        response = client.get("/entries/manga/999999")
        assert response.status_code == 404
        assert response.json() == {"detail": "Error when fetching entries : Manga id couldn't be found."}

    @pytest.mark.parametrize("url", ["/entries/manga/abc", "/entries/manga/2?limit=-1", "/entries/manga/2?min_score=abc"])
    def test_get_manga_entries_invalid_parameters(self, client, url):
        assert client.get(url).status_code == 422

    @pytest.mark.parametrize(("query", "expected"), [
        ("", [107500, 112236, 127699, 146914]),
        ("genres=8", [112236, 127699, 146914]),
        ("min_score=9", [127699]),
        ("status=Reading&limit=1&offset=1", [146914]),
    ])
    def test_get_user_entries(self, client, query, expected):
        entries = get_data(client, f"/entries/user/User3?{query}")
        assert [e["manga_id"] for e in entries] == expected

    def test_get_user_entries_counting(self, client):
        assert get_data(client, "/entries/user/User3?counting=true") == 4
        assert get_data(client, "/entries/user/User3?counting=true&genres=8") == 3

    def test_get_user_entries_unknown_user(self, client):
        response = client.get("/entries/user/Nobody")
        assert response.status_code == 404
        assert response.json() == {"detail": "Error when fetching entries : User couldn't be found."}

    def test_get_user_entries_invalid_genres(self, client):
        assert client.get("/entries/user/User3?genres=drama").status_code == 422

    def test_get_full_user_entries(self, client, data):
        entries = get_data(client, "/entries/user/User4/full")
        assert len(entries) == 2
        assert all(set(e) == FULL_ENTRY_KEYS for e in entries)
        berserk = entries[0]
        assert berserk["status"] == "Dropped"
        assert berserk["manga"]["manga_id"] == 2
        assert berserk["manga"]["title"] == "Berserk"
        assert berserk["manga"]["mean_score"] == 9.46
        manga_columns = set(data["manga"][0]) # every column of the manga table is returned
        assert set(berserk["manga"]) == manga_columns | {"genres"}
        expected_genres = sorted(row["genre_id"] for row in data["manga_genres"] if row["manga_id"] == 2)
        assert [g["genre_id"] for g in berserk["manga"]["genres"]] == expected_genres
        assert {"genre_id": 1, "genre_name": "Action"} in berserk["manga"]["genres"]

    def test_get_full_user_entries_with_genres(self, client, data):
        entries = get_data(client, "/entries/user/User4/full?genres=24")
        assert [e["manga"]["manga_id"] for e in entries] == [91941]
        # the filter selects the entries, every genre of the manga is still returned
        expected_genres = sorted(row["genre_id"] for row in data["manga_genres"] if row["manga_id"] == 91941)
        assert [g["genre_id"] for g in entries[0]["manga"]["genres"]] == expected_genres

    def test_get_full_user_entries_unknown_user(self, client):
        assert client.get("/entries/user/Nobody/full").status_code == 404

    @pytest.mark.parametrize("query", ["genres=x", "limit=-1", "offset=-1"])
    def test_get_full_user_entries_invalid_parameters(self, client, query):
        assert client.get(f"/entries/user/User4/full?{query}").status_code == 422


class TestGenresEndpoints:
    def test_get_genres(self, client, data):
        genres = get_data(client, "/genres/")
        assert genres == sorted(data["genres"], key=lambda g: g["genre_id"])

    def test_get_genres_counting(self, client, data):
        assert get_data(client, "/genres/?counting=true") == len(data["genres"])

    def test_get_genre(self, client):
        assert get_data(client, "/genres/8") == [{"genre_id": 8, "genre_name": "Drama"}]
        assert get_data(client, "/genres/8?counting=true") == 1

    def test_get_unknown_genre(self, client):
        response = client.get("/genres/999")
        assert response.status_code == 404
        assert response.json() == {"detail": "Error when fetching genre : genre id couldn't be found."}

    @pytest.mark.parametrize("url", ["/genres/abc", "/genres/?counting=maybe"])
    def test_get_genres_invalid_parameters(self, client, url):
        assert client.get(url).status_code == 422


class TestMangaEndpoints:
    def test_get_mangas(self, client):
        mangas = get_data(client, "/mangas/")
        assert [m["manga_id"] for m in mangas] == ALL_MANGA_IDS
        assert "genres" not in mangas[0]

    def test_get_mangas_counting(self, client):
        assert get_data(client, "/mangas/?counting=true") == len(ALL_MANGA_IDS)

    @pytest.mark.parametrize(("query", "expected"), [
        ("media_type=Manhwa", [127699]),
        ("status=Publishing", [2, 3866, 91941, 107500]),
        ("min_mean=9", [1, 2]),
        ("max_mean=7.5", [107500, 127699, 146914]),
        ("genres=8", [1, 2, 91941, 112236, 127699, 146914]),
        ("genres=1,2", [2, 3866, 75989, 91941, 104565, 112236]),
        ("genres=8&status=Publishing", [2, 91941]),
        ("genres=8&limit=2&offset=2", [91941, 112236]),
        ("limit=3", [1, 2, 3866]),
        ("media_type=Novel", []),
    ])
    def test_get_mangas_parameters(self, client, query, expected):
        assert [m["manga_id"] for m in get_data(client, f"/mangas/?{query}")] == expected

    def test_get_mangas_counting_with_genres(self, client):
        assert get_data(client, "/mangas/?genres=8&counting=true") == 6

    def test_get_mangas_full(self, client, data):
        mangas = get_data(client, "/mangas/?genres=55&full=true")
        assert [m["manga_id"] for m in mangas] == [104565]
        expected_genres = sorted(row["genre_id"] for row in data["manga_genres"] if row["manga_id"] == 104565)
        assert [g["genre_id"] for g in mangas[0]["genres"]] == expected_genres

    @pytest.mark.parametrize("query", ["genres=abc", "limit=-1", "offset=-1", "min_mean=high", "full=maybe"])
    def test_get_mangas_invalid_parameters(self, client, query):
        assert client.get(f"/mangas/?{query}").status_code == 422

    def test_get_manga(self, client):
        mangas = get_data(client, "/mangas/2")
        assert len(mangas) == 1
        assert mangas[0]["title"] == "Berserk"
        assert get_data(client, "/mangas/2?counting=true") == 1

    def test_get_manga_full(self, client):
        mangas = get_data(client, "/mangas/3866/full")
        assert mangas[0]["manga_id"] == 3866
        assert {"genre_id": 37, "genre_name": "Supernatural"} in mangas[0]["genres"]

    @pytest.mark.parametrize("url", ["/mangas/999999", "/mangas/999999/full", "/mangas/999999?counting=true"])
    def test_get_unknown_manga(self, client, url):
        response = client.get(url)
        assert response.status_code == 404
        assert response.json() == {"detail": "Manga id could not be found"}

    @pytest.mark.parametrize("url", ["/mangas/abc", "/mangas/abc/full"])
    def test_get_manga_invalid_id(self, client, url):
        assert client.get(url).status_code == 422

    @pytest.mark.parametrize(("query", "expected"), [
        ("q=berserk", [{"title": "Berserk", "manga_id": 2}]),
        ("q=Talentless", [{"title": "Munou na Nana", "manga_id": 107500}]),
        ("q=er&limit=2", [{"title": "Monster", "manga_id": 1}, {"title": "Berserk", "manga_id": 2}]),
        ("q=%25", []),
        ("q=nothing+like+this", []),
    ])
    def test_search_manga(self, client, query, expected):
        assert get_data(client, f"/mangas/search?{query}") == expected

    def test_search_manga_invalid_limit(self, client):
        assert client.get("/mangas/search?q=a&limit=-1").status_code == 422
