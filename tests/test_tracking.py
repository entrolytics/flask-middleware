"""Tests for the collection requests the extension and the WSGI middleware send."""

from datetime import UTC, datetime
from typing import Any

import pytest
from flask import Flask

from entrolytics_flask import Entrolytics, EntrolyticsMiddleware, extension, middleware

WEBSITE_ID = "6f1c7c8e-5d3b-4f5a-9d1e-2b6f0c9a7e41"
USER_AGENT = "Mozilla/5.0 (Macintosh) Safari/605.1.15"
IP = "203.0.113.7"
# Same inputs as the Next.js and Python SDKs' deriveVisitorId / _derive_visitor_id.
EXPECTED_VISITOR_ID = "cb36ddfc-3c30-41b4-8d6a-f3928d890509"
SESSION_2026_09_24T14_30 = "6e75928f-813d-49ee-a4dc-5d2e299d7eb2"
SESSION_2026_09_24T15_00 = "f656564a-ee6c-4cc1-8309-0b69c73bfd3d"
WINDOWS = [
    (datetime(2026, 9, 24, 14, 30, 0, tzinfo=UTC), SESSION_2026_09_24T14_30),
    (datetime(2026, 9, 24, 14, 47, 0, tzinfo=UTC), SESSION_2026_09_24T14_30),
    (datetime(2026, 9, 24, 14, 59, 59, tzinfo=UTC), SESSION_2026_09_24T14_30),
    (datetime(2026, 9, 24, 15, 0, 0, tzinfo=UTC), SESSION_2026_09_24T15_00),
]


class _FrozenDatetime(datetime):
    moment = datetime(2026, 9, 24, 8, 0, tzinfo=UTC)

    @classmethod
    def now(cls, tz: Any = None) -> "_FrozenDatetime":
        return cls.fromtimestamp(cls.moment.timestamp(), tz)


class _Response:
    ok = True
    status_code = 202


@pytest.fixture
def sent(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = []

    def post(url: str, **kwargs: Any) -> _Response:
        calls.append(kwargs)
        return _Response()

    monkeypatch.setattr(extension, "datetime", _FrozenDatetime)
    monkeypatch.setattr(middleware, "datetime", _FrozenDatetime)
    monkeypatch.setattr("requests.post", post)
    return calls


def _assert_visitor_forwarded(call: dict[str, Any]) -> None:
    assert call["json"]["visitorId"] == EXPECTED_VISITOR_ID
    assert datetime.fromisoformat(call["json"]["timestamp"]).tzinfo is not None
    assert call["headers"]["X-Forwarded-User-Agent"] == USER_AGENT
    assert call["headers"]["X-Forwarded-For"] == IP
    assert "User-Agent" not in call["headers"]


def test_extension_derives_the_visitor_id_and_forwards_the_visitor(
    sent: list[dict[str, Any]],
) -> None:
    app = Flask(__name__)
    app.config.update(
        ENTROLYTICS_ENDPOINT="https://api.example.test",
        ENTROLYTICS_API_KEY="ent_test",
        ENTROLYTICS_WEBSITE_ID=WEBSITE_ID,
    )
    Entrolytics(app)
    app.add_url_rule("/hello", "hello", lambda: "ok")

    app.test_client().get(
        "/hello", headers={"User-Agent": USER_AGENT}, environ_base={"REMOTE_ADDR": IP}
    )

    _assert_visitor_forwarded(sent[0])


def test_middleware_derives_the_visitor_id_and_forwards_the_visitor(
    sent: list[dict[str, Any]],
) -> None:
    def app(environ: dict[str, Any], start_response: Any) -> list[bytes]:
        start_response("200 OK", [])
        return [b"ok"]

    wrapped = EntrolyticsMiddleware(
        app, "https://api.example.test", "ent_test", WEBSITE_ID
    )
    wrapped(
        {
            "REQUEST_METHOD": "GET",
            "PATH_INFO": "/hello",
            "HTTP_HOST": "example.test",
            "HTTP_USER_AGENT": USER_AGENT,
            "REMOTE_ADDR": IP,
            "wsgi.url_scheme": "https",
        },
        lambda status, headers, exc_info=None: None,
    )

    _assert_visitor_forwarded(sent[0])


def _extension_app() -> Flask:
    app = Flask(__name__)
    app.config.update(
        ENTROLYTICS_ENDPOINT="https://api.example.test",
        ENTROLYTICS_API_KEY="ent_test",
        ENTROLYTICS_WEBSITE_ID=WEBSITE_ID,
    )
    Entrolytics(app)
    app.add_url_rule("/hello", "hello", lambda: "ok")
    return app


def _ok_app(environ: dict[str, Any], start_response: Any) -> list[bytes]:
    start_response("200 OK", [])
    return [b"ok"]


def _call_middleware(environ: dict[str, Any]) -> None:
    EntrolyticsMiddleware(_ok_app, "https://api.example.test", "ent_test", WEBSITE_ID)(
        {
            "REQUEST_METHOD": "GET",
            "PATH_INFO": "/hello",
            "HTTP_HOST": "example.test",
            "wsgi.url_scheme": "https",
            **environ,
        },
        lambda status, headers, exc_info=None: None,
    )


def test_session_id_matches_the_cross_sdk_vectors() -> None:
    for moment, expected in WINDOWS:
        session_id = extension._derive_session_id(
            "ent_test", WEBSITE_ID, IP, USER_AGENT, moment
        )
        assert session_id == expected


def test_extension_derives_one_session_per_30_minute_window(
    sent: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    client = _extension_app().test_client()

    for moment, _ in WINDOWS:
        monkeypatch.setattr(_FrozenDatetime, "moment", moment)
        client.get(
            "/hello",
            headers={"User-Agent": USER_AGENT},
            environ_base={"REMOTE_ADDR": IP},
        )

    assert [call["json"]["sessionId"] for call in sent] == [
        expected for _, expected in WINDOWS
    ]
    assert sent[0]["json"]["timestamp"] == "2026-09-24T14:30:00+00:00"


def test_middleware_derives_one_session_per_30_minute_window(
    sent: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    for moment, _ in WINDOWS:
        monkeypatch.setattr(_FrozenDatetime, "moment", moment)
        _call_middleware({"HTTP_USER_AGENT": USER_AGENT, "REMOTE_ADDR": IP})

    assert [call["json"]["sessionId"] for call in sent] == [
        expected for _, expected in WINDOWS
    ]
    assert sent[0]["json"]["timestamp"] == "2026-09-24T14:30:00+00:00"


def _assert_no_raw_visitor_in_properties(call: dict[str, Any]) -> None:
    properties = call["json"]["properties"]
    assert "ip" not in properties
    assert "user_agent" not in properties
    assert IP not in str(properties)
    assert USER_AGENT not in str(properties)


def test_extension_keeps_the_raw_ip_and_user_agent_out_of_properties(
    sent: list[dict[str, Any]],
) -> None:
    _extension_app().test_client().get(
        "/hello", headers={"User-Agent": USER_AGENT}, environ_base={"REMOTE_ADDR": IP}
    )

    _assert_no_raw_visitor_in_properties(sent[0])


def test_middleware_keeps_the_raw_ip_and_user_agent_out_of_properties(
    sent: list[dict[str, Any]],
) -> None:
    _call_middleware({"HTTP_USER_AGENT": USER_AGENT, "REMOTE_ADDR": IP})

    _assert_no_raw_visitor_in_properties(sent[0])


def test_extension_identifies_the_visitor_behind_a_proxy(
    sent: list[dict[str, Any]],
) -> None:
    _extension_app().test_client().get(
        "/hello",
        headers={"User-Agent": USER_AGENT, "X-Forwarded-For": f"{IP}, 10.0.0.1"},
        environ_base={"REMOTE_ADDR": "10.0.0.2"},
    )

    _assert_visitor_forwarded(sent[0])


def test_middleware_identifies_the_visitor_behind_a_proxy(
    sent: list[dict[str, Any]],
) -> None:
    _call_middleware(
        {
            "HTTP_USER_AGENT": USER_AGENT,
            "HTTP_X_FORWARDED_FOR": f"{IP}, 10.0.0.1",
            "REMOTE_ADDR": "10.0.0.2",
        }
    )

    _assert_visitor_forwarded(sent[0])


def test_extension_marks_the_derived_visitor_id_daily(
    sent: list[dict[str, Any]],
) -> None:
    _extension_app().test_client().get(
        "/hello", headers={"User-Agent": USER_AGENT}, environ_base={"REMOTE_ADDR": IP}
    )

    assert sent[0]["json"]["visitorIdScope"] == "daily"


def test_middleware_marks_only_the_derived_visitor_id_daily(
    sent: list[dict[str, Any]],
) -> None:
    _call_middleware({"HTTP_USER_AGENT": USER_AGENT, "REMOTE_ADDR": IP})
    _call_middleware({})

    assert sent[0]["json"]["visitorIdScope"] == "daily"
    assert "visitorIdScope" not in sent[1]["json"]
