import json

import httpx
import pytest

from triagem.classificador import classificar, classificar_por_regras


@pytest.mark.parametrize(
    ("titulo", "descricao", "categoria", "prioridade"),
    [
        ("Internet caiu", "Ninguém consegue acessar nada no escritório", "rede", "alta"),
        ("Esqueci minha senha", "Preciso redefinir o login do e-mail", "acesso", "media"),
        ("Impressora não imprime", "Fica na fila e não sai papel", "hardware", "media"),
        ("Sistema de vendas fora do ar", "Erro 500 ao abrir", "sistema", "alta"),
        ("Dúvida sobre o relatório", "Quando possível, me explicam o filtro?", "outros", "baixa"),
        ("VPN muito lenta", "", "rede", "media"),
    ],
)
def test_regras(titulo, descricao, categoria, prioridade):
    c = classificar_por_regras(titulo, descricao)
    assert (c.categoria, c.prioridade, c.origem) == (categoria, prioridade, "regras")


def test_resumo_limita_tamanho():
    assert len(classificar_por_regras("x" * 300, "").resumo) == 120


def _cliente_llm(conteudo: str) -> httpx.Client:
    def responder(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/chat/completions")
        assert request.headers["authorization"] == "Bearer chave-teste"
        return httpx.Response(200, json={"choices": [{"message": {"content": conteudo}}]})

    return httpx.Client(transport=httpx.MockTransport(responder))


@pytest.fixture
def llm_configurado(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "http://llm.teste/v1")
    monkeypatch.setenv("LLM_MODEL", "modelo-teste")
    monkeypatch.setenv("LLM_API_KEY", "chave-teste")


def test_llm_resposta_valida(llm_configurado):
    conteudo = json.dumps({"categoria": "rede", "prioridade": "alta", "resumo": "Link caiu"})
    c = classificar("Sem internet", "", cliente=_cliente_llm(conteudo))
    assert (c.categoria, c.prioridade, c.origem) == ("rede", "alta", "llm")


@pytest.mark.parametrize(
    "conteudo",
    [
        "isto não é json",
        json.dumps({"categoria": "inventada", "prioridade": "alta", "resumo": "x"}),
        json.dumps({"prioridade": "alta"}),
    ],
)
def test_llm_invalido_cai_para_regras(llm_configurado, conteudo):
    c = classificar("Esqueci minha senha", "", cliente=_cliente_llm(conteudo))
    assert (c.categoria, c.origem) == ("acesso", "regras")


def test_llm_fora_do_ar_cai_para_regras(llm_configurado):
    def falhar(request):
        raise httpx.ConnectError("sem conexão")

    c = classificar(
        "Esqueci minha senha", "", cliente=httpx.Client(transport=httpx.MockTransport(falhar))
    )
    assert c.origem == "regras"
