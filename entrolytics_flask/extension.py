"""Flask extension for Entrolytics."""

import hashlib
import hmac
import json
import uuid
from datetime import UTC, datetime
from typing import Any

import requests
from flask import Flask, g, request


def _derive_visitor_id(api_key: str, website_id: str, ip: str, user_agent: str) -> str:
    """Derive a site-scoped visitor id that rotates at midnight UTC from the visitor's IP address
    and user agent.

    Server-side events carry no browser identifier, and a new id per call counted every event as a
    new visitor. The API identifies browser visitors the same way, with a daily keyed hash and no
    cookie, so server-side events follow the same privacy model. The key is the API key, so the id
    cannot be recomputed from an IP address and user agent alone.
    """
    day = datetime.now(UTC).strftime("%Y-%m-%d")
    return _keyed_uuid(api_key, f"{website_id}\0{day}\0{ip}\0{user_agent}")


def _derive_session_id(
    api_key: str, website_id: str, ip: str, user_agent: str, now: datetime
) -> str:
    """Derive a site-scoped session id from the visitor's IP address and user agent and the
    30-minute UTC window the event falls in.

    A new id per call counted every server-side event as a new visit. Like the visitor id this is
    cookieless and stateless: the same keyed hash over the start of the window
    (YYYY-MM-DDTHH:00 or YYYY-MM-DDTHH:30 UTC), so a visit that crosses a window boundary counts as
    two sessions.
    """
    window_start = int(now.timestamp() // 1800) * 1800
    slot = datetime.fromtimestamp(window_start, UTC).strftime("%Y-%m-%dT%H:%M")
    return _keyed_uuid(api_key, f"{website_id}\0session\0{slot}\0{ip}\0{user_agent}")


def _keyed_uuid(api_key: str, message: str) -> str:
    """The first 16 bytes of HMAC-SHA256(api_key, message) as a version 4, RFC 4122 variant UUID."""
    digest = hmac.new(api_key.encode(), message.encode(), hashlib.sha256).digest()
    return str(uuid.UUID(bytes=digest[:16], version=4))


def _client_ip(forwarded_for: str | None, remote_addr: str | None) -> str:
    """The visitor's IP address: the leftmost X-Forwarded-For entry when present, else the peer
    address, which behind a proxy is the proxy's own."""
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return remote_addr or ""


class Entrolytics:
    """Flask extension for Entrolytics analytics."""

    def __init__(self, app: Flask | None = None) -> None:
        """Initialize the Entrolytics extension.

        Args:
            app: Flask application instance (optional)
        """
        self.endpoint: str | None = None
        self.api_key: str | None = None
        self.website_id: str | None = None
        self.debug: bool = False
        self.track_page_views: bool = True
        self.track_errors: bool = True

        if app is not None:
            self.init_app(app)

    def init_app(self, app: Flask) -> None:
        """Initialize the extension with a Flask app.

        Args:
            app: Flask application instance
        """
        self.endpoint = app.config.get("ENTROLYTICS_ENDPOINT")
        self.api_key = app.config.get("ENTROLYTICS_API_KEY")
        self.website_id = app.config.get("ENTROLYTICS_WEBSITE_ID")
        self.debug = app.config.get("ENTROLYTICS_DEBUG", False)
        self.track_page_views = app.config.get("ENTROLYTICS_TRACK_PAGE_VIEWS", True)
        self.track_errors = app.config.get("ENTROLYTICS_TRACK_ERRORS", True)

        if not all([self.endpoint, self.api_key, self.website_id]):
            raise ValueError(
                "ENTROLYTICS_ENDPOINT, ENTROLYTICS_API_KEY, and ENTROLYTICS_WEBSITE_ID "
                "must be set in Flask config"
            )

        app.extensions["entrolytics"] = self

        @app.before_request
        def before_request() -> None:
            """Set up tracking methods on g object."""
            g.entrolytics = TrackingMethods(self)

            if self.track_page_views:
                self._track_page_view()

        @app.after_request
        def after_request(response):
            """Track errors after request."""
            if self.track_errors and response.status_code >= 400:
                self._track_error(response.status_code)
            return response

    def _track_event(
        self, event: str, properties: dict[str, Any] | None = None
    ) -> None:
        """Track an event.

        Args:
            event: Event name
            properties: Event properties (optional)
        """
        try:
            ip = _client_ip(request.headers.get("X-Forwarded-For"), request.remote_addr)
            user_agent = request.headers.get("User-Agent", "")
            now = datetime.now(UTC)
            payload = {
                "websiteId": self.website_id,
                "eventId": str(uuid.uuid4()),
                "sessionId": (
                    _derive_session_id(
                        self.api_key or "", self.website_id or "", ip, user_agent, now
                    )
                    if ip or user_agent
                    else str(uuid.uuid4())
                ),
                "visitorId": (
                    _derive_visitor_id(
                        self.api_key or "", self.website_id or "", ip, user_agent
                    )
                    if ip or user_agent
                    else str(uuid.uuid4())
                ),
                "url": request.url,
                "eventType": "pageview" if event == "page" else "custom_event",
                "eventName": event,
                "timestamp": now.isoformat(),
                "properties": {
                    **(properties or {}),
                    "method": request.method,
                    "framework": "flask",
                },
            }
            if ip or user_agent:
                # Tells the API this id rotates daily; the random fallback has no defined lifetime.
                payload["visitorIdScope"] = "daily"

            if self.debug:
                print(f"[Entrolytics] Tracking event: {json.dumps(payload, indent=2)}")

            response = requests.post(
                f"{self.endpoint}/collect",
                json=payload,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {self.api_key}",
                    "x-api-key": self.api_key,
                    "x-entrolytics-api-key": self.api_key,
                    # The API attributes and bot-screens the visitor only from these headers.
                    **({"X-Forwarded-User-Agent": user_agent} if user_agent else {}),
                    **({"X-Forwarded-For": ip} if ip else {}),
                },
                timeout=5,
            )

            if not response.ok and self.debug:
                print(f"[Entrolytics] Tracking failed: {response.status_code}")

        except Exception as e:
            if self.debug:
                print(f"[Entrolytics] Tracking error: {e}")

    def _track_page_view(self) -> None:
        """Track a page view."""
        self._track_event(
            "page",
            {
                "page_name": request.path,
                "referrer": request.headers.get("Referer"),
            },
        )

    def _track_error(self, status_code: int) -> None:
        """Track an error.

        Args:
            status_code: HTTP status code
        """
        self._track_event(
            "error",
            {
                "status_code": status_code,
                "path": request.path,
            },
        )


class TrackingMethods:
    """Tracking methods available on g.entrolytics."""

    def __init__(self, extension: Entrolytics) -> None:
        """Initialize tracking methods.

        Args:
            extension: Entrolytics extension instance
        """
        self._extension = extension

    def track(self, event: str, properties: dict[str, Any] | None = None) -> None:
        """Track a custom event.

        Args:
            event: Event name
            properties: Event properties (optional)
        """
        self._extension._track_event(event, properties)

    def identify(self, user_id: str, traits: dict[str, Any] | None = None) -> None:
        """Identify a user.

        Args:
            user_id: User ID
            traits: User traits (optional)
        """
        self._extension._track_event(
            "identify",
            {
                "userId": user_id,
                **(traits or {}),
            },
        )

    def page(self, name: str | None = None, properties: dict[str, Any] | None = None) -> None:
        """Track a page view.

        Args:
            name: Page name (optional)
            properties: Page properties (optional)
        """
        self._extension._track_event(
            "page",
            {
                "page_name": name or request.path,
                **(properties or {}),
            },
        )
