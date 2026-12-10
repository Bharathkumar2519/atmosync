from alerts import notifiers
from alerts.config import AlertSettings


def cfg(slack=None, smtp=None):
    return AlertSettings(("CRITICAL",), 120, 30, slack, smtp, 587, None, None,
                         "from@example.com" if smtp else None, ("to@example.com",) if smtp else (), False)


def test_console_only_is_ok():
    channels, ok = notifiers.dispatch(cfg(), "s", "b")
    assert channels == ["console"] and ok


def test_slack_success(monkeypatch):
    monkeypatch.setattr(notifiers, "send_slack", lambda url, text: None)
    channels, ok = notifiers.dispatch(cfg(slack="https://hooks.example/secret"), "s", "b")
    assert channels == ["console", "slack"] and ok


def test_all_configured_channels_failing_is_not_ok(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("https://hooks.example/secret failed")
    monkeypatch.setattr(notifiers, "send_slack", boom)
    channels, ok = notifiers.dispatch(cfg(slack="https://hooks.example/secret"), "s", "b")
    assert channels == ["console"] and not ok


def test_one_channel_failing_other_ok(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(notifiers, "send_slack", boom)
    monkeypatch.setattr(notifiers, "send_email", lambda *a, **k: None)
    channels, ok = notifiers.dispatch(cfg(slack="https://hooks.example/secret", smtp="smtp.example.com"), "s", "b")
    assert "email" in channels and ok


def test_secret_not_logged(monkeypatch, caplog):
    def boom(*a, **k):
        raise RuntimeError("https://hooks.example/secret-token failed")
    monkeypatch.setattr(notifiers, "send_slack", boom)
    notifiers.dispatch(cfg(slack="https://hooks.example/secret-token"), "s", "b")
    assert "secret-token" not in caplog.text