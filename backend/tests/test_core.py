"""The shell: first run, accounts, section access, setup."""
from __future__ import annotations

import pytest


def test_first_account_is_admin_and_second_setup_is_refused(fresh_db):
    from fastapi.testclient import TestClient

    from app.main import app
    with TestClient(app) as c:
        assert c.get("/api/auth/status").json()["needsSetup"] is True
        r = c.post("/api/auth/setup", json={"username": "soren", "password": "korrekt-hest-1"})
        assert r.json()["user"]["role"] == "admin"
        assert c.post("/api/auth/setup", json={"username": "x", "password": "korrekt-hest-1"}).status_code == 400


def test_api_needs_a_session(fresh_db):
    from fastapi.testclient import TestClient

    from app.main import app
    with TestClient(app) as c:
        for path in ("/api/overview", "/api/ping", "/api/s/links/tree", "/api/admin/users"):
            assert c.get(path).status_code == 401, path


def test_family_gets_the_default_sections_not_aktier(client, family):
    me = family.get("/api/auth/status").json()["user"]
    assert "links" in me["sections"]
    assert "aktier" not in me["sections"]
    assert family.get("/api/s/aktier/state").status_code == 403
    assert "aktier" not in family.get("/api/overview").json()["blocks"]


def test_admin_controls_a_family_members_sections(client, family):
    uid = family.user_id
    r = client.patch(f"/api/admin/users/{uid}", json={"sections": ["aktier"]})
    assert r.json()["sections"] == ["aktier"]
    assert family.get("/api/s/aktier/state").status_code == 200
    assert family.get("/api/s/links/tree").status_code == 403


def test_unknown_section_is_refused(client, family):
    r = client.patch(f"/api/admin/users/{family.user_id}", json={"sections": ["nope"]})
    assert r.status_code == 400


def test_family_cannot_reach_admin(client, family):
    assert family.get("/api/admin/users").status_code == 403
    assert family.get("/api/admin/setup").status_code == 403
    assert family.put("/api/admin/setup", json={"homeName": "x"}).status_code == 403


def test_last_admin_cannot_be_demoted(client):
    me = client.get("/api/auth/status").json()["user"]
    r = client.patch(f"/api/admin/users/{me['id']}", json={"role": "family"})
    assert r.status_code == 400


def test_new_password_signs_the_other_person_out(client, family):
    r = client.patch(f"/api/admin/users/{family.user_id}/password", json={"password": "en-helt-ny-kode-3"})
    assert r.status_code == 200
    assert family.get("/api/overview").status_code == 401


def test_secrets_never_reach_the_browser(client):
    r = client.put("/api/admin/setup", json={"googleClientSecret": "super-hemmelig-1234", "googleClientId": "id"})
    assert r.status_code == 200
    text = client.get("/api/admin/setup").text
    assert "super-hemmelig" not in text
    s = client.get("/api/admin/setup").json()["settings"]
    assert s["googleClientSecretSet"] is True
    assert s["googleClientSecretHint"] == "…1234"


def test_setup_refuses_bad_values(client):
    assert client.put("/api/admin/setup", json={"familylogUrl": "ftp://x"}).status_code == 400
    assert client.put("/api/admin/setup", json={"unknown": 1}).status_code == 400
    assert client.put("/api/admin/setup", json={"homeLat": 200}).status_code == 400


def test_a_pinned_value_cannot_be_saved(client, monkeypatch):
    monkeypatch.setenv("APP_FAMILYLOG_URL", "http://1.2.3.4:8081")
    r = client.put("/api/admin/setup", json={"familylogUrl": "http://5.6.7.8"})
    assert r.status_code == 400
    assert "APP_FAMILYLOG_URL" in r.json()["detail"]


def test_overview_survives_a_broken_section(client, monkeypatch):
    from app.main import SECTIONS

    section = next(s for s in SECTIONS if s.id == "links")

    def boom(_me):
        raise RuntimeError("nej")

    object.__setattr__(section, "overview", boom)
    try:
        blocks = client.get("/api/overview").json()["blocks"]
    finally:
        from app.sections.links import store
        object.__setattr__(section, "overview", store.overview)
    assert "error" in blocks["links"]
    assert "calendar" in blocks


def test_ping_and_netstatus(client):
    assert "t" in client.get("/api/ping").json()
    data = client.get("/api/netstatus").json()
    assert data["load"]["cpus"] >= 1
    assert data["targets"] == []


def test_netwatch_measures_a_real_connection():
    import socket
    import threading

    from app.core import netwatch
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    threading.Thread(target=server.accept, daemon=True).start()
    ms = netwatch.connect_ms("127.0.0.1", server.getsockname()[1])
    assert ms is not None and ms >= 0
    server.close()
    assert netwatch.connect_ms("127.0.0.1", 1, timeout=.2) is None


def test_vault_round_trip_and_not_in_clear(fresh_db):
    from app.core import vault
    sealed = vault.seal("min-hemmelige-token")
    assert "min-hemmelige-token" not in sealed
    assert vault.unseal(sealed) == "min-hemmelige-token"


def test_only_files_at_the_top_of_the_build_are_served(tmp_path):
    from app.main import root_file
    (tmp_path / "favicon.svg").write_text("<svg/>")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "x.js").write_text("x")
    assert root_file("favicon.svg", tmp_path) == tmp_path / "favicon.svg"
    assert root_file("assets", tmp_path) is None
    assert root_file("assets/x.js", tmp_path) is None
    assert root_file("../secret.key", tmp_path) is None
    assert root_file("..", tmp_path) is None
    assert root_file("", tmp_path) is None
    assert root_file("findes-ikke", tmp_path) is None


# ---- themes ------------------------------------------------------------------------

def test_a_theme_follows_the_person(client):
    assert client.get("/api/auth/status").json()["user"]["theme"] == ""
    assert client.patch("/api/me/theme", json={"theme": "win2k"}).status_code == 200
    assert client.get("/api/auth/status").json()["user"]["theme"] == "win2k"


def test_an_unknown_theme_is_refused(client):
    assert client.patch("/api/me/theme", json={"theme": "javascript:"}).status_code == 400
    assert client.get("/api/auth/status").json()["user"]["theme"] == ""


def test_every_theme_in_the_stylesheet_is_known():
    import re
    from pathlib import Path
    from app.core.auth import THEMES
    root = Path(__file__).resolve().parents[2] / "frontend" / "src"
    css = (root / "themes.css").read_text(encoding="utf-8")
    picker = (root / "core" / "theme.ts").read_text(encoding="utf-8")
    assert set(re.findall(r"\[data-theme='([\w-]+)'\] \{", css)) == set(THEMES) - {"dark"}
    assert re.findall(r"^  \['([\w-]+)', '", picker, re.M) == list(THEMES)


# ---- the log -----------------------------------------------------------------------

def test_admin_sees_the_sources_and_the_log(client):
    from app.sections.dklive import source
    source.failed("prices", "HTTP 429, prøver igen om 10 min")
    source.done("flights", "12 fly")
    body = client.get("/api/admin/log").json()
    rows = {row["name"]: row for row in body["sources"]}
    assert rows["Elpriser"]["ok"] is False and "429" in rows["Elpriser"]["text"]
    assert rows["Fly"]["ok"] is True and rows["Fly"]["at"]
    assert rows["Formel 1"]["text"]                 # a section with one line has that line
    assert isinstance(body["tail"], str)


def test_family_sees_no_log(family):
    assert family.get("/api/admin/log").status_code == 403


def test_secrets_are_masked_in_a_log_text():
    from app.core.logs import clean
    assert clean("GET https://a.dk/x?key=abc123&tags=1") == "GET https://a.dk/x?key=…&tags=1"
    assert clean("access_token=abc client_secret=def") == "access_token=… client_secret=…"
    assert clean("rtsp://kamera:hemmelig@10.0.0.2/stream1") == "rtsp://…@10.0.0.2/stream1"
    assert clean("Authorization: Bearer abc.def") == "Authorization: Bearer …"
    assert clean("dklive prices: HTTP 429") == "dklive prices: HTTP 429"


def test_the_log_file_and_the_ring_hold_no_key(client):
    import logging
    from app.core import logs
    logs.setup()
    logs.record_problem("test", "https://a.dk/?apikey=hemmelig")
    for handler in logging.getLogger().handlers:
        handler.flush()
    assert "hemmelig" not in str(logs.recent()) and "hemmelig" not in logs.tail(50)
    assert "hemmelig" not in client.get("/api/admin/log").text


# ---- the section switch ------------------------------------------------------------

def test_slq_dl_and_logmylife_start_turned_off(fresh_db):
    from app.core import auth, settings
    settings.path().unlink()                    # the defaults, as on a new install
    assert settings.load()["sectionsOff"] == ["latenight", "logmylife"]
    assert not auth.section_on("latenight") and not auth.section_on("logmylife") and auth.section_on("news")


def test_a_section_turned_off_is_gone_for_everyone_and_comes_back(client, family):
    assert "news" in family.get("/api/auth/status").json()["user"]["sections"]
    assert client.put("/api/admin/setup", json={"sectionsOff": ["news"]}).status_code == 200
    assert "news" not in client.get("/api/auth/status").json()["user"]["sections"]      # admins too
    assert "news" not in family.get("/api/auth/status").json()["user"]["sections"]
    assert client.get("/api/s/news/items").status_code == 403
    assert "news" not in client.get("/api/overview").json()["blocks"]
    listed = {s["id"]: s["on"] for s in client.get("/api/admin/sections").json()}
    assert listed["news"] is False and listed["music"] is True
    # What each person was given is kept for when it is turned on again.
    row = next(u for u in client.get("/api/admin/users").json() if u["id"] == family.user_id)
    assert "news" in row["sections"]
    assert client.put("/api/admin/setup", json={"sectionsOff": []}).status_code == 200
    assert "news" in family.get("/api/auth/status").json()["user"]["sections"]
    assert client.get("/api/s/news/items").status_code == 200


def test_a_section_turned_off_leaves_the_setup_page(client):
    client.put("/api/admin/setup", json={"sectionsOff": ["latenight"]})
    setup = client.get("/api/admin/setup").json()
    assert "latenight" not in setup["status"] and "music" in setup["status"]


@pytest.mark.parametrize("value", [["nope"], "news", [1], None])
def test_only_known_sections_can_be_turned_off(client, value):
    assert client.put("/api/admin/setup", json={"sectionsOff": value}).status_code == 400


def test_the_order_of_the_sections_is_kept_whatever_the_order_sent(client):
    out = client.put("/api/admin/setup", json={"sectionsOff": ["logmylife", "latenight", "logmylife"]}).json()
    assert out["settings"]["sectionsOff"] == ["logmylife", "latenight"]


def test_a_section_turned_off_skips_its_jobs(client):
    from app.core import jobs
    ran: list[str] = []
    client.put("/api/admin/setup", json={"sectionsOff": ["news"]})
    jobs._turn("news.0", lambda: ran.append("news"), "news")
    jobs._turn("music.0", lambda: ran.append("music"), "music")
    jobs._turn("netwatch", lambda: ran.append("netwatch"))
    assert ran == ["music", "netwatch"]
