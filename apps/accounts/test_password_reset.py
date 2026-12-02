import re

import pytest
from django.contrib.auth import get_user_model
from django.core import mail

User = get_user_model()
OLD_PASSWORD = "old-pw-secret-123"
NEW_PASSWORD = "new-pw-secret-456"
RESET_LINK = re.compile(r"https?://[^/\s]+(/reset/[^/\s]+/[^/\s]+/)")


@pytest.fixture
def alice(db):
    return User.objects.create_user(
        username="alice", email="alice@example.com", password=OLD_PASSWORD
    )


def reset_path():
    """The path of the reset link in the one email sent."""
    assert len(mail.outbox) == 1
    return RESET_LINK.search(mail.outbox[0].body).group(1)


def test_the_login_page_links_to_the_password_reset(client):
    response = client.get("/login/")

    assert 'href="/password_reset/"' in response.content.decode()


def test_a_reset_mails_a_link_that_sets_a_new_password(client, alice):
    response = client.post("/password_reset/", {"email": "ALICE@example.com"})
    assert response.status_code == 302
    assert mail.outbox[0].to == ["alice@example.com"]

    # The emailed link redirects once to a URL without the token, which then takes the form.
    form_url = client.get(reset_path()).url
    response = client.post(form_url, {"new_password1": NEW_PASSWORD, "new_password2": NEW_PASSWORD})

    assert response.url == "/reset/done/"
    assert client.login(username="alice", password=NEW_PASSWORD)


def test_a_used_link_no_longer_works(client, alice):
    client.post("/password_reset/", {"email": "alice@example.com"})
    path = reset_path()
    form_url = client.get(path).url
    client.post(form_url, {"new_password1": NEW_PASSWORD, "new_password2": NEW_PASSWORD})

    response = client.get(path, follow=True)

    assert not response.context["validlink"]


def test_an_unknown_email_gets_the_same_answer_and_no_mail(client, alice):
    response = client.post("/password_reset/", {"email": "nobody@example.com"})

    assert response.url == "/password_reset/done/"
    assert mail.outbox == []
