"""Flask middleware for Entrolytics - First-party growth analytics for the edge."""

from .extension import Entrolytics
from .middleware import EntrolyticsMiddleware

__version__ = "2.0.0"
__all__ = ["Entrolytics", "EntrolyticsMiddleware"]
