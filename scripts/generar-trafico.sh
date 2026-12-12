#!/usr/bin/env bash
# Genera tráfico contra la app desplegada en Kubernetes para poblar el dashboard.
# Uso: bash scripts/generar-trafico.sh [URL] [SEGUNDOS]
#   bash scripts/generar-trafico.sh http://localhost:30080 300
URL="${1:-http://localhost:30080}"
DURACION="${2:-300}"
FIN=$(( $(date +%s) + DURACION ))
n=0
echo ">> Enviando tráfico a ${URL} durante ${DURACION}s (Ctrl+C para detener)"
while [ "$(date +%s)" -lt "$FIN" ]; do
  curl -s -o /dev/null "${URL}/"
  curl -s -o /dev/null "${URL}/api/v1/info"
  curl -s -o /dev/null "${URL}/api/v1/tasks"
  curl -s -o /dev/null -X POST "${URL}/api/v1/tasks" -H "Content-Type: application/json" -d "{\"title\":\"tarea-${n}\"}"
  # Algunas peticiones inválidas para ver códigos 4xx en el dashboard
  if (( n % 5 == 0 )); then
    curl -s -o /dev/null -X POST "${URL}/api/v1/tasks" -H "Content-Type: application/json" -d '{}'
    curl -s -o /dev/null "${URL}/no-existe"
  fi
  n=$((n + 1))
  (( n % 50 == 0 )) && echo "   ${n} ciclos enviados..."
  sleep 0.2
done
echo ">> Fin: ${n} ciclos."
