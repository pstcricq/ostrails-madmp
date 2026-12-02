#!/usr/bin/env bash
# Deploys the stack on the cluster a context of kubectl names, in the
# namespace STACK_NAME, which exists already, the images pulled by the cluster
# or already there: the release madmp of the chart kubernetes/chart, installed
# or upgraded. Safe to re-run.
#
#   bash kubernetes/scripts/deploy.sh <context> [<option of helm>...]
#
#   1. the madmp image MADMP_IMAGE:MADMP_TAG found in its registry
#   2. the context and the namespace STACK_NAME
#   3. the release, with the values of the environment (values.jq): Helm
#      waits until every pod is ready and dsw-minio-prepare done, runs
#      dsw-server-prepare, then, on a first install, opens the ingresses of
#      DSW. When one fails, it goes back to the previous revision, or removes
#      a first install, its disks kept.
#
# The values come from the environment. Sourced, it skips step 1: the image is
# the one of the script that sources it.

set -euo pipefail

# Named, never the current context of kubectl.
if [ -z "${1:-}" ]; then
  echo "usage: bash kubernetes/scripts/deploy.sh <context of kubectl> [<option of helm>...]" >&2
  exit 1
fi
CONTEXT="$1"
shift

# The tools of the steps below. On macOS: brew install helm jq.
for tool in kubectl helm jq; do
  if ! command -v "$tool" > /dev/null; then
    echo "error: $tool not found" >&2
    exit 1
  fi
done

# --- 1. Image ---------------------------------------------------------------
# The image the cluster pulls, read from its registry by docker's client,
# with this machine's accounts, no daemon needed.
if [ "${BASH_SOURCE[0]}" = "$0" ]; then
  cd "$(dirname "${BASH_SOURCE[0]}")/../.."
  if ! command -v docker > /dev/null; then
    echo "error: docker not found, needed to find the madmp image" >&2
    exit 1
  fi
  if ! problem="$(docker manifest inspect "${MADMP_IMAGE:?}:${MADMP_TAG:?}" 2>&1 > /dev/null)"; then
    echo "" >&2
    echo "error: the madmp image $MADMP_IMAGE:$MADMP_TAG is not in its registry, or not" >&2
    echo "readable without an account; nothing was applied. The registry answered:" >&2
    printf '%s\n' "${problem:-nothing}" | sed 's/^/  /' >&2
    exit 1
  fi
  echo "The madmp image $MADMP_IMAGE:$MADMP_TAG is in its registry."
fi

# --- 2. Target --------------------------------------------------------------
NS="${STACK_NAME:?STACK_NAME is not set}"
if ! kubectl --context "$CONTEXT" get namespace "$NS" > /dev/null 2>&1; then
  echo "" >&2
  echo "error: no namespace $NS on $CONTEXT (created by prepare.sh on k3d, provided by the cluster otherwise)" >&2
  exit 1
fi

# --- 3. Release -------------------------------------------------------------
# Every pod and Job has 10 minutes.
echo ""
echo "Deploying the release madmp on $CONTEXT, namespace $NS..."
jq -n -f kubernetes/values.jq |
  helm upgrade --install madmp kubernetes/chart -f - \
    --kube-context "$CONTEXT" -n "$NS" \
    --force-conflicts --rollback-on-failure --wait-for-jobs --timeout 10m "$@"
