#!/usr/bin/env bash
set -Eeuo pipefail

CLUSTER_NAME="demo"
NAMESPACE="demo"
RELEASE_NAME="demo"
IMAGE_REPOSITORY="enterprisebot-service"
IMAGE_TAG="1.0.0"
IMAGE="${IMAGE_REPOSITORY}:${IMAGE_TAG}"
INGRESS_NGINX_VERSION="controller-v1.12.1"
INGRESS_MANIFEST="https://raw.githubusercontent.com/kubernetes/ingress-nginx/${INGRESS_NGINX_VERSION}/deploy/static/provider/kind/deploy.yaml"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

require_command() {
  command -v "$1" >/dev/null 2>&1 || {
    echo "ERROR: required command '$1' was not found in PATH." >&2
    exit 1
  }
}

for command_name in docker kind kubectl helm; do
  require_command "${command_name}"
done

if ! docker info >/dev/null 2>&1; then
  echo "ERROR: Docker is installed but the daemon is not reachable." >&2
  exit 1
fi

if ! kind get clusters 2>/dev/null | grep -Fxq "${CLUSTER_NAME}"; then
  kind_config="$(mktemp)"
  trap 'rm -f "${kind_config:-}"' EXIT
  cat >"${kind_config}" <<'YAML'
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes:
  - role: control-plane
    kubeadmConfigPatches:
      - |
        kind: InitConfiguration
        nodeRegistration:
          kubeletExtraArgs:
            node-labels: "ingress-ready=true"
    extraPortMappings:
      - containerPort: 80
        hostPort: 80
        protocol: TCP
      - containerPort: 443
        hostPort: 443
        protocol: TCP
YAML
  echo "Creating kind cluster '${CLUSTER_NAME}'..."
  kind create cluster --name "${CLUSTER_NAME}" --config "${kind_config}" --wait 180s
else
  echo "Reusing kind cluster '${CLUSTER_NAME}'."
fi

kubectl config use-context "kind-${CLUSTER_NAME}" >/dev/null
kubectl cluster-info >/dev/null

# kubectl apply is idempotent; pinning the controller version keeps runs reproducible.
echo "Installing/updating ingress-nginx ${INGRESS_NGINX_VERSION}..."
kubectl apply -f "${INGRESS_MANIFEST}"
kubectl wait --namespace ingress-nginx \
  --for=condition=Ready pod \
  --selector=app.kubernetes.io/component=controller \
  --timeout=300s

echo "Building ${IMAGE}..."
docker build --pull --tag "${IMAGE}" "${ROOT_DIR}/service"
kind load docker-image --name "${CLUSTER_NAME}" "${IMAGE}"

echo "Deploying Helm release '${RELEASE_NAME}' into namespace '${NAMESPACE}'..."
helm upgrade --install "${RELEASE_NAME}" "${ROOT_DIR}/chart" \
  --namespace "${NAMESPACE}" \
  --create-namespace \
  --set-string image.repository="${IMAGE_REPOSITORY}" \
  --set-string image.tag="${IMAGE_TAG}" \
  --set image.pullPolicy=IfNotPresent \
  --atomic \
  --wait \
  --timeout 5m

kubectl rollout status deployment/"${RELEASE_NAME}-enterprisebot-service" \
  --namespace "${NAMESPACE}" \
  --timeout=180s

cat <<'EOF'

Deployment is ready.
Verify it with:
  kubectl get pods,svc,ingress -n demo
  curl --resolve demo.local:80:127.0.0.1 http://demo.local/
  curl --resolve demo.local:80:127.0.0.1 http://demo.local/healthz

The script is idempotent and can be run again with: ./setup.sh
EOF
