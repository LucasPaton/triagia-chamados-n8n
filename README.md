<p align="center"><img src="docs/banner.svg" width="100%" alt="TriagIA: triagem automática de chamados com IA e plano B por regras"></p>

<p align="center">
  <a href="https://github.com/LucasPaton/triagia-chamados-n8n/actions/workflows/ci.yml"><img src="https://github.com/LucasPaton/triagia-chamados-n8n/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/n8n_1.123-1E1B3A?style=flat-square&logo=n8n&logoColor=A78BFA" alt="n8n 1.123">
  <img src="https://img.shields.io/badge/Python_3.12-1E1B3A?style=flat-square&logo=python&logoColor=A78BFA" alt="Python 3.12">
  <img src="https://img.shields.io/badge/FastAPI-1E1B3A?style=flat-square&logo=fastapi&logoColor=A78BFA" alt="FastAPI">
  <img src="https://img.shields.io/badge/Docker_Compose-1E1B3A?style=flat-square&logo=docker&logoColor=A78BFA" alt="Docker Compose">
</p>

**O atendente recebe o chamado já classificado e resumido, e os urgentes vão sozinhos para o N2.**
O chamado chega por webhook no n8n, um LLM define categoria, prioridade e resumo, a API registra
e, se a prioridade for alta, escala. Sem LLM configurado (ou se ele falhar), regras por
palavra-chave assumem: roda com um `docker compose up`, sem chave e sem custo.

**[Arquitetura](#arquitetura) · [Como rodar](#como-rodar) · [Testes e CI](#testes-e-ci)**

![Fluxo de triagem no editor do n8n: webhook, classificação, registro, decisão por prioridade e escalonamento para o N2](docs/fluxo-n8n.png)

## Visão geral

Em suporte, boa parte do tempo vai em ler o chamado, decidir a categoria e a urgência e
encaminhar para quem resolve. Este projeto automatiza essa primeira etapa.

A classificação usa qualquer LLM compatível com a API de chat da OpenAI (Ollama local e
grátis, Groq, OpenAI etc.). Sem LLM configurado, ou se ele falhar ou responder fora do
formato, a API usa **regras por palavra-chave**.

![Execução de um chamado urgente no n8n: o caminho percorrido termina em "Escalar para N2"](docs/exemplo-triagem.png)

## O que o projeto demonstra

- **Automação com n8n versionada no Git**: o fluxo `n8n/triagem.json` é importado e ativado ao subir o container.
- **IA com plano B**: a resposta do LLM é validada; erro, tempo esgotado ou formato inválido caem para as regras.
- **API REST com validação na fronteira** (FastAPI + Pydantic), mesmo para o que vem do n8n.
- **Teste de ponta a ponta no CI**: o GitHub Actions sobe n8n e API com Docker Compose e envia chamados pelo webhook.

## Arquitetura

```mermaid
flowchart LR
    U["Formulário, chat<br/>ou outro sistema"] -- "POST /webhook/chamado" --> W
    subgraph n8n["Fluxo no n8n"]
        W["Novo chamado<br/>(webhook)"] --> C["Classificar"]
        C --> R["Registrar chamado"]
        R --> I{"Prioridade alta?"}
        I -- sim --> E["Escalar para N2"] --> RE["Responder"]
        I -- não --> RN["Responder"]
    end
    C -- "POST /classificar" --> API
    R -- "POST /chamados" --> API
    E -- "POST /chamados/{id}/escalar" --> API
    API["API FastAPI"] --> DB[("SQLite")]
    API -. "opcional" .-> LLM["LLM compatível<br/>com OpenAI"]
```

| Parte | Arquivo | Papel |
|---|---|---|
| Fluxo | `n8n/triagem.json` | Fluxo versionado no Git, importado e ativado ao subir o n8n |
| Classificador | `triagem/classificador.py` | Chama o LLM com saída em JSON, valida a resposta e usa regras como reserva |
| API | `triagem/api.py` | Classifica, registra, lista e escala chamados, com validação de entrada |
| Teste ponta a ponta | `scripts/teste_ponta_a_ponta.sh` | Envia chamados ao webhook e confere o que foi registrado |
| Capturas | `scripts/captura_telas.py` | Gera as imagens deste README no CI, com Playwright |

## Como rodar

Requisito: Docker com Docker Compose.

```bash
git clone https://github.com/LucasPaton/triagia-chamados-n8n.git
cd triagia-chamados-n8n
docker compose up -d --build --wait
./scripts/teste_ponta_a_ponta.sh
```

No Windows (PowerShell), use `.\scripts\teste_ponta_a_ponta.ps1`.

Envie um chamado:

```bash
curl -X POST http://localhost:5678/webhook/chamado \
  -H 'Content-Type: application/json' \
  -d '{"titulo":"Internet caiu","descricao":"Ninguém do setor consegue acessar","solicitante":"ana"}'
```

Resposta (chamado registrado e escalado):

```json
{"id": 1, "titulo": "Internet caiu", "categoria": "rede", "prioridade": "alta",
 "resumo": "Internet caiu", "origem": "regras", "escalado": true, "...": "..."}
```

- n8n: <http://localhost:5678> (o fluxo aparece pronto para editar)
- Documentação da API: <http://localhost:8000/docs>

### Usando um LLM

Copie `.env.example` para `.env` e preencha. Exemplo grátis com [Ollama](https://ollama.com)
rodando na sua máquina:

```env
LLM_BASE_URL=http://host.docker.internal:11434/v1
LLM_MODEL=llama3.2
```

Depois rode `docker compose up -d` de novo. O campo `origem` da resposta mostra se a
classificação veio do `llm` ou das `regras`.

### Rotas da API

| Método | Rota | Descrição |
|---|---|---|
| `GET` | `/saude` | Verificação de saúde |
| `POST` | `/classificar` | Recebe `titulo` e `descricao` e devolve categoria, prioridade e resumo |
| `POST` | `/chamados` | Registra um chamado já classificado |
| `GET` | `/chamados?prioridade=alta` | Lista chamados, com filtro opcional |
| `POST` | `/chamados/{id}/escalar` | Marca o chamado como escalado para o N2 |

Categorias: `rede`, `acesso`, `hardware`, `sistema`, `outros`. Prioridades: `baixa`, `media`, `alta`.

## Testes e CI

- `pytest`: regras de classificação, resposta válida e inválida do LLM (com transporte
  HTTP simulado), LLM fora do ar e o fluxo da API.
- CI no GitHub Actions: lint (ruff), testes e um job que sobe o **n8n e a API com Docker
  Compose**, roda o teste de ponta a ponta pelo webhook e gera as capturas do n8n.

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest -q
```

## Decisões técnicas

- **Fluxo versionado no Git.** O `n8n/triagem.json` é importado e ativado pelo próprio
  container ao subir, então o fluxo que roda é sempre o que está no repositório.
- **IA com reserva.** A resposta do LLM é validada contra as categorias e prioridades
  permitidas. Resposta inválida, tempo esgotado ou erro de rede não derrubam a triagem:
  a API cai para as regras e registra o motivo no log.
- **Validação na fronteira.** Título, descrição, categoria e prioridade são validados pela
  API (Pydantic), mesmo vindo do n8n.

## Limitações e próximos passos

- Avisar o N2 por Telegram ou e-mail com um nó do próprio n8n.
- Painel com os chamados do dia por categoria e prioridade.

## Autor

Lucas Paton · [LinkedIn](https://www.linkedin.com/in/lucas-paton-120620268) · [GitHub](https://github.com/LucasPaton)
