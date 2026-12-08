import app as app_module


CALL = {"id": "c1", "prospect_name": "Sam", "current_stage": 1, "last_stage_reached": 1}


def test_health(client):
    for path in ("/", "/health"):
        resp = client.get(path)
        assert resp.status_code == 200
        assert resp.get_json() == {"status": "ok"}


def test_stages_returns_database_rows(client, fake_db):
    fake_db.add("GET", "stages", [{"number": 1, "name": "Opening"}])
    resp = client.get("/stages")
    assert resp.status_code == 200
    assert resp.get_json()[0]["name"] == "Opening"


def test_database_error_is_passed_through(client, fake_db):
    fake_db.add("GET", "stages", {"message": "db down"}, status=500)
    resp = client.get("/stages")
    assert resp.status_code == 500
    assert resp.get_json()["message"] == "db down"


def test_start_call_requires_prospect_name(client, fake_db):
    resp = client.post("/calls", json={"company": "Acme"})
    assert resp.status_code == 400
    assert fake_db.calls == []  # nothing was written


def test_start_call_creates_row(client, fake_db):
    fake_db.add("POST", "calls", [CALL], status=201)
    resp = client.post("/calls", json={"prospect_name": "  Sam  ", "company": "Acme"})
    assert resp.status_code == 201
    sent = fake_db.calls[0][2]["json"]
    assert sent == {"prospect_name": "Sam", "company": "Acme"}  # name is trimmed


def test_get_call_includes_stage_results(client, fake_db):
    fake_db.add("GET", "calls?id=eq.c1", [CALL])
    fake_db.add("GET", "stage_results", [{"stage": 1}])
    resp = client.get("/calls/c1")
    assert resp.status_code == 200
    assert resp.get_json()["stage_results"] == [{"stage": 1}]


def test_get_call_not_found(client, fake_db):
    fake_db.add("GET", "calls?id=eq.missing", [])
    assert client.get("/calls/missing").status_code == 404


def test_save_stage_rejects_bad_numbers(client, fake_db):
    assert client.post("/calls/c1/stage", json={"stage": "abc"}).status_code == 400
    assert client.post("/calls/c1/stage", json={"stage": 0}).status_code == 400
    assert client.post("/calls/c1/stage", json={"stage": 9}).status_code == 400
    assert client.post("/calls/c1/stage", json={}).status_code == 400


def test_save_stage_call_not_found(client, fake_db):
    fake_db.add("GET", "calls?id=eq.c1", [])
    assert client.post("/calls/c1/stage", json={"stage": 2}).status_code == 404


def test_save_stage_advances_progress(client, fake_db):
    fake_db.add("GET", "calls?id=eq.c1", [CALL])
    fake_db.add("POST", "stage_results", [{}], status=201)
    fake_db.add("PATCH", "calls?id=eq.c1", [{**CALL, "current_stage": 3, "last_stage_reached": 2}])
    resp = client.post("/calls/c1/stage", json={"stage": 2, "what_happened": "intro", "prospect_words": "hi"})
    assert resp.status_code == 200
    patch = next(c for c in fake_db.calls if c[0] == "PATCH")[2]["json"]
    assert patch == {"current_stage": 3, "last_stage_reached": 2}


def test_last_stage_never_goes_past_eight(client, fake_db):
    call = {**CALL, "current_stage": 8, "last_stage_reached": 8}
    fake_db.add("GET", "calls?id=eq.c1", [call])
    fake_db.add("POST", "stage_results", [{}], status=201)
    fake_db.add("PATCH", "calls?id=eq.c1", [call])
    client.post("/calls/c1/stage", json={"stage": 8})
    patch = next(c for c in fake_db.calls if c[0] == "PATCH")[2]["json"]
    assert patch["current_stage"] == 8


def test_last_stage_reached_does_not_go_backwards(client, fake_db):
    call = {**CALL, "last_stage_reached": 5}
    fake_db.add("GET", "calls?id=eq.c1", [call])
    fake_db.add("POST", "stage_results", [{}], status=201)
    fake_db.add("PATCH", "calls?id=eq.c1", [call])
    client.post("/calls/c1/stage", json={"stage": 2})
    patch = next(c for c in fake_db.calls if c[0] == "PATCH")[2]["json"]
    assert patch["last_stage_reached"] == 5


def test_check_outcome_sends_notes_to_llm(client, fake_db, monkeypatch):
    fake_db.add("GET", "stage_results", [
        {"stage": 1, "what_happened": "said hello", "prospect_words": "not interested"},
    ])
    seen = {}

    def fake_groq(prompt):
        seen["prompt"] = prompt
        return "MISMATCH They said they were not interested."

    monkeypatch.setattr(app_module, "groq", fake_groq)
    resp = client.post("/calls/c1/check", json={"outcome": "Meeting booked"})
    assert resp.status_code == 200
    assert resp.get_json()["check"].startswith("MISMATCH")
    assert "Meeting booked" in seen["prompt"]
    assert "not interested" in seen["prompt"]


def test_check_outcome_handles_empty_notes(client, fake_db, monkeypatch):
    fake_db.add("GET", "stage_results", [])
    seen = {}
    monkeypatch.setattr(app_module, "groq", lambda p: seen.setdefault("p", p) and "MATCH ok")
    client.post("/calls/c1/check", json={"outcome": "No answer"})
    assert "Nothing was recorded" in seen["p"]


def test_check_outcome_llm_failure_returns_502(client, fake_db, monkeypatch):
    fake_db.add("GET", "stage_results", [])

    def boom(prompt):
        raise Exception("groq down")

    monkeypatch.setattr(app_module, "groq", boom)
    resp = client.post("/calls/c1/check", json={"outcome": "x"})
    assert resp.status_code == 502


def test_close_call_requires_outcome(client, fake_db):
    assert client.post("/calls/c1/close", json={"outcome": "  "}).status_code == 400


def test_close_call_sets_outcome_and_end_time(client, fake_db):
    fake_db.add("PATCH", "calls?id=eq.c1", [{**CALL, "outcome": "Booked"}])
    resp = client.post("/calls/c1/close", json={"outcome": "Booked"})
    assert resp.status_code == 200
    sent = fake_db.calls[0][2]["json"]
    assert sent["outcome"] == "Booked"
    assert "ended_at" in sent


def test_close_call_not_found(client, fake_db):
    fake_db.add("PATCH", "calls?id=eq.nope", [])
    assert client.post("/calls/nope/close", json={"outcome": "Booked"}).status_code == 404
