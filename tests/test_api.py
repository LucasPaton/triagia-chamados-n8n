import pytest
from fastapi.testclient import TestClient

from triagem.api import app


@pytest.fixture
def cliente(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "teste.db"))
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    return TestClient(app)


def test_saude(cliente):
    assert cliente.get("/saude").json() == {"status": "ok"}


def test_fluxo_classificar_registrar_escalar(cliente):
    entrada = {"titulo": "Sistema fora do ar", "descricao": "Clientes reclamando"}
    classificacao = cliente.post("/classificar", json=entrada).json()
    assert classificacao["prioridade"] == "alta"

    r = cliente.post("/chamados", json={**entrada, **classificacao, "solicitante": "ana"})
    assert r.status_code == 201
    chamado = r.json()
    assert chamado["escalado"] is False

    escalado = cliente.post(f"/chamados/{chamado['id']}/escalar").json()
    assert escalado["escalado"] is True
    assert [c["id"] for c in cliente.get("/chamados?prioridade=alta").json()] == [chamado["id"]]
    assert cliente.get("/chamados?prioridade=baixa").json() == []


def test_validacao_na_entrada(cliente):
    assert cliente.post("/classificar", json={"titulo": "x"}).status_code == 422
    novo = {"titulo": "abc", "categoria": "inventada", "prioridade": "alta", "resumo": "x"}
    assert cliente.post("/chamados", json=novo).status_code == 422


def test_escalar_inexistente(cliente):
    assert cliente.post("/chamados/999/escalar").status_code == 404
