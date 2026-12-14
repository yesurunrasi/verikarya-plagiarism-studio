"""Pluggable Official Turnitin Core API (TCA v1) adapter package."""

from .client import TcaApiError, TcaEulaRequiredError, TcaV1Client
from .webhook import (
    TcaWebhookEvent,
    parse_tca_webhook_event,
    verify_tca_signature,
)

__all__ = [
    "TcaApiError",
    "TcaEulaRequiredError",
    "TcaV1Client",
    "TcaWebhookEvent",
    "parse_tca_webhook_event",
    "verify_tca_signature",
]
