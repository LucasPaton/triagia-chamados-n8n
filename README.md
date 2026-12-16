# TriagIA

**Triagem automática de chamados com n8n e IA**

[![CI](https://github.com/LucasPaton/triagia-chamados-n8n/actions/workflows/ci.yml/badge.svg)](https://github.com/LucasPaton/triagia-chamados-n8n/actions/workflows/ci.yml)
![n8n](https://img.shields.io/badge/n8n-1.123-EA4B71?logo=n8n&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-REST-009688?logo=fastapi&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)

Automação de triagem de chamados de suporte: o chamado chega por **webhook no n8n**, é
classificado por **IA** (categoria, prioridade e resumo), registrado numa **API REST** e,
se a prioridade for alta, **escalado para o N2** automaticamente.

A classificação usa qualquer LLM compatível com a API de chat da OpenAI (Ollama local e
grátis, Groq, OpenAI etc.). Sem LLM configurado, ou se ele falhar ou responder fora do
formato, a API usa **regras por palavra-chave**. Assim o projeto roda sem chave e sem custo.

## Sobre

Em suporte, boa parte do tempo vai em ler o chamado, decidir a categoria e a urgência e
encaminhar para quem resolve. Este projeto automatiza essa primeira etapa: o atendente
recebe o chamado já classificado e resumido, e os urgentes vão direto para o segundo nível.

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

## Como rodar

Requisito: Docker com Docker Compose.

```bash
git clone https://github.com/LucasPaton/triagia-chamados-n8n.git
cd triagia-chamados-n8n
docker compose up -d --build --wait
./scripts/teste_ponta_a_ponta.sh
```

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

## API

| Método | Rota | Descrição |
|---|---|---|
| `GET` | `/saude` | Verificação de saúde |
| `POST` | `/classificar` | Recebe `titulo` e `descricao` e devolve categoria, prioridade e resumo |
| `POST` | `/chamados` | Registra um chamado já classificado |
| `GET` | `/chamados?prioridade=alta` | Lista chamados, com filtro opcional |
| `POST` | `/chamados/{id}/escalar` | Marca o chamado como escalado para o N2 |

Categorias: `rede`, `acesso`, `hardware`, `sistema`, `outros`. Prioridades: `baixa`, `media`, `alta`.

## Decisões

- **Fluxo versionado no Git.** O `n8n/triagem.json` é importado e ativado pelo próprio
  container ao subir, então o fluxo que roda é sempre o que está no repositório.
- **IA com reserva.** A resposta do LLM é validada contra as categorias e prioridades
  permitidas. Resposta inválida, tempo esgotado ou erro de rede não derrubam a triagem:
  a API cai para as regras e registra o motivo no log.
- **Validação na fronteira.** Título, descrição, categoria e prioridade são validados pela
  API (Pydantic), mesmo vindo do n8n.

## Testes

- `pytest`: regras de classificação, resposta válida e inválida do LLM (com transporte
  HTTP simulado), LLM fora do ar e o fluxo da API.
- CI no GitHub Actions: lint (ruff), testes e um job que sobe o **n8n e a API com Docker
  Compose** e roda o teste de ponta a ponta pelo webhook.

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest -q
```

## Próximos passos

- Avisar o N2 por Telegram ou e-mail com um nó do próprio n8n.
- Painel com os chamados do dia por categoria e prioridade.
