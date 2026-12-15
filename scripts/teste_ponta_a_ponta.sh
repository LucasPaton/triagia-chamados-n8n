#!/usr/bin/env bash
# Envia chamados ao webhook do n8n e confere o que a API registrou.
# Uso: docker compose up -d --build --wait && ./scripts/teste_ponta_a_ponta.sh
set -euo pipefail

N8N=${N8N_URL:-http://localhost:5678}
API=${API_URL:-http://localhost:8000}

enviar() {
  curl -sf --retry 20 --retry-delay 3 --retry-all-errors \
    -H 'Content-Type: application/json' -d "$1" "$N8N/webhook/chamado"
}

campo() { python3 -c "import json,sys; print(json.load(sys.stdin)$1)"; }

echo "1) chamado urgente: deve ser escalado"
r=$(enviar '{"titulo":"Sistema de vendas fora do ar","descricao":"Clientes reclamando desde as 9h","solicitante":"ana"}')
echo "   $r"
[ "$(echo "$r" | campo "['prioridade']")" = "alta" ]
[ "$(echo "$r" | campo "['escalado']")" = "True" ]

echo "2) dúvida simples: prioridade baixa, sem escalar"
r=$(enviar '{"titulo":"Dúvida sobre o relatório mensal","descricao":"Quando possível, me expliquem o filtro"}')
echo "   $r"
[ "$(echo "$r" | campo "['prioridade']")" = "baixa" ]
[ "$(echo "$r" | campo "['escalado']")" = "False" ]

echo "3) a API tem os 2 chamados, 1 escalado"
total=$(curl -sf "$API/chamados" | campo ".__len__()")
escalados=$(curl -sf "$API/chamados" | python3 -c "import json,sys; print(sum(c['escalado'] for c in json.load(sys.stdin)))")
[ "$total" -ge 2 ] && [ "$escalados" -ge 1 ]

echo "OK: fluxo de ponta a ponta funcionando"
