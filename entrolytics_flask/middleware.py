"""WSGI middleware for Entrolytics."""

import json
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import requests

from .extension import _client_ip, _derive_session_id, _derive_visitor_id


class EntrolyticsMiddleware:
    """WSGI middleware for Entrolytics analytics."""

    def __init__(
        self,
        app: Callable,
        endpoint: str,
        api_key: str,
        website_id: str,
        debug: bool = False,
        track_page_views: bool = True,
        track_errors: bool = True,
    ) -> None:
        """Initialize the middleware.

        Args:
            app: WSGI application
            endpoint: Entrolytics endpoint URL
            api_key: API key
            website_id: Website ID
            debug: Enable debug logging (default: False)
            track_page_views: Track page views automatically (default: True)
            track_errors: Track errors automatically (default: True)
        """
        self.app = app
        self.endpoint = endpoint
        self.api_key = api_key
        self.website_id = website_id
        self.debug = debug
        self.track_page_views = track_page_views
        self.track_errors = track_errors

    def __call__(self, environ: dict[str, Any], start_response: Callable) -> Any:
        """Handle WSGI request.

        Args:
            environ: WSGI environment
            start_response: WSGI start_response callable

        Returns:
            WSGI response
        """
        if self.track_page_views:
            self._track_page_view(environ)

        def custom_start_response(status: str, headers: list, exc_info=None):
            """Custom start_response to track errors."""
            status_code = int(status.split()[0])
            if self.track_errors and status_code >= 400:
                self._track_error(environ, status_code)
            return start_response(status, headers, exc_info)

        return self.app(environ, custom_start_response)

    def _track_event(
        self, environ: dict[str, Any], event: str, properties: dict[str, Any] | None = None
    ) -> None:
        """Track an event.

        Args:
            environ: WSGI environment
            event: Event name
            properties: Event properties (optional)
        """
        try:
            ip = _client_ip(
                environ.get("HTTP_X_FORWARDED_FOR"), environ.get("REMOTE_ADDR")
            )
            user_agent = environ.get("HTTP_USER_AGENT", "")
            now = datetime.now(UTC)
            payload = {
                "websiteId": self.website_id,
                "eventId": str(uuid.uuid4()),
                "sessionId": (
                    _derive_session_id(
                        self.api_key, self.website_id, ip, user_agent, now
                    )
                    if ip or user_agent
                    else str(uuid.uuid4())
                ),
                "visitorId": (
                    _derive_visitor_id(self.api_key, self.website_id, ip, user_agent)
                    if ip or user_agent
                    else str(uuid.uuid4())
                ),
                "url": self._get_url(environ),
                "eventType": "pageview" if event == "page" else "custom_event",
                "eventName": event,
                "timestamp": now.isoformat(),
                "properties": {
                    **(properties or {}),
                    "method": environ.get("REQUEST_METHOD"),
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

    def _track_page_view(self, environ: dict[str, Any]) -> None:
        """Track a page view.

        Args:
            environ: WSGI environment
        """
        self._track_event(
            environ,
            "page",
            {
                "page_name": environ.get("PATH_INFO"),
                "referrer": environ.get("HTTP_REFERER"),
            },
        )

    def _track_error(self, environ: dict[str, Any], status_code: int) -> None:
        """Track an error.

        Args:
            environ: WSGI environment
            status_code: HTTP status code
        """
        self._track_event(
            environ,
            "error",
            {
                "status_code": status_code,
                "path": environ.get("PATH_INFO"),
            },
        )

    def _get_url(self, environ: dict[str, Any]) -> str:
        """Get full URL from WSGI environment.

        Args:
            environ: WSGI environment

        Returns:
            Full URL
        """
        scheme = environ.get("wsgi.url_scheme", "http")
        host = environ.get("HTTP_HOST", environ.get("SERVER_NAME", "localhost"))
        path = environ.get("PATH_INFO", "/")
        query = environ.get("QUERY_STRING", "")

        url = f"{scheme}://{host}{path}"
        if query:
            url += f"?{query}"

        return url
