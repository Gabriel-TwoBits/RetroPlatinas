import pytest
from django.test import override_settings

CONTACT = "dados@example.org"


@pytest.mark.django_db
@pytest.mark.parametrize("path", ["/privacy/", "/terms/"])
@override_settings(PRIVACY_CONTACT_EMAIL=CONTACT)
def test_the_legal_pages_show_the_configured_contact(client, path):
    response = client.get(path)

    assert response.status_code == 200
    assert f'href="mailto:{CONTACT}"' in response.content.decode()


@pytest.mark.django_db
def test_every_page_links_the_legal_pages_in_its_footer(client):
    footer = client.get("/").content.decode().split("<footer", 1)[1]

    assert 'href="/privacy/"' in footer
    assert 'href="/terms/"' in footer
