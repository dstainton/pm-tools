"""One retry layer. Only source reads may repeat, never remote mutations."""
from contextlib import contextmanager
import math
import time
from contextvars import ContextVar
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from functools import wraps
from urllib.parse import urlsplit

import requests


_budget = ContextVar("knowledge_read_retries", default=None)
_counts = ContextVar("knowledge_read_counts", default=None)


_limit = ContextVar("recovery_requests", default=None)


class RequestLimit(Exception):
    pass


@contextmanager
def limited_requests(count):
    token = _limit.set(count)
    try:
        yield
    finally:
        _limit.reset(token)


def bounded_reads(fn):
    @wraps(fn)
    def collect(*args, **kwargs):
        if _budget.get() is not None:
            return fn(*args, **kwargs)
        token = _budget.set(3)
        counts = _counts.set([0, 0])
        try:
            return fn(*args, **kwargs)
        finally:
            _counts.reset(counts)
            _budget.reset(token)
    return collect


def read_counts():
    """Transport attempts and repeated attempts within the current read budget."""
    return tuple(_counts.get() or (0, 0))


def retry_after_seconds(response):
    raw = (getattr(response, "headers", {}).get("Retry-After") or "").strip()
    try:
        return max(0, math.ceil(float(raw)))
    except (ValueError, OverflowError):
        try:
            when = parsedate_to_datetime(raw)
            return max(0, math.ceil((when - datetime.now(timezone.utc)).total_seconds()))
        except (TypeError, ValueError, OverflowError):
            return 1


def request(call, method, url, *, mutation=False, **kwargs):
    kwargs.setdefault("timeout", 60)
    kwargs["allow_redirects"] = False
    read = method == "GET" or (method == "POST" and
                               urlsplit(url).path.endswith(("/rest/api/3/search/jql", "/rest/api/3/issue/bulkfetch",
                                                              "/rest/api/3/changelog/bulkfetch")))
    for attempt in range(2):
        remaining = _limit.get()
        if remaining is not None:
            if not remaining:
                raise RequestLimit
            _limit.set(remaining - 1)
        left = _budget.get()
        retry = read and not mutation and not attempt and left != 0
        counts = _counts.get()
        if counts is not None:
            counts[0] += 1
            counts[1] += attempt
        try:
            response = call(url, **kwargs)
        except (requests.Timeout, requests.ConnectionError) as error:
            if (not retry or left is None or isinstance(error, requests.exceptions.SSLError)):
                raise
            wait = 1
        else:
            code = getattr(response, "status_code", None)
            if isinstance(code, int) and 300 <= code < 400:
                raise requests.HTTPError("Unexpected redirect", response=response)
            if code != 429 and (left is None or code not in (500, 502, 503, 504)):
                return response
            wait = retry_after_seconds(response)
            if not retry or wait > 5:
                message = "Rate limit (429)" if code == 429 else "Service unavailable"
                raise requests.HTTPError(message, response=response)
        if left is not None:
            _budget.set(left - 1)
        time.sleep(wait)


def send(method, url, **kwargs):
    return request(lambda target, **kw: requests.request(method, target, **kw),
                   method.upper(), url, **kwargs)
