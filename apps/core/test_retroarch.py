"""The scripts that point RetroArch at this site: what the guide serves, and what the shell one
does to a retroarch.cfg and the keychain beside it."""

import shutil
import subprocess
from http import HTTPStatus

import pytest

from apps.core.setup_scripts import UTF8_BOM

SH_PATH = "/docs/retroarch-setup.sh"
PS1_PATH = "/docs/retroarch-setup.ps1"
SERVER_URL = "http://testserver"
OLD_HOST = "http://old.example"

# RetroArch 1.22: the login lives in retroarch.cfg itself.
CONFIG = f"""video_driver = "gl"
cheevos_custom_host = "{OLD_HOST}"
cheevos_enable = "false"
cheevos_password = "secret-pw"
cheevos_token = "c2VjcmV0"
cheevos_username = "player"
menu_driver = "ozone"
"""
EMPTIED_LOGIN = 'cheevos_password = ""\ncheevos_token = ""\ncheevos_username = ""\n'
# From the next release: the login moves to retroarch-keychain.cfg, sealed.
KEYCHAIN = """cheevos_password = "sealed:AAAA"
cheevos_token = "sealed:BBBB"
cheevos_username = "sealed:CCCC"
keychain_version = "1"
"""
SECRETS = ("secret-pw", "c2VjcmV0", "player", "sealed:")

needs_shell = pytest.mark.skipif(
    shutil.which("sh") is None or shutil.which("awk") is None, reason="needs sh and awk"
)


def _download(client, path, language="en"):
    response = client.get(path, HTTP_ACCEPT_LANGUAGE=language)
    assert response.status_code == HTTPStatus.OK
    return response, response.content.decode()


@pytest.mark.parametrize(
    ("path", "filename"),
    [(SH_PATH, "retroplatinas-retroarch.sh"), (PS1_PATH, "retroplatinas-retroarch.ps1")],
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
    assert client.get("/docs/retroarch-setup.exe").status_code == HTTPStatus.NOT_FOUND


def test_the_scripts_speak_the_readers_language(client):
    _response, body = _download(client, SH_PATH, language="pt-br")

    assert "Pronto" in body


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


def _file(folder, name, content):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_text(content)
    return path


def _config(folder, content=CONFIG):
    return _file(folder, "retroarch.cfg", content)


def _backups(path):
    return list(path.parent.glob(f"{path.name}.retroplatinas-backup-*"))


@needs_shell
def test_the_script_sets_the_host_empties_the_login_and_keeps_a_backup(client, tmp_path):
    config = _config(tmp_path / "retroarch")

    result = _run(client, tmp_path, str(config))

    assert result.returncode == 0, result.stderr
    assert config.read_text() == (
        'video_driver = "gl"\n'
        f'cheevos_custom_host = "{SERVER_URL}"\n'
        'cheevos_enable = "true"\n' + EMPTIED_LOGIN + 'menu_driver = "ozone"\n'
    )
    assert [backup.read_text() for backup in _backups(config)] == [CONFIG]


@needs_shell
def test_the_script_adds_the_host_when_the_file_has_none(client, tmp_path):
    config = _config(tmp_path / "retroarch", 'video_driver = "gl"\n')

    _run(client, tmp_path, str(config))

    assert config.read_text() == (
        f'video_driver = "gl"\ncheevos_custom_host = "{SERVER_URL}"\ncheevos_enable = "true"\n'
    )


@needs_shell
def test_the_script_empties_the_login_in_the_keychain_beside_the_config(client, tmp_path):
    folder = tmp_path / "retroarch"
    config = _config(folder, 'video_driver = "gl"\n')
    keychain = _file(folder, "retroarch-keychain.cfg", KEYCHAIN)

    result = _run(client, tmp_path, str(config))

    assert result.returncode == 0, result.stderr
    assert keychain.read_text() == EMPTIED_LOGIN + 'keychain_version = "1"\n'
    assert "cheevos_custom_host" not in keychain.read_text()
    assert [backup.read_text() for backup in _backups(keychain)] == [KEYCHAIN]


@needs_shell
def test_undo_empties_the_host_and_the_login(client, tmp_path):
    config = _config(tmp_path / "retroarch")

    result = _run(client, tmp_path, "--undo", str(config))

    edited = config.read_text()
    assert result.returncode == 0, result.stderr
    assert 'cheevos_custom_host = ""\n' in edited
    assert 'cheevos_enable = "false"\n' in edited
    assert not any(secret in edited for secret in SECRETS)


@needs_shell
def test_a_second_run_in_the_same_second_keeps_the_first_backup(client, tmp_path):
    config = _config(tmp_path / "retroarch")

    _run(client, tmp_path, str(config))
    _run(client, tmp_path, "--undo", str(config))

    backups = sorted(backup.read_text() for backup in _backups(config))
    assert len(backups) == 2
    assert CONFIG in backups


@needs_shell
@pytest.mark.parametrize(
    ("env", "folder"),
    [
        ({}, ".config/retroarch"),
        ({"XDG_CONFIG_HOME": "XDG"}, "XDG/retroarch"),
        ({}, ".var/app/org.libretro.RetroArch/config/retroarch"),
        ({}, "snap/retroarch/current/.config/retroarch"),
    ],
)
def test_the_script_finds_the_config_where_retroarch_keeps_it_on_linux(
    client, tmp_path, env, folder
):
    absolute_env = {key: str(tmp_path / value) for key, value in env.items()}
    config = _config(tmp_path / folder)

    result = _run(client, tmp_path, env=absolute_env)

    assert result.returncode == 0, result.stderr
    assert f'cheevos_custom_host = "{SERVER_URL}"' in config.read_text()


@needs_shell
def test_the_script_stops_without_a_config(client, tmp_path):
    result = _run(client, tmp_path)

    assert result.returncode != 0
    assert "retroarch.cfg" in result.stderr


def test_the_guide_leads_with_retroarch_and_offers_duckstation_after(client, db):
    body = client.get("/docs/getting-started/").content.decode()

    assert body.index(SH_PATH) < body.index("/docs/duckstation-setup.sh")
    assert PS1_PATH in body
    assert f'cheevos_custom_host = "{SERVER_URL}"' in body
