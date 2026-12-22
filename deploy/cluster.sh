#!/usr/bin/env bash
# Create the kind cluster and load the demo images. Never touches ~/.kube/config.
set -euo pipefail
cd "$(dirname "$0")/.."
NAME=incident-bench
export KUBECONFIG="$PWD/.state/admin.kubeconfig"
mkdir -p .state
R=registry.shop.internal

docker build -q -t $R/model:1.0.0 -t $R/gateway:1.0.0 -t $R/prober:1.0.0 app
docker build -q -t $R/model:1.1.0 --build-arg WEIGHTS=1.1.0 app
docker build -q -t $R/gateway:1.1.0 --build-arg MAX_CHARS=3 app
docker pull -q redis:7.4.1-alpine

kind get clusters 2>/dev/null | grep -qx $NAME ||
  kind create cluster --name $NAME --image kindest/node:v1.32.2 --config deploy/kind.yaml --wait 120s

# Loaded as a single-platform archive: `kind load docker-image` fails on multi-arch
# images when docker uses the containerd image store.
docker save --platform linux/amd64 -o .state/images.tar redis:7.4.1-alpine \
  $R/{model,gateway,prober}:1.0.0 $R/{model,gateway}:1.1.0
kind load image-archive --name $NAME .state/images.tar
rm .state/images.tar

kubectl apply -f deploy/rbac.yaml

kubectl -n kube-system rollout status ds/kindnet --timeout 60s
# grep -c, not -q: -q exits early, kubectl gets SIGPIPE, and pipefail turns a match into "false"
if kubectl -n kube-system logs ds/kindnet | grep -c "error syncing nftables"; then
  echo "kindnet cannot enforce NetworkPolicy on this kernel: installing kube-router's firewall"
  docker pull -q cloudnativelabs/kube-router:v2.4.1
  docker save --platform linux/amd64 -o .state/kr.tar cloudnativelabs/kube-router:v2.4.1
  kind load image-archive --name $NAME .state/kr.tar
  rm .state/kr.tar
  kubectl apply -f deploy/kube-router.yaml
  kubectl -n kube-system rollout status ds/kube-router --timeout 90s
fi

# A kubeconfig that holds only the read-only ServiceAccount's token.
SERVER=$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')
kubectl config view --raw --minify -o jsonpath='{.clusters[0].cluster.certificate-authority-data}' |
  base64 -d >.state/ca.crt
RO="kubectl --kubeconfig .state/viewer.kubeconfig config"
rm -f .state/viewer.kubeconfig
$RO set-cluster shop --server "$SERVER" --certificate-authority .state/ca.crt --embed-certs >/dev/null
$RO set-credentials viewer --token "$(kubectl -n oncall create token viewer --duration 24h)" >/dev/null
$RO set-context shop --cluster shop --user viewer --namespace shop >/dev/null
$RO use-context shop
