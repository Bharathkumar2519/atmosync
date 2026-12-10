from datetime import datetime, timedelta

from alerts.alert_service import poll_once
from alerts.config import AlertSettings

CFG = AlertSettings(("CRITICAL",), 120, 30, None, None, 587, None, None, None, (), False)
T0 = datetime(2026, 12, 8, 12, 0, 0)


class FakeDb:
    def __init__(self, rows):
        self.health_rows, self.state, self.log = rows, {}, []


class FakeCursor:
    def __init__(self, db):
        self.db, self._rows = db, []

    def execute(self, sql, params=None):
        if "MERGE INTO ALERTS.ALERT_STATE" in sql:
            cid, status, alerted = params
            old = self.db.state.get(cid, (None, None))
            self.db.state[cid] = (status, alerted if alerted is not None else old[1])
        elif "INSERT INTO ALERTS.ALERT_LOG" in sql:
            self.db.log.append(params)
        elif "FROM ALERTS.ALERT_STATE" in sql:
            self._rows = [(cid, st, la) for cid, (st, la) in self.db.state.items()]
        elif "MART_CONTAINER_HEALTH" in sql:
            self._rows = self.db.health_rows

    def fetchall(self):
        return self._rows

    def close(self):
        pass


class FakeConn:
    def __init__(self, db):
        self.db = db

    def cursor(self):
        return FakeCursor(self.db)


def row(cid, status):
    return (cid, "mango", "Ahmedabad", status, 100.0, 32.0, 70.0, 60.0, 10.0, 11.0, "Hyderabad", 250000.0)


def test_alerts_once_then_suppresses_then_renotifies():
    db = FakeDb([row("C1", "CRITICAL"), row("C2", "CRITICAL"), row("C3", "HEALTHY")])
    conn = FakeConn(db)
    s1 = poll_once(conn, CFG, now=T0)
    assert s1["sent"] == 2 and s1["suppressed"] == 0 and len(db.log) == 2
    s2 = poll_once(conn, CFG, now=T0 + timedelta(minutes=10))
    assert s2["sent"] == 0 and s2["suppressed"] == 2 and len(db.log) == 2
    s3 = poll_once(conn, CFG, now=T0 + timedelta(hours=3))
    assert s3["sent"] == 2 and len(db.log) == 4


def test_recovery_then_relapse_alerts_again():
    db = FakeDb([row("C1", "CRITICAL")])
    conn = FakeConn(db)
    assert poll_once(conn, CFG, now=T0)["sent"] == 1
    db.health_rows = [row("C1", "HEALTHY")]
    poll_once(conn, CFG, now=T0 + timedelta(minutes=10))
    db.health_rows = [row("C1", "CRITICAL")]
    assert poll_once(conn, CFG, now=T0 + timedelta(minutes=20))["sent"] == 1


def test_dry_run_changes_nothing():
    db = FakeDb([row("C1", "CRITICAL")])
    stats = poll_once(FakeConn(db), CFG, dry_run=True, now=T0)
    assert stats["sent"] == 1 and db.state == {} and db.log == []