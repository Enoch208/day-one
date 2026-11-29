import json

from app import watch
from app.orchestrator import fly_rookie
from scripts import visitor_watch_timer as timer


def test_machine_tickets_match_production_and_expire(monkeypatch):
    now = 1795979300
    key = "a" * 40
    monkeypatch.setenv("DAY_ONE_VISITOR_WATCH_SECRET", key)
    schedule = timer.prepare(now, now + 60 * 3600, key.encode())
    assert key not in json.dumps(schedule)
    times = []
    for ticket in schedule["tickets"]:
        event = watch.Wake.model_validate_json(ticket["body"])
        times.append(event.timestamp)
        assert ticket["signature"] == watch.signature_for("catalog", event, "visitor-watch")
    assert times == sorted(set(times))
    assert now < times[0] < times[-1] < schedule["until"] - 300
    assert times[1] == times[0] + 180
    assert any((stamp + 3600) % 86400 == 180 for stamp in times)


def test_parallel_fly_reads_inherit_run_deadline(monkeypatch):
    rookie = fly_rookie.FlyRookie("test", "rookie", "id", "python", "v1", "digest")
    monkeypatch.setattr(type(rookie), "read", lambda self, path: (path, fly_rookie.CONTROL_DEADLINE.get()))
    token = fly_rookie.CONTROL_DEADLINE.set(123.4)
    try:
        assert rookie.read_many(["a", "b"]) == [("a", 123.4), ("b", 123.4)]
    finally:
        fly_rookie.CONTROL_DEADLINE.reset(token)
