"""Classificação de chamados: LLM quando configurado, regras como reserva.

O LLM é qualquer servidor compatível com a API de chat da OpenAI (Ollama local,
Groq, OpenAI etc.), configurado por variáveis de ambiente. Sem configuração, ou
se o LLM falhar ou responder fora do formato, valem as regras por palavra-chave.
"""

from __future__ import annotations

import json
import logging
import os
import re
import unicodedata
from typing import Literal

import httpx
from pydantic import BaseModel, ValidationError

log = logging.getLogger(__name__)

Categoria = Literal["rede", "acesso", "hardware", "sistema", "outros"]
Prioridade = Literal["baixa", "media", "alta"]


class Classificacao(BaseModel):
    categoria: Categoria
    prioridade: Prioridade
    resumo: str
    origem: Literal["llm", "regras"] = "regras"


# Ordem importa: a primeira categoria com palavra encontrada vence.
PALAVRAS_CATEGORIA: dict[str, tuple[str, ...]] = {
    "acesso": ("senha", "login", "bloquead", "permissao", "acesso negado", "conta", "autentica"),
    "rede": ("internet", "wi-fi", "wifi", "rede", "conexao", "vpn", "dns", "lent", "ping", "caiu"),
    "hardware": ("impressora", "monitor", "teclado", "mouse", "notebook", "nao liga", "tela preta"),
    "sistema": ("sistema", "erro", "travando", "trava", "bug", "aplicativo", "app", "pagina"),
}
PALAVRAS_ALTA = (
    "urgente",
    "parad",
    "fora do ar",
    "ninguem consegue",
    "todos",
    "toda a equipe",
    "sem acesso",
    "producao",
    "clientes reclamando",
)
PALAVRAS_BAIXA = ("duvida", "quando possivel", "sugestao", "melhoria", "sem pressa")

PROMPT_SISTEMA = (
    "Você faz a triagem de chamados de suporte de TI. Responda só com um objeto JSON com as "
    'chaves "categoria" (uma de: rede, acesso, hardware, sistema, outros), "prioridade" '
    '(uma de: baixa, media, alta) e "resumo" (uma frase curta em português). Prioridade alta '
    "quando há serviço parado, muitas pessoas afetadas ou impacto em clientes."
)


def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return sem_acento.lower()


def _resumir(titulo: str, descricao: str, limite: int = 120) -> str:
    base = titulo.strip() or descricao.strip()
    primeira_frase = re.split(r"(?<=[.!?])\s", base, maxsplit=1)[0]
    return primeira_frase if len(primeira_frase) <= limite else primeira_frase[: limite - 1] + "…"


def classificar_por_regras(titulo: str, descricao: str) -> Classificacao:
    texto = _normalizar(f"{titulo} {descricao}")
    categoria = next(
        (cat for cat, palavras in PALAVRAS_CATEGORIA.items() if any(p in texto for p in palavras)),
        "outros",
    )
    if any(p in texto for p in PALAVRAS_ALTA):
        prioridade = "alta"
    elif any(p in texto for p in PALAVRAS_BAIXA):
        prioridade = "baixa"
    else:
        prioridade = "media"
    return Classificacao(
        categoria=categoria, prioridade=prioridade, resumo=_resumir(titulo, descricao)
    )


def classificar_por_llm(
    titulo: str, descricao: str, cliente: httpx.Client | None = None
) -> Classificacao:
    base_url = os.environ["LLM_BASE_URL"].rstrip("/")
    cabecalhos = {}
    if chave := os.getenv("LLM_API_KEY"):
        cabecalhos["Authorization"] = f"Bearer {chave}"
    corpo = {
        "model": os.environ["LLM_MODEL"],
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": PROMPT_SISTEMA},
            {"role": "user", "content": f"Título: {titulo}\nDescrição: {descricao}"},
        ],
    }
    cliente = cliente or httpx.Client(timeout=float(os.getenv("LLM_TIMEOUT", "15")))
    resposta = cliente.post(f"{base_url}/chat/completions", json=corpo, headers=cabecalhos)
    resposta.raise_for_status()
    conteudo = resposta.json()["choices"][0]["message"]["content"]
    dados = json.loads(conteudo)
    return Classificacao(**dados, origem="llm")


def classificar(titulo: str, descricao: str, cliente: httpx.Client | None = None) -> Classificacao:
    if os.getenv("LLM_BASE_URL") and os.getenv("LLM_MODEL"):
        try:
            return classificar_por_llm(titulo, descricao, cliente)
        except (httpx.HTTPError, KeyError, IndexError, json.JSONDecodeError, ValidationError) as e:
            log.warning("LLM indisponível ou resposta inválida (%s); usando regras", e)
    return classificar_por_regras(titulo, descricao)
