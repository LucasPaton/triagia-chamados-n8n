"""API de chamados: classificação, registro, listagem e escalonamento."""

from __future__ import annotations

import logging
import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from triagem.classificador import Categoria, Classificacao, Prioridade, classificar

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("triagem")

app = FastAPI(title="TriagIA: triagem de chamados", version="1.0.0")

SCHEMA = """
CREATE TABLE IF NOT EXISTS chamados (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    titulo      TEXT NOT NULL,
    descricao   TEXT NOT NULL,
    solicitante TEXT,
    categoria   TEXT NOT NULL,
    prioridade  TEXT NOT NULL,
    resumo      TEXT NOT NULL,
    origem      TEXT NOT NULL,
    escalado    INTEGER NOT NULL DEFAULT 0,
    criado_em   TEXT NOT NULL
)
"""


@contextmanager
def conexao() -> Iterator[sqlite3.Connection]:
    con = sqlite3.connect(os.getenv("DB_PATH", "chamados.db"))
    con.row_factory = sqlite3.Row
    try:
        con.execute(SCHEMA)
        yield con
        con.commit()
    finally:
        con.close()


class ChamadoEntrada(BaseModel):
    titulo: str = Field(min_length=3, max_length=200)
    descricao: str = Field(default="", max_length=5000)


class ChamadoNovo(ChamadoEntrada):
    solicitante: str | None = Field(default=None, max_length=200)
    categoria: Categoria
    prioridade: Prioridade
    resumo: str = Field(max_length=300)
    origem: str = "regras"


class Chamado(ChamadoNovo):
    id: int
    escalado: bool
    criado_em: str


def _buscar(con: sqlite3.Connection, chamado_id: int) -> Chamado:
    linha = con.execute("SELECT * FROM chamados WHERE id = ?", (chamado_id,)).fetchone()
    if linha is None:
        raise HTTPException(status_code=404, detail="Chamado não encontrado")
    return Chamado(**dict(linha))


@app.get("/saude")
def saude() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/classificar")
def classificar_chamado(entrada: ChamadoEntrada) -> Classificacao:
    return classificar(entrada.titulo, entrada.descricao)


@app.post("/chamados", status_code=201)
def criar_chamado(novo: ChamadoNovo) -> Chamado:
    with conexao() as con:
        cursor = con.execute(
            "INSERT INTO chamados (titulo, descricao, solicitante, categoria, prioridade, resumo,"
            " origem, criado_em) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                novo.titulo,
                novo.descricao,
                novo.solicitante,
                novo.categoria,
                novo.prioridade,
                novo.resumo,
                novo.origem,
                datetime.now(UTC).isoformat(timespec="seconds"),
            ),
        )
        chamado = _buscar(con, cursor.lastrowid)
    log.info("chamado %s registrado: %s/%s", chamado.id, chamado.categoria, chamado.prioridade)
    return chamado


@app.get("/chamados")
def listar_chamados(prioridade: Prioridade | None = None) -> list[Chamado]:
    sql, params = "SELECT * FROM chamados", ()
    if prioridade:
        sql, params = sql + " WHERE prioridade = ?", (prioridade,)
    with conexao() as con:
        return [Chamado(**dict(linha)) for linha in con.execute(sql + " ORDER BY id DESC", params)]


@app.post("/chamados/{chamado_id}/escalar")
def escalar_chamado(chamado_id: int) -> Chamado:
    with conexao() as con:
        _buscar(con, chamado_id)
        con.execute("UPDATE chamados SET escalado = 1 WHERE id = ?", (chamado_id,))
        chamado = _buscar(con, chamado_id)
    # Só registra em log. Para avisar alguém, adicione um nó de Telegram ou e-mail no n8n.
    log.warning("chamado %s escalado para o N2: %s", chamado.id, chamado.resumo)
    return chamado
