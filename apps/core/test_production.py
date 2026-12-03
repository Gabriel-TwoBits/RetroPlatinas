"""What production relies on behind the Cloudflare Tunnel: the client's address and the health
check."""

from http import HTTPStatus
from unittest import mock

import pytest
from django.db import OperationalError
from django.http import HttpResponse
from django.test import RequestFactory, override_settings
from redis import ConnectionError as RedisConnectionError

from apps.core.middleware import ClientAddressMiddleware

PROXY_ADDRESS = "10.89.0.5"
CLIENT_ADDRESS = "203.0.113.7"
CLIENT_IPV6_ADDRESS = "2001:db8::7"
HEADER = "HTTP_CF_CONNECTING_IP"


def _address_seen(**meta):
    seen = {}

    def view(request):
        seen["address"] = request.META["REMOTE_ADDR"]
        return HttpResponse()

    request = RequestFactory().get("/", REMOTE_ADDR=PROXY_ADDRESS, **meta)
    ClientAddressMiddleware(view)(request)
    return seen["address"]


@override_settings(CLIENT_IP_HEADER=HEADER)
@pytest.mark.parametrize("client_address", [CLIENT_ADDRESS, CLIENT_IPV6_ADDRESS])
def test_the_proxys_header_becomes_the_client_address(client_address):
    assert _address_seen(**{HEADER: client_address}) == client_address


@override_settings(CLIENT_IP_HEADER=HEADER)
@pytest.mark.parametrize("value", ["", "not-an-address", "203.0.113.7, 10.0.0.1"])
def test_a_missing_or_malformed_header_keeps_the_proxy_address(value):
    assert _address_seen(**{HEADER: value}) == PROXY_ADDRESS


@override_settings(CLIENT_IP_HEADER=None)
def test_without_a_proxy_the_header_is_ignored():
    assert _address_seen(**{HEADER: CLIENT_ADDRESS}) == PROXY_ADDRESS


@pytest.mark.django_db
def test_health_answers_ok_while_the_database_and_cache_do(client):
    response = client.get("/health/")

    assert response.status_code == HTTPStatus.OK
    assert response.content == b"ok"


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("target", "error"),
    [
        ("apps.core.views.connection.cursor", OperationalError("down")),
        ("apps.core.views.cache.get", RedisConnectionError("down")),
    ],
)
def test_health_is_unavailable_when_a_backend_is_down(client, target, error):
    with mock.patch(target, side_effect=error):
        response = client.get("/health/")

    assert response.status_code == HTTPStatus.SERVICE_UNAVAILABLE
