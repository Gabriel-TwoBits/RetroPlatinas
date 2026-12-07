"""The scripts that point DuckStation at this site: what the guide serves, and what the shell one
does to a settings.ini."""

import shutil
import subprocess
from http import HTTPStatus

import pytest

from apps.core.setup_scripts import UTF8_BOM

SH_PATH = "/docs/duckstation-setup.sh"
PS1_PATH = "/docs/duckstation-setup.ps1"
SERVER_URL = "http://testserver"
OLD_HOST = "http://old.example"

SETTINGS = """[Main]
SettingsVersion = 3

[Cheevos]
Enabled = true
Host = http://old.example
Username = player
Token = c2VjcmV0
AvatarURL = https://media.retroachievements.org/UserPic/player.png
LoginTimestamp = 1764000000

[Display]
Scale = 3
"""
LOGIN_LINES = ("Username = ", "Token = ", "AvatarURL = ", "LoginTimestamp = ")

needs_shell = pytest.mark.skipif(
    shutil.which("sh") is None or shutil.which("awk") is None, reason="needs sh and awk"
)


def _download(client, path, language="en"):
    response = client.get(path, HTTP_ACCEPT_LANGUAGE=language)
    assert response.status_code == HTTPStatus.OK
    return response, response.content.decode()


@pytest.mark.parametrize(
    ("path", "filename"),
    [(SH_PATH, "retroplatinas-duckstation.sh"), (PS1_PATH, "retroplatinas-duckstation.ps1")],
)
def test_each_script_downloads_with_this_sites_address(client, path, filename):
    response, body = _download(client, path)

    assert response["Content-Disposition"] == f'attachment; filename="{filename}"'
    assert SERVER_URL in body
    assert "{{" not in body and "{%" not in body


def test_the_windows_script_starts_with_a_byte_order_mark_so_powershell_reads_utf8(client):
    _response, body = _download(client, PS1_PATH)

    assert body.startswith(UTF8_BOM)


def test_an_unknown_script_is_not_found(client):
    assert client.get("/docs/duckstation-setup.exe").status_code == HTTPStatus.NOT_FOUND


def test_the_scripts_speak_the_readers_language(client):
    _response, body = _download(client, SH_PATH, language="pt-br")

    assert "Pronto" in body


def test_the_guide_links_both_scripts(client, db):
    body = client.get("/docs/getting-started/").content.decode()

    assert SH_PATH in body
    assert PS1_PATH in body


def _run(client, tmp_path, *arguments, env=None):
    script = tmp_path / "setup.sh"
    script.write_text(_download(client, SH_PATH, language="pt-br")[1])
    return subprocess.run(
        ["sh", str(script), *arguments],
        env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), **(env or {})},
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=False,
    )


def _settings_file(folder, content=SETTINGS):
    folder.mkdir(parents=True, exist_ok=True)
    settings = folder / "settings.ini"
    settings.write_text(content)
    return settings


def _backups(settings):
    return list(settings.parent.glob("settings.ini.retroplatinas-backup-*"))


@needs_shell
def test_the_script_sets_the_host_drops_the_login_and_keeps_a_backup(client, tmp_path):
    settings = _settings_file(tmp_path / "duckstation")

    result = _run(client, tmp_path, str(settings))

    edited = settings.read_text()
    assert result.returncode == 0, result.stderr
    assert f"Host = {SERVER_URL}" in edited
    assert OLD_HOST not in edited
    assert not any(line in edited for line in LOGIN_LINES)
    assert "Enabled = true" in edited and "Scale = 3" in edited
    assert f"[Cheevos]\nEnabled = true\nHost = {SERVER_URL}\n\n[Display]" in edited
    assert [backup.read_text() for backup in _backups(settings)] == [SETTINGS]


@needs_shell
def test_a_second_run_in_the_same_second_keeps_the_first_backup(client, tmp_path):
    settings = _settings_file(tmp_path / "duckstation")

    _run(client, tmp_path, str(settings))
    _run(client, tmp_path, "--undo", str(settings))

    backups = sorted(backup.read_text() for backup in _backups(settings))
    assert len(backups) == 2
    assert SETTINGS in backups


@needs_shell
def test_the_script_adds_the_section_when_the_file_has_none(client, tmp_path):
    settings = _settings_file(tmp_path / "duckstation", "[Main]\nSettingsVersion = 3\n")

    _run(client, tmp_path, str(settings))

    assert settings.read_text().endswith(f"\n[Cheevos]\nHost = {SERVER_URL}\n")


@needs_shell
def test_undo_removes_the_host_and_the_login(client, tmp_path):
    settings = _settings_file(tmp_path / "duckstation")

    result = _run(client, tmp_path, "--undo", str(settings))

    edited = settings.read_text()
    assert result.returncode == 0, result.stderr
    assert "Host = " not in edited
    assert not any(line in edited for line in LOGIN_LINES)
    assert "[Cheevos]\nEnabled = true\n" in edited


@needs_shell
@pytest.mark.parametrize(
    ("env", "folder"),
    [({}, ".local/share/duckstation"), ({"XDG_CONFIG_HOME": "XDG"}, "XDG/duckstation")],
)
def test_the_script_finds_settings_where_duckstation_keeps_them_on_linux(
    client, tmp_path, env, folder
):
    absolute_env = {key: str(tmp_path / value) for key, value in env.items()}
    settings = _settings_file(tmp_path / folder)

    result = _run(client, tmp_path, env=absolute_env)

    assert result.returncode == 0, result.stderr
    assert f"Host = {SERVER_URL}" in settings.read_text()


@needs_shell
def test_the_script_stops_without_a_settings_file(client, tmp_path):
    result = _run(client, tmp_path)

    assert result.returncode != 0
    assert "settings.ini" in result.stderr
    assert not (tmp_path / ".local").exists()
