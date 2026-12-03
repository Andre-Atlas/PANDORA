from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from pandora_api.adaptadores.http.app import criar_app
from pandora_api.adaptadores.http.conteiner import Conteiner
from pandora_api.config import Config

_HOSTS_LAN = (
    r"localhost|127\.0\.0\.1|10\.\d{1,3}\.\d{1,3}\.\d{1,3}|"
    r"172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}|"
    r"192\.168\.\d{1,3}\.\d{1,3}|[a-zA-Z0-9-]{1,63}\.local"
)
REGEX_LAN = rf"^(http://({_HOSTS_LAN}):3000|https://({_HOSTS_LAN})(:\d{{1,5}})?)$"


def test_cors_aceita_origens_da_rede_local_e_bloqueia_externas(
    monkeypatch: pytest.MonkeyPatch,
    conteiner: Conteiner,
) -> None:
    monkeypatch.setenv("PANDORA_DB_URL", "postgresql://pandora:pandora@localhost:5434/pandora")
    monkeypatch.setenv("PANDORA_MODELO_CLASSIFICADOR", "modelo.joblib")
    monkeypatch.setenv("PANDORA_ORIGENS_CORS", "http://localhost:3000")
    monkeypatch.setenv("PANDORA_ORIGENS_CORS_REGEX", REGEX_LAN)

    config = Config.do_ambiente()
    assert config.origens_cors_regex == REGEX_LAN

    cliente = TestClient(
        criar_app(
            conteiner,
            origens_cors=config.origens_cors,
            origens_cors_regex=config.origens_cors_regex,
        )
    )

    for origem_valida in (
        "http://localhost:3000",
        "http://192.168.1.42:3000",
        "http://10.0.0.15:3000",
        "http://172.16.5.8:3000",
        "http://macbook-andre.local:3000",
        "https://192.168.1.42",
        "https://localhost",
        "https://macbook-andre.local:8443",
    ):
        resp_opt = cliente.options(
            "/saude",
            headers={"Origin": origem_valida, "Access-Control-Request-Method": "GET"},
        )
        assert resp_opt.headers.get("access-control-allow-origin") == origem_valida
        resp_get = cliente.get("/saude", headers={"Origin": origem_valida})
        assert resp_get.headers.get("access-control-allow-origin") == origem_valida

    for origem_invalida in (
        "https://evil.example.com",
        "http://192.168.1.42.evil.com:3000",
        "http://172.32.0.1:3000",
        "http://192.168.1.42:9999",
        "http://atacante.local",
        "http://192.168.1.42",
        "https://192.168.1.42.evil.com",
        "https://evil.example.com:443",
    ):
        resp_opt = cliente.options(
            "/saude",
            headers={"Origin": origem_invalida, "Access-Control-Request-Method": "GET"},
        )
        assert "access-control-allow-origin" not in resp_opt.headers


def test_cors_aceita_apenas_regex_ou_desliga_com_vazio(
    monkeypatch: pytest.MonkeyPatch,
    conteiner: Conteiner,
) -> None:
    monkeypatch.setenv("PANDORA_DB_URL", "postgresql://pandora:pandora@localhost:5434/pandora")
    monkeypatch.setenv("PANDORA_MODELO_CLASSIFICADOR", "modelo.joblib")
    monkeypatch.setenv("PANDORA_ORIGENS_CORS_REGEX", "   ")
    assert Config.do_ambiente().origens_cors_regex is None

    app_so_regex = TestClient(criar_app(conteiner, origens_cors=(), origens_cors_regex=REGEX_LAN))
    assert app_so_regex.get("/saude", headers={"Origin": "http://192.168.0.10:3000"}).headers.get(
        "access-control-allow-origin"
    ) == "http://192.168.0.10:3000"

    app_sem_cors = TestClient(criar_app(conteiner, origens_cors=(), origens_cors_regex="   "))
    assert "access-control-allow-origin" not in app_sem_cors.get(
        "/saude", headers={"Origin": "http://192.168.0.10:3000"}
    ).headers


def test_cors_rejeita_regex_invalida(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PANDORA_DB_URL", "postgresql://pandora:pandora@localhost:5434/pandora")
    monkeypatch.setenv("PANDORA_MODELO_CLASSIFICADOR", "modelo.joblib")
    monkeypatch.setenv("PANDORA_ORIGENS_CORS_REGEX", "[invalida")
    with pytest.raises(RuntimeError, match="PANDORA_ORIGENS_CORS_REGEX"):
        Config.do_ambiente()
