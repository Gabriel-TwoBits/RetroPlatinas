import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor

from apps.accounts.forms import RegistrationForm
from apps.accounts.models import BIO_MAX_LENGTH

User = get_user_model()

BEFORE_EMAIL_CONSTRAINT = [("accounts", "0001_initial")]
WITH_EMAIL_CONSTRAINT = [("accounts", "0002_user_email_case_insensitive_unique")]
BEFORE_BIO_LIMIT = [("accounts", "0003_user_bio")]
AFTER_BIO_LIMIT = [("accounts", "0004_user_bio_max_length")]
# Under the 500 characters `0003_user_bio` allowed.
LONG_BIO_LENGTH = 300


@pytest.mark.django_db
def test_register_creates_an_unverified_user_without_logging_in(client):
    resp = client.post(
        "/register/",
        {
            "username": "alice",
            "email": "alice@example.com",
            "password1": "very-strong-pw-1",
            "password2": "very-strong-pw-1",
            "accept_terms": "on",
        },
    )
    assert resp.status_code == 302
    assert resp.url == "/verify-email/sent/"
    assert not User.objects.get(username="alice").email_verified
    assert "_auth_user_id" not in client.session


@pytest.mark.django_db
def test_register_rejects_duplicate_email():
    User.objects.create_user(username="alice", email="dup@example.com", password="irrelevant")
    form = RegistrationForm(
        data={
            "username": "bob",
            "email": "dup@example.com",
            "password1": "very-strong-pw-1",
            "password2": "very-strong-pw-1",
        }
    )
    assert not form.is_valid()
    assert "email" in form.errors
    assert not User.objects.filter(username="bob").exists()


@pytest.mark.django_db
def test_register_rejects_email_differing_only_in_case():
    User.objects.create_user(username="alice", email="dup@example.com", password="irrelevant")
    form = RegistrationForm(
        data={
            "username": "bob",
            "email": "DUP@Example.com",
            "password1": "very-strong-pw-1",
            "password2": "very-strong-pw-1",
        }
    )
    assert not form.is_valid()
    assert "email" in form.errors


@pytest.mark.django_db
def test_database_rejects_email_differing_only_in_case():
    User.objects.create_user(username="alice", email="dup@example.com", password="irrelevant")
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create_user(username="bob", email="DUP@example.com", password="irrelevant")


@pytest.mark.django_db
def test_model_validation_rejects_email_differing_only_in_case():
    User.objects.create_user(username="alice", email="dup@example.com", password="irrelevant")
    with pytest.raises(ValidationError):
        User(username="bob", email="Dup@Example.com", password="irrelevant").full_clean()


@pytest.mark.django_db(transaction=True)
def test_email_constraint_migration_names_accounts_differing_only_in_case():
    executor = MigrationExecutor(connection)
    executor.migrate(BEFORE_EMAIL_CONSTRAINT)
    old_user = executor.loader.project_state(BEFORE_EMAIL_CONSTRAINT).apps.get_model(
        "accounts", "User"
    )
    old_user.objects.create(username="bob", email="DUP@example.com")
    old_user.objects.create(username="alice", email="dup@example.com")
    old_user.objects.create(username="carol", email="carol@example.com")
    try:
        executor.loader.build_graph()
        with pytest.raises(RuntimeError, match=r"migrating: alice, bob$"):
            executor.migrate(WITH_EMAIL_CONSTRAINT)
    finally:
        old_user.objects.all().delete()
        executor.loader.build_graph()
        executor.migrate(WITH_EMAIL_CONSTRAINT)


@pytest.mark.django_db(transaction=True)
def test_bio_limit_migration_truncates_longer_bios():
    executor = MigrationExecutor(connection)
    executor.migrate(BEFORE_BIO_LIMIT)
    old_user = executor.loader.project_state(BEFORE_BIO_LIMIT).apps.get_model("accounts", "User")
    long_bio = "é" * LONG_BIO_LENGTH
    old_user.objects.create(username="long", bio=long_bio)
    old_user.objects.create(username="short", bio="Platinum hunter.")
    try:
        executor.loader.build_graph()
        executor.migrate(AFTER_BIO_LIMIT)
        bios = dict(User.objects.values_list("username", "bio"))
        assert bios == {"long": long_bio[:BIO_MAX_LENGTH], "short": "Platinum hunter."}
    finally:
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())


@pytest.mark.django_db
def test_admin_adds_user_without_email_next_to_another_blank_email(client):
    User.objects.create_user(username="ra-import", is_active=False)
    admin = User.objects.create_superuser(
        username="admin", email="admin@example.com", password="pw-secret-123"
    )
    client.force_login(admin)
    resp = client.post(
        "/admin/accounts/user/add/",
        {
            "username": "newbie",
            "usable_password": "true",
            "password1": "very-strong-pw-1",
            "password2": "very-strong-pw-1",
        },
    )
    assert resp.status_code == 302
    assert User.objects.filter(email="").count() == 2


@pytest.mark.django_db
def test_login_with_valid_credentials(client):
    User.objects.create_user(username="alice", password="pw-secret-123")
    resp = client.post("/login/", {"username": "alice", "password": "pw-secret-123"})
    assert resp.status_code == 302
    assert "_auth_user_id" in client.session


@pytest.mark.django_db
def test_login_with_wrong_password(client):
    User.objects.create_user(username="alice", password="correct-pw-123")
    resp = client.post("/login/", {"username": "alice", "password": "wrong"})
    assert resp.status_code == 200
    assert "_auth_user_id" not in client.session


@pytest.mark.django_db
def test_logout_ends_session(client):
    User.objects.create_user(username="alice", password="pw-secret-123")
    client.login(username="alice", password="pw-secret-123")
    assert "_auth_user_id" in client.session
    client.post("/logout/")
    assert "_auth_user_id" not in client.session


@pytest.mark.django_db
def test_homepage_renders_portuguese_by_default(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert resp.headers["Content-Language"] == "pt-br"
    assert "Ver os jogos" in resp.content.decode()


@pytest.mark.django_db
def test_homepage_prints_each_portuguese_sentence_once(client):
    body = client.get("/").content.decode()
    assert body.count("Somos novos.") == 1
    assert body.count("O que o jogo pede de todo jogador") == 1


@pytest.mark.django_db
def test_set_language_switches_to_english(client):
    resp = client.post("/i18n/setlang/", {"language": "en", "next": "/"}, follow=True)
    assert resp.status_code == 200
    assert "See the games" in resp.content.decode()


@pytest.mark.django_db
def test_set_language_switches_back_to_brazilian_portuguese(client):
    client.post("/i18n/setlang/", {"language": "en", "next": "/"})
    resp = client.post("/i18n/setlang/", {"language": "pt-br", "next": "/"}, follow=True)
    assert resp.status_code == 200
    assert "Ver os jogos" in resp.content.decode()


@pytest.mark.django_db
def test_language_selector_offers_brazilian_portuguese_selected(client):
    body = client.get("/").content.decode()
    assert '<option value="pt-br" selected>PT-BR</option>' in body
    assert '<option value="en">EN</option>' in body


@pytest.mark.django_db
@pytest.mark.parametrize("path", ["/register/", "/login/"])
def test_auth_pages_use_django_brazilian_portuguese_catalog(client, path):
    body = client.get(path).content.decode()
    assert "Usuário" in body
    assert "Senha" in body
    assert "Utilizador" not in body
    assert "Palavra-passe" not in body


@pytest.mark.django_db
def test_register_duplicate_username_error_uses_django_brazilian_portuguese_catalog(client):
    User.objects.create_user(username="alice", password="irrelevant")
    resp = client.post(
        "/register/",
        {
            "username": "alice",
            "email": "alice@example.com",
            "password1": "very-strong-pw-1",
            "password2": "very-strong-pw-1",
        },
    )
    body = resp.content.decode()
    assert resp.status_code == 200
    assert "Um usuário com este nome de usuário já existe." in body
    assert "utilizador" not in body.lower()


@pytest.mark.django_db
def test_login_error_uses_django_brazilian_portuguese_catalog(client):
    User.objects.create_user(username="alice", password="correct-pw-123")
    resp = client.post("/login/", {"username": "alice", "password": "wrong"})
    body = resp.content.decode()
    assert resp.status_code == 200
    assert "e senha corretos" in body
    assert "utilizador" not in body.lower()


@pytest.mark.django_db
def test_generic_portuguese_cookie_resolves_to_brazilian_portuguese(client, settings):
    settings.LANGUAGE_CODE = "en"
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = "pt"
    resp = client.get("/login/")
    assert resp.headers["Content-Language"] == "pt-br"
    assert "Usuário" in resp.content.decode()


@pytest.mark.django_db
@pytest.mark.parametrize("accept_language", ["pt", "pt-PT"])
def test_generic_portuguese_accept_language_resolves_to_brazilian_portuguese(
    client, settings, accept_language
):
    settings.LANGUAGE_CODE = "en"
    resp = client.get("/login/", HTTP_ACCEPT_LANGUAGE=accept_language)
    assert resp.headers["Content-Language"] == "pt-br"
    assert "Usuário" in resp.content.decode()


@pytest.mark.django_db
def test_password_change_pages_render_for_a_logged_in_user(client):
    User.objects.create_user(username="alice", password="pw-secret-123")
    client.login(username="alice", password="pw-secret-123")
    assert client.get("/password_change/").status_code == 200
    assert client.get("/password_change/done/").status_code == 200


@pytest.mark.django_db
def test_password_change_redirects_an_anonymous_user_to_login(client):
    resp = client.get("/password_change/")
    assert resp.status_code == 302
    assert resp.url.startswith("/login/")
