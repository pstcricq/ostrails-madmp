#!/usr/bin/env bash
# Prepares the local k3d cluster for the stack, then deploys it. Always the
# k3d cluster of kubernetes/k3d.yaml, its context k3d-<its name>. Safe to
# re-run.
#
#   1. the k3d cluster exists
#   2. the madmp image built from this checkout, and wizard-server (amd64
#      only), imported into the cluster
#   3. the namespace STACK_NAME
#   4. the release deployed on that context (deploy.sh), the id of the madmp
#      image given: a new one restarts the DMP API

set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."

# The name of the cluster in kubernetes/k3d.yaml (metadata.name).
CLUSTER="$(sed -n 's|^  name: \(..*\)|\1|p' kubernetes/k3d.yaml)"
if [ -z "$CLUSTER" ]; then
  echo "error: no cluster name in kubernetes/k3d.yaml" >&2
  exit 1
fi
CONTEXT="k3d-$CLUSTER"
NS="${STACK_NAME:?STACK_NAME is not set}"
k() { kubectl --context "$CONTEXT" "$@"; }

# --- 1. Cluster -------------------------------------------------------------
echo ""
if ! k3d cluster list "$CLUSTER" > /dev/null 2>&1; then
  echo "error: no k3d cluster $CLUSTER, run 'make k3d-up' first." >&2
  exit 1
fi

# --- 2. Images --------------------------------------------------------------
# The madmp image, built from this checkout for the machine's own platform,
# from Docker's cache when the checkout has not changed, without provenance
# attestation. Step 4 gives its id.
# wizard-server, at its version in the chart, pulled for amd64, which k3s runs
# emulated on an ARM machine.
# k3d imports both into the cluster.
madmp="${MADMP_IMAGE:?}:${MADMP_TAG:?}"
echo "Building the madmp image ($madmp)..."
docker build -q --provenance=false -f Dockerfile -t "$madmp" . > /dev/null
server="$(sed -n 's|^ *image: \(datastewardshipwizard/wizard-server:..*\)|\1|p' kubernetes/chart/templates/dsw-server.yaml)"
if [ -z "$server" ]; then
  echo "error: no wizard-server image in kubernetes/chart/templates/dsw-server.yaml" >&2
  exit 1
fi
docker pull -q --platform linux/amd64 "$server" > /dev/null
echo "Imported into the cluster:"
k3d image import -c "$CLUSTER" "$madmp" "$server" > /dev/null
echo "  $madmp"
echo "  $server"

# --- 3. Namespace -----------------------------------------------------------
# A namespace being deleted is waited for first.
echo ""
echo "Namespace $NS:"
if [ "$(k get namespace "$NS" -o jsonpath='{.status.phase}' 2>/dev/null)" = "Terminating" ]; then
  echo "  waiting for the previous deletion to end..."
  k wait --for=delete "namespace/$NS" --timeout=300s > /dev/null
fi
k create namespace "$NS" --dry-run=client -o yaml | k apply -f - | sed 's/^/  /'

# --- 4. Deploy --------------------------------------------------------------
# shellcheck source-path=SCRIPTDIR source=deploy.sh
source kubernetes/scripts/deploy.sh "$CONTEXT" \
  --set-string imageId="$(docker image inspect -f '{{.Id}}' "$madmp")"
