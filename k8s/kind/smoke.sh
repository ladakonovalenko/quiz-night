#!/bin/sh
# Quiz Night on a local Kubernetes (kind): build, deploy, wait, play one game.
# CI (.github/workflows/k8s.yml) and a laptop with Docker, kind and kubectl.
#
#   sh k8s/kind/smoke.sh            # creates the cluster "quiz" if missing
#   KEEP=1 sh k8s/kind/smoke.sh     # leave the port-forward and cluster for a look
#
# Secrets are random per run and exist only inside the cluster.
set -eu
cd "$(dirname "$0")/../.."
CLUSTER="${CLUSTER:-quiz}"
NS=quiz-night

random() { python3 -c 'import secrets; print(secrets.token_urlsafe(48))'; }

if ! kind get clusters | grep -qx "$CLUSTER"; then
  kind create cluster --name "$CLUSTER" --wait 120s
fi
kubectl config use-context "kind-$CLUSTER"

echo "== Image"
docker build -t quiz-night:kind .
kind load docker-image quiz-night:kind --name "$CLUSTER"

echo "== Postgres and Redis (kind only)"
kubectl create namespace quiz-deps --dry-run=client -o yaml | kubectl apply -f -
DB_PASSWORD="$(random)"
kubectl -n quiz-deps create secret generic postgres --from-literal=password="$DB_PASSWORD" \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f k8s/kind/deps.yaml
kubectl -n quiz-deps rollout status deploy/postgres --timeout=180s
kubectl -n quiz-deps rollout status deploy/redis --timeout=120s

echo "== Namespace, settings, secrets"
kubectl kustomize k8s/kind > /tmp/quiz-kind.yaml
# Namespace and ConfigMap first (the only objects without a component label): the
# migrate Job reads them. The Secret comes from this terminal, never from a file.
kubectl apply -f /tmp/quiz-kind.yaml --selector='!app.kubernetes.io/component'
kubectl -n "$NS" create secret generic quiz-night-secrets \
  --from-literal=JWT_SECRET="$(random)" \
  --from-literal=DJANGO_SECRET_KEY="$(random)" \
  --from-literal=METRICS_TOKEN="$(random)" \
  --from-literal=DATABASE_URL="postgresql://quiz:${DB_PASSWORD}@postgres.quiz-deps.svc:5432/quiz" \
  --from-literal=REDIS_URL="redis://redis.quiz-deps.svc:6379/0" \
  --dry-run=client -o yaml | kubectl apply -f -
unset DB_PASSWORD

echo "== Migrations (Job) before the app"
kubectl -n "$NS" delete job quiz-night-migrate --ignore-not-found
sed 's/image: quiz-night:latest/image: quiz-night:kind/' k8s/jobs/migrate.yaml | kubectl apply -f -
kubectl -n "$NS" wait --for=condition=complete job/quiz-night-migrate --timeout=300s

echo "== App: 2 web pods + worker"
kubectl apply -f /tmp/quiz-kind.yaml
kubectl -n "$NS" rollout status deploy/quiz-night-web --timeout=300s
kubectl -n "$NS" rollout status deploy/quiz-night-worker --timeout=300s
ready="$(kubectl -n "$NS" get deploy quiz-night-web -o jsonpath='{.status.readyReplicas}')"
[ "$ready" = 2 ] || { echo "expected 2 ready web pods, got $ready"; exit 1; }

echo "== Smoke game through the Service"
kubectl -n "$NS" port-forward svc/quiz-night-web 8080:80 >/tmp/quiz-port-forward.log 2>&1 &
PF=$!
trap '[ -n "${KEEP:-}" ] || kill "$PF" 2>/dev/null || true' EXIT
for _ in $(seq 30); do curl -fsS localhost:8080/health >/dev/null 2>&1 && break; sleep 1; done
python3 scripts/smoke_game.py --base http://localhost:8080 --register --behind-proxy
echo "K8S SMOKE OK"
