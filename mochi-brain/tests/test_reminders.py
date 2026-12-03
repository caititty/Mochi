import pytest

from app.scheduler.reminders import Reminders
from app.storage.library import LibraryStore


def test_reminder_confirmation_real_clock_reopen_and_ack(tmp_path, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr("app.scheduler.reminders.time.time", lambda: clock[0])
    path = tmp_path / "library.sqlite3"
    store = LibraryStore(path)
    reminders = Reminders(store, "a")
    identity = reminders.propose("休息", 1001)
    assert not reminders.due()
    with pytest.raises(ValueError):
        reminders.decide(identity, "ack")
    reminders.decide(identity, "confirm")
    store.close()
    store = LibraryStore(path)
    reminders = Reminders(store, "a")
    clock[0] = 1002
    assert reminders.due()[0]["id"] == identity
    assert reminders.due()[0]["title"] == "休息"
    reminders.decide(identity, "ack")
    reminders.decide(identity, "ack")
    assert not reminders.due() and reminders.list()[0]["status"] == "delivered"
    store.close()


def test_reminder_invalid_time_expiry_and_device_isolation(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr("app.scheduler.reminders.time.time", lambda: clock[0])
    store = LibraryStore()
    reminders = Reminders(store, "a")
    for due in (999, 1000, 1000 + 367 * 86400):
        with pytest.raises(ValueError):
            reminders.propose("休息", due)
    identity = reminders.propose("休息", 1001)
    with pytest.raises(ValueError):
        Reminders(store, "b").decide(identity, "confirm")
    clock[0] = 1002
    with pytest.raises(ValueError):
        reminders.decide(identity, "confirm")
    reminders.decide(identity, "cancel")
    assert not reminders.due()
    store.close()
