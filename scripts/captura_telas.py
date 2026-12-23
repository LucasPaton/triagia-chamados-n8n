"""Captura o fluxo no editor do n8n e a execução de um chamado urgente.

Roda contra o ambiente do docker compose (usado no CI). Cria o usuário dono do n8n
de laboratório, envia um chamado pelo webhook e salva as telas em docs/.

Uso: python scripts/captura_telas.py
"""

import json
import os
import secrets
import urllib.request

from playwright.sync_api import sync_playwright

N8N = os.environ.get("N8N_URL", "http://localhost:5678")
FLUXO = "TriagemChamados1"
# Conta descartável do n8n de laboratório, criada só dentro do CI, com senha gerada a cada execução.
DONO = {
    "email": "lab@triagia.test",
    "firstName": "Lab",
    "lastName": "TriagIA",
    "password": "Lab" + secrets.token_hex(8) + "7",  # o n8n exige maiúscula e número
}
CHAMADO = {
    "titulo": "Sistema de vendas fora do ar",
    "descricao": "Lojas sem conseguir faturar desde as 9h, clientes aguardando no caixa",
    "solicitante": "loja-centro",
}


def enviar_chamado() -> dict:
    req = urllib.request.Request(
        f"{N8N}/webhook/chamado",
        data=json.dumps(CHAMADO).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


with sync_playwright() as p:
    navegador = p.chromium.launch()
    contexto = navegador.new_context(
        viewport={"width": 1440, "height": 810}, device_scale_factor=1, locale="pt-BR"
    )
    contexto.add_init_script("localStorage.setItem('N8N_THEME', 'dark')")
    contexto.request.post(f"{N8N}/rest/owner/setup", data=DONO)
    contexto.request.post(
        f"{N8N}/rest/login",
        data={"emailOrLdapLoginId": DONO["email"], "password": DONO["password"]},
    )
    pagina = contexto.new_page()

    pagina.goto(f"{N8N}/workflow/{FLUXO}")
    pagina.wait_for_selector("[data-test-id='canvas-node']", timeout=60_000)
    pagina.wait_for_timeout(2_000)
    pagina.mouse.click(1421, 23)  # fecha o aviso de fim de suporte do n8n v1 no topo
    pagina.wait_for_timeout(1_000)
    pagina.screenshot(path="docs/fluxo-n8n.png")

    print("resposta do webhook:", enviar_chamado())
    pagina.goto(f"{N8N}/workflow/{FLUXO}/executions")
    # A lista de execuções se atualiza sozinha, então "networkidle" nunca chega.
    pagina.wait_for_selector("iframe", timeout=60_000)
    pagina.get_by_text("Auto refresh").click()  # para de redesenhar a lista
    pagina.mouse.click(1421, 23)
    pagina.wait_for_timeout(5_000)
    pagina.screenshot(path="docs/exemplo-triagem.png")
    navegador.close()
