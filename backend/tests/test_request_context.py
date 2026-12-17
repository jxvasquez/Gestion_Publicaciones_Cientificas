"""Selección de la IP para auditoría y para el límite de intentos."""

import pytest

from config import request_context


def test_trusted_client_ip_prefers_real_ip_over_forwarded_for(rf):
    request = rf.get(
        "/",
        HTTP_X_FORWARDED_FOR="192.0.2.1, 192.0.2.2",
        HTTP_X_REAL_IP=" 2001:db8::1 ",
        REMOTE_ADDR="192.0.2.3",
    )

    assert request_context.client_ip(request) == "192.0.2.1"
    assert request_context.trusted_client_ip(request) == "2001:db8::1"


def test_trusted_client_ip_falls_back_to_remote_addr(rf):
    request = rf.get("/", HTTP_X_FORWARDED_FOR="192.0.2.1", REMOTE_ADDR="192.0.2.3")

    assert request_context.client_ip(request) == "192.0.2.1"
    assert request_context.trusted_client_ip(request) == "192.0.2.3"


@pytest.mark.parametrize("meta", [
    {"HTTP_X_REAL_IP": "inválida", "REMOTE_ADDR": "192.0.2.3"},
    {"REMOTE_ADDR": "inválida"},
    {"REMOTE_ADDR": ""},
])
def test_trusted_client_ip_rejects_invalid_addresses(rf, meta):
    assert request_context.trusted_client_ip(rf.get("/", **meta)) is None
