import pytest

from app.integrations.connectors.http_transport import (
    TransportError,
    validate_operation,
    validate_origin,
)


@pytest.mark.parametrize(
    "origin",
    [
        "http://10.0.0.1",
        "https://127.0.0.1",
        "https://user@10.0.0.2",
        "https://10.0.0.1/x",
        "https://8.8.8.8",
    ],
)
def test_rejects_non_private_or_non_origin(origin):
    with pytest.raises(TransportError):
        validate_origin(origin)


def test_accepts_private_https_ip():
    assert validate_origin("https://10.20.30.40") == "https://10.20.30.40"


@pytest.mark.parametrize(
    "op",
    [
        {},
        {"method": "TRACE", "path": "/x"},
        {"method": "GET", "path": "//evil"},
        {"method": "POST", "path": "/../x"},
    ],
)
def test_rejects_unapproved_operation(op):
    with pytest.raises(TransportError):
        validate_operation(op)


def test_operation_accepts_bounded_path():
    validate_operation({"method": "GET", "path": "/orders/{id}", "format": "json"})
