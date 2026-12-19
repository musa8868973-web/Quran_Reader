import pytest

from app.textnorm import arabic_key, normalize


# ---------------------------------------------------------------- text normalisation
def test_normalize_strips_marks_and_unifies_letters():
    assert normalize("بِسْمِ ٱللَّهِ") == "بسم الله"
    assert normalize("کتاب") == normalize("كتاب")
    assert normalize("١٢٣") == "123"
    assert arabic_key("ٱلصِّرَٰطَ") == arabic_key("الصراط")  # khanjar alef == explicit alef


# ---------------------------------------------------------------- basics & caching
def test_health_info_lists(client):
    assert client.get("/api/health").json()["status"] == "ok"
    info = client.get("/api/info").json()
    assert info["counts"]["ayahs"] == 6236 and any(t["key"] == "ur-jalandhry" for t in info["translations"])
    assert len(client.get("/api/surahs").json()["surahs"]) == 114
    assert {t["key"] for t in client.get("/api/translations").json()["translations"]} >= {"ur-maududi", "en-sahih", "tl-latin"}


def test_etag_and_304(client):
    r = client.get("/api/surahs/112")
    assert r.headers["cache-control"].startswith("public") and r.headers["etag"]
    again = client.get("/api/surahs/112", headers={"If-None-Match": r.headers["etag"]})
    assert again.status_code == 304 and not again.content


def test_unknown_route_is_json(client):
    r = client.get("/nope")
    assert r.status_code == 404 and "error" in r.json()


# ---------------------------------------------------------------- surah / ayah
def test_surah_with_translations_and_audio(client):
    j = client.get("/api/surahs/1?translations=ur-jalandhry,en-sahih&transliteration=true&reciter=alafasy").json()
    assert j["surah"]["ayah_count"] == 7 and len(j["ayahs"]) == 7 and j["next_surah"] == 2 and j["prev_surah"] is None
    a = j["ayahs"][0]
    assert a["ref"] == "1:1" and a["translations"]["ur-jalandhry"] and a["transliteration"] and a["audio"].endswith("001001.mp3")
    assert "ur-jalandhry" in j["sources"] and j["sources"]["_arabic"]["script"] == "uthmani"


def test_default_translations_and_none(client):
    a = client.get("/api/surahs/112").json()["ayahs"][0]
    assert set(a["translations"]) == {"ur-jalandhry", "en-sahih"}
    b = client.get("/api/surahs/112?translations=none").json()["ayahs"][0]
    assert "translations" not in b


def test_range_and_script(client):
    j = client.get("/api/surahs/2?from=255&to=257&script=indopak&translations=none").json()
    assert [a["ayah"] for a in j["ayahs"]] == [255, 256, 257]
    uth = client.get("/api/surahs/2?from=255&to=255&translations=none").json()["ayahs"][0]["text"]
    assert j["ayahs"][0]["text"] != uth  # alag scripts


@pytest.mark.parametrize("url,code", [
    ("/api/surahs/0", 404), ("/api/surahs/115", 404), ("/api/surahs/2?from=300", 422), ("/api/surahs/2?from=5&to=2", 422),
    ("/api/surahs/1?translations=nope", 422), ("/api/surahs/1?reciter=nobody", 422), ("/api/surahs/1?script=comic", 422),
    ("/api/ayah/1:8", 404), ("/api/ayah/abc", 404), ("/api/ayah/7000", 404), ("/api/juz/31", 404), ("/api/page/605", 404),
])
def test_bad_requests(client, url, code):
    r = client.get(url)
    assert r.status_code == code and "error" in r.json()


def test_ayah_reference_forms(client):
    a = client.get("/api/ayah/2:255?translations=all").json()
    assert a["ayah"]["id"] == 262 and a["ayah"]["juz"] == 3 and a["ayah"]["page"] == 42 and len(a["ayah"]["translations"]) == 6
    assert a["prev"] == "2:254" and a["next"] == "2:256"
    assert client.get("/api/ayah/262").json()["ayah"]["ref"] == "2:255"
    assert client.get("/api/ayah/2.255").json()["ayah"]["id"] == 262


# ---------------------------------------------------------------- sections
def test_sections(client):
    j = client.get("/api/juz/30?translations=none").json()
    assert j["section"]["last"] == "114:6" and j["section"]["next"] is None and "114" in j["surahs"]
    p = client.get("/api/page/1?translations=none").json()
    assert p["section"]["first"] == "1:1" and p["section"]["ayah_count"] == 7
    assert client.get("/api/manzil/7?translations=none").json()["section"]["last"] == "114:6"
    assert client.get("/api/ruku/1?translations=none").json()["section"]["ayah_count"] == 7


def test_all_juz_cover_everything_once(client):
    total = sum(client.get(f"/api/juz/{n}?translations=none").json()["section"]["ayah_count"] for n in range(1, 31))
    assert total == 6236


def test_sajdas(client):
    j = client.get("/api/sajdas?translations=none").json()
    assert j["count"] == 15 and {a["sajda"] for a in j["ayahs"]} == {"recommended", "obligatory"}


# ---------------------------------------------------------------- random / day
def test_random_and_ayah_of_the_day(client):
    r = client.get("/api/random?surah=112&translations=none")
    assert r.json()["ayah"]["surah"] == 112 and r.headers["cache-control"] == "no-store"
    a = client.get("/api/ayah-of-the-day?date=2026-12-19").json()
    b = client.get("/api/ayah-of-the-day?date=2026-12-19").json()
    c = client.get("/api/ayah-of-the-day?date=2026-12-20").json()
    assert a["ayah"]["id"] == b["ayah"]["id"] and a["date"] == "2026-12-19" and 1 <= c["ayah"]["id"] <= 6236
    assert client.get("/api/ayah-of-the-day?tz=Mars/Base").status_code == 422
    assert client.get("/api/ayah-of-the-day?date=2026-13-45").status_code == 422


# ---------------------------------------------------------------- search
def test_search_by_reference(client):
    j = client.get("/api/search?q=2:255&translations=none").json()
    assert j["reference"]["id"] == 262 and j["surahs"][0]["id"] == 2 and j["total"] == 0
    assert client.get("/api/search?q=2 255&translations=none").json()["reference"]["ref"] == "2:255"
    assert client.get("/api/search?q=2:999&translations=none").json()["reference"] is None
    assert client.get("/api/search?q=112").json()["surahs"][0]["id"] == 112


@pytest.mark.parametrize("q,expected", [
    ("fatiha", 1), ("baqarah", 2), ("al baqara", 2), ("ikhlas", 112), ("yaseen", 36), ("kahf", 18), ("rahman", 55), ("mulk", 67),
    ("الفاتحة", 1), ("سورة البقرة", 2), ("الاخلاص", 112),
])
def test_surah_name_search(client, q, expected):
    assert client.get("/api/search", params={"q": q}).json()["surahs"][0]["id"] == expected


def test_surah_plus_ayah_number(client):
    j = client.get("/api/search", params={"q": "baqarah 255", "translations": "none"}).json()
    assert j["reference"]["ref"] == "2:255"
    assert client.get("/api/search", params={"q": "kahf 10", "translations": "none"}).json()["reference"]["ref"] == "18:10"


def test_arabic_search_with_and_without_diacritics(client):
    plain = client.get("/api/search", params={"q": "الصراط", "limit": 50, "translations": "none"}).json()
    marked = client.get("/api/search", params={"q": "ٱلصِّرَٰطَ", "limit": 50, "translations": "none"}).json()
    assert plain["total"] > 0 and plain["total"] == marked["total"]
    assert all("ar" in r["matched_in"] or "uthmani" in r["matched_in"] or "indopak" in r["matched_in"] for r in plain["results"])


def test_urdu_and_english_and_transliteration_search(client):
    ur = client.get("/api/search", params={"q": "رحم کرنے والا", "lang": "ur"}).json()
    assert ur["total"] > 0 and all(set(r["matched_in"]) <= {"ur-jalandhry", "ur-maududi", "ur-junagarhi", "ur-ahmedali"} for r in ur["results"])
    en = client.get("/api/search", params={"q": "mercy", "limit": 3, "translations": "en-sahih"}).json()
    assert en["total"] > 20 and len(en["results"]) == 3
    tl = client.get("/api/search", params={"q": "bismi allahi", "lang": "tl"}).json()
    assert tl["total"] > 0


def test_search_filters_and_paging(client):
    one = client.get("/api/search", params={"q": "mercy", "surah": 2, "limit": 50, "translations": "none"}).json()
    assert one["total"] > 0 and all(r["surah"] == 2 for r in one["results"])
    p1 = client.get("/api/search", params={"q": "mercy", "limit": 5, "offset": 0, "translations": "none"}).json()
    p2 = client.get("/api/search", params={"q": "mercy", "limit": 5, "offset": 5, "translations": "none"}).json()
    assert not {a["id"] for a in p1["results"]} & {a["id"] for a in p2["results"]}
    anyq = client.get("/api/search", params={"q": "mercy zzzzqq", "mode": "any", "translations": "none"}).json()
    allq = client.get("/api/search", params={"q": "mercy zzzzqq", "mode": "all", "translations": "none"}).json()
    assert anyq["total"] > 0 and allq["total"] == 0


def test_search_is_safe_against_weird_input(client):
    for q in ['"', "*", "a OR b", "NEAR(", "'; DROP TABLE ayahs;--", "\u0000", "٭٭٭", "x" * 100]:
        r = client.get("/api/search", params={"q": q})
        assert r.status_code == 200, q
    assert client.get("/api/search", params={"q": "x" * 101}).status_code == 422
    assert client.get("/api/search").status_code == 422


def test_search_limit_is_capped(client):
    assert client.get("/api/search", params={"q": "الله", "limit": 5000, "translations": "none"}).json()["limit"] == 50


def test_search_rate_limit(client, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "search_limit_per_min", 2)
    codes = [client.get("/api/search", params={"q": "mercy"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


# ---------------------------------------------------------------- audio
def test_audio_redirects(client):
    r = client.get("/api/audio/alafasy/1/2", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"].endswith("001002.mp3")
    s = client.get("/api/audio/alafasy/114", follow_redirects=False)
    assert s.status_code == 302 and s.headers["location"].endswith("/114.mp3")
    assert client.get("/api/audio/minshawi/1", follow_redirects=False).status_code == 404  # surah audio nahi hai
    assert client.get("/api/audio/ghost/1/1", follow_redirects=False).status_code == 404
    assert client.get("/api/audio/alafasy/1/9", follow_redirects=False).status_code == 404


def test_unverified_reciters_are_hidden(client, monkeypatch):
    from app import audio
    data = [dict(r) for r in audio._all()]
    data[0]["verified"] = False
    monkeypatch.setattr(audio, "_all", lambda: data)
    assert all(r["key"] != data[0]["key"] for r in client.get("/api/reciters").json()["reciters"])


# ---------------------------------------------------------------- seo / contact / cors
def test_seo_sitemap_robots(client):
    s = client.get("/api/seo/surah/18").json()
    assert "Kahf" in s["title"] and s["canonical"].endswith("/surah/18") and s["jsonLd"][0]["@type"] == "BreadcrumbList"
    x = client.get("/sitemap.xml").text
    assert x.count("<url>") == 145 and "/surah/114" in x and "/juz/30" in x
    assert "Sitemap:" in client.get("/robots.txt").text


def test_cors(client):
    ok = client.get("/api/surahs", headers={"Origin": "http://localhost:5173"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    bad = client.get("/api/surahs", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in bad.headers


def test_contact(client, tmp_path):
    assert client.post("/api/contact", json={"name": "Ali", "email": "a@b.com", "message": "Assalam o alaikum, great site"}).status_code == 201
    assert (tmp_path / "messages.jsonl").exists()
    assert client.post("/api/contact", json={"name": "A", "email": "bad", "message": "x"}).status_code == 422
