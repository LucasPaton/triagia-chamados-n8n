# Versao PowerShell de teste_ponta_a_ponta.sh: envia chamados ao webhook do n8n e confere a API.
# Uso: docker compose up -d --build --wait; .\scripts\teste_ponta_a_ponta.ps1
$ErrorActionPreference = 'Stop'
$N8N = if ($env:N8N_URL) { $env:N8N_URL } else { 'http://localhost:5678' }
$API = if ($env:API_URL) { $env:API_URL } else { 'http://localhost:8000' }

function Send-Chamado([hashtable]$Chamado) {
  $corpo = [Text.Encoding]::UTF8.GetBytes(($Chamado | ConvertTo-Json -Compress))
  for ($i = 1; $i -le 20; $i++) {
    try {
      return Invoke-RestMethod -Method Post "$N8N/webhook/chamado" -Body $corpo -ContentType 'application/json; charset=utf-8'
    } catch {
      if ($i -eq 20) { throw }
      Start-Sleep 3
    }
  }
}
function Assert-Igual($Atual, $Esperado, [string]$Campo) {
  if ("$Atual" -ne "$Esperado") { throw "${Campo}: esperava '$Esperado', veio '$Atual'" }
}

Write-Host "1) chamado urgente: deve ser escalado"
$r = Send-Chamado @{ titulo = 'Sistema de vendas fora do ar'; descricao = 'Clientes reclamando desde as 9h'; solicitante = 'ana' }
Write-Host "   $($r | ConvertTo-Json -Compress)"
Assert-Igual $r.prioridade 'alta' 'prioridade'
Assert-Igual $r.escalado $true 'escalado'

Write-Host "2) duvida simples: prioridade baixa, sem escalar"
$r = Send-Chamado @{ titulo = "D$([char]0xFA)vida sobre o relat$([char]0xF3)rio mensal"; descricao = 'Quando possivel, me expliquem o filtro' }
Write-Host "   $($r | ConvertTo-Json -Compress)"
Assert-Igual $r.prioridade 'baixa' 'prioridade'
Assert-Igual $r.escalado $false 'escalado'

Write-Host "3) a API tem os 2 chamados, 1 escalado"
$chamados = @(Invoke-RestMethod "$API/chamados" | ForEach-Object { $_ })  # desdobra a lista no PowerShell 5.1
$escalados = @($chamados | Where-Object { $_.escalado }).Count
if ($chamados.Count -lt 2 -or $escalados -lt 1) { throw "API com $($chamados.Count) chamados e $escalados escalados" }

Write-Host "OK: fluxo de ponta a ponta funcionando"
