#!/usr/bin/env bash
# Instala/actualiza el stack de monitoreo en el Kubernetes de Docker Desktop.
# Uso (Git Bash, desde la raíz del repo):  bash scripts/instalar-monitoreo.sh
set -euo pipefail

echo ">> Contexto de Kubernetes: $(kubectl config current-context)"

helm repo add prometheus-community https://prometheus-community.github.io/helm-charts >/dev/null 2>&1 || true
helm repo update prometheus-community

echo ">> Instalando kube-prometheus-stack (Prometheus + Grafana + Alertmanager)..."
helm upgrade --install monitoring prometheus-community/kube-prometheus-stack \
  --namespace monitoring --create-namespace \
  -f monitoring/kube-prometheus-stack-values.yaml \
  --wait --timeout 10m

echo ">> Aplicando dashboard y alertas de la aplicación..."
kubectl apply -f monitoring/grafana-dashboard-lab3.yaml
kubectl apply -f monitoring/prometheus-rules-lab3.yaml

echo ">> Pods del namespace monitoring:"
kubectl get pods -n monitoring

PASS=$(kubectl get secret -n monitoring monitoring-grafana -o jsonpath='{.data.admin-password}' | base64 -d)
cat <<MSG

Listo.
  Grafana:    http://localhost:30030   usuario: admin   contraseña: ${PASS}
  Prometheus: http://localhost:30090
MSG
