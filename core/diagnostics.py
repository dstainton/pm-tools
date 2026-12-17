"""Classify errors without formatting exception text or response bodies."""
import sqlite3

import requests


class InputError(ValueError):
    """Static, user-facing guidance. Never construct from remote data or exceptions."""


class Fault(ValueError):
    def __init__(self, code, stage=None):
        self.code, self.stage = code, stage
        super().__init__(MESSAGES[code])


MESSAGES = {
    "timeout": "The source took too long to respond.",
    "connection": "Could not connect. Check the connection.",
    "rate": "The service is limiting requests.",
    "server": "Temporary service failure.",
    "login": "Sign-in failed. Check your credentials.",
    "denied": "Access denied. Check your permissions.",
    "missing": "Resource missing or inaccessible. Check the approved link.",
    "record": "Invalid source record. Check source data before retrying.",
    "pagination": "Inconsistent pagination. Check the inventory before retrying.",
    "scope": "Cannot verify the configured scope. Review the binding.",
    "changed": "Collection or settings changed. Check status.",
    "storage": "Storage or indexing failed. Check local storage.",
    "busy": "Knowledge busy or locked. Check pm knowledge status and retry later.",
    "unknown": "Cause unknown. Check access and source status.",
}


def classify(exc):
    if isinstance(exc, Fault):
        return exc.code
    code = getattr(getattr(exc, "response", None), "status_code", None)
    if isinstance(exc, requests.HTTPError) and code is None:
        first = str(exc).split(" ", 1)[0]
        code = int(first) if first in ("401", "403", "404", "429") else None
    if code in (401, 403, 404, 429):
        return {401: "login", 403: "denied", 404: "missing", 429: "rate"}[code]
    if code in (500, 502, 503, 504):
        return "server"
    if isinstance(exc, (requests.Timeout, TimeoutError)):
        return "timeout"
    if isinstance(exc, (requests.ConnectionError, ConnectionError)):
        return "connection"
    if isinstance(exc, PermissionError):
        return "denied"
    if isinstance(exc, sqlite3.Error):
        return "storage"
    if isinstance(exc, (KeyError, ValueError, TypeError, AttributeError, IndexError)):
        return "record"
    return "unknown"


def explain(exc):
    cause = classify(exc)
    prefix = "HTTP 403. " if cause == "denied" and isinstance(exc, requests.HTTPError) else ""
    return prefix + MESSAGES[cause]
