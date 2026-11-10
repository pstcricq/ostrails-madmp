#!/usr/bin/env bash
# Deploys the stack on the cluster a context of kubectl names, in the
# namespace STACK_NAME, which exists already, the images pulled by the cluster
# or already there. Safe to re-run.
#
#   bash kubernetes/scripts/deploy.sh <context>
#
#   1. the objects of the stack built from its values (render.sh), then the
#      madmp image MADMP_IMAGE:MADMP_TAG found in its registry
#   2. the context and the namespace STACK_NAME
#   3. the Secret madmp-secrets
#   4. apply the stack but steps 6 and 7; the Deployments that read a changed
#      secret restarted
#   5. wait until every pod is ready, dsw-minio-prepare done; a Deployment
#      that fails goes back to its previous version
#   6. run dsw-server-prepare, stopping when it fails
#   7. apply the ingresses of DSW: on a first deployment, they open then; on
#      the next ones, they are open already
#   8. summary
#
# The values come from the environment. Sourced, it skips step 1: the objects,
# in the file STACK, and the image are those of the script that sources it.

set -euo pipefail

# Named, never the current context of kubectl.
if [ -z "${1:-}" ]; then
  echo "usage: bash kubernetes/scripts/deploy.sh <context of kubectl>" >&2
  exit 1
fi
CONTEXT="$1"
k() { kubectl --context "$CONTEXT" "$@"; }

# --- 1. Objects -------------------------------------------------------------
if [ "${BASH_SOURCE[0]}" = "$0" ]; then
  cd "$(dirname "${BASH_SOURCE[0]}")/../.."
  STACK="$(mktemp)"
  trap 'rm -f "$STACK"' EXIT
  bash kubernetes/scripts/render.sh > "$STACK"

  # The image the cluster pulls, read from its registry by docker's client,
  # with this machine's accounts, no daemon needed.
  if ! command -v docker > /dev/null; then
    echo "error: docker not found, needed to find the madmp image" >&2
    exit 1
  fi
  if ! problem="$(docker manifest inspect "$MADMP_IMAGE:$MADMP_TAG" 2>&1 > /dev/null)"; then
    echo "" >&2
    echo "error: the madmp image $MADMP_IMAGE:$MADMP_TAG is not in its registry, or not" >&2
    echo "readable without an account; nothing was applied. The registry answered:" >&2
    printf '%s\n' "${problem:-nothing}" | sed 's/^/  /' >&2
    exit 1
  fi
  echo "The madmp image $MADMP_IMAGE:$MADMP_TAG is in its registry."
fi

# --- 2. Target --------------------------------------------------------------
NS="$STACK_NAME"
if ! k get namespace "$NS" > /dev/null 2>&1; then
  echo "" >&2
  echo "error: no namespace $NS on $CONTEXT (created by prepare.sh on k3d, provided by the cluster otherwise)" >&2
  exit 1
fi

# The label every object of the stack carries, read from the charts: it
# lists the Deployments of the stack among those of the namespace.
PART_OF="$(sed -n 's|^ *app\.kubernetes\.io/part-of: *\(..*\)|\1|p' kubernetes/charts/kustomization.yaml)"
if [ -z "$PART_OF" ]; then
  echo "error: no label app.kubernetes.io/part-of in kubernetes/charts/kustomization.yaml" >&2
  exit 1
fi
SELECTOR="app.kubernetes.io/part-of=$PART_OF"

# --- 3. Secret --------------------------------------------------------------
# The secrets, the keys of .env.example ending in _USER, _PASSWORD, _SECRET,
# _TOKEN or _PRIVATE_KEY, written to kubectl's stdin, base64 encoded, and
# applied by the server.
SECRET_KEYS="$(sed -nE 's/^([A-Z][A-Z0-9_]*_(USER|PASSWORD|SECRET|TOKEN|PRIVATE_KEY))=.*/\1/p' .env.example)"
b64() { printf '%s' "$1" | base64 | tr -d '\n'; }
echo ""
echo "Secret:"

# The keys whose value changes, compared with the cluster before the Secret is
# replaced. None on a first deployment.
changed=""
if k -n "$NS" get secret madmp-secrets > /dev/null 2>&1; then
  for key in $SECRET_KEYS; do
    current="$(k -n "$NS" get secret madmp-secrets -o jsonpath="{.data.$key}")"
    [ "$current" = "$(b64 "${!key}")" ] || changed="$changed $key"
  done
fi

{
  printf 'apiVersion: v1\nkind: Secret\nmetadata:\n  name: madmp-secrets\n'
  printf '  namespace: %s\n  labels:\n    app.kubernetes.io/part-of: %s\n' "$NS" "$PART_OF"
  printf 'type: Opaque\ndata:\n'
  for key in $SECRET_KEYS; do
    printf '  %s: %s\n' "$key" "$(b64 "${!key}")"
  done
} | k apply --server-side -f - | sed 's/^/  /'
[ -z "$changed" ] || echo "  changed:$changed"

# With a PostgreSQL server of the stack, a changed password of its account is
# said: the server keeps the one it was created with.
for pair in dmp-database:DMP_DB_PASSWORD dsw-database:DSW_DB_PASSWORD; do
  case ",$STACK_SERVERS," in *",${pair%%:*},"*) ;; *) continue ;; esac
  case " $changed " in
    *" ${pair#*:} "*)
      echo ""
      echo "(!) ${pair#*:} changed, its database still has the old one: change"
      echo "    it there too (ALTER USER), or the stack cannot connect."
      ;;
  esac
done

# --- 4. Apply ---------------------------------------------------------------
# The revision of each Deployment before the apply, against the one after
# (step 5): the Deployments this run changed.
revision() {
  k -n "$NS" get deployment "$1" \
    -o jsonpath='{.metadata.annotations.deployment\.kubernetes\.io/revision}' 2>/dev/null
}
revisions_before=""
for name in $(k -n "$NS" get deployments -l "$SELECTOR" -o jsonpath='{.items[*].metadata.name}'); do
  revisions_before="$revisions_before $name=$(revision "$name")"
done

echo ""
echo "Applying the stack:"
# The previous Jobs deleted first. The objects of steps 6 and 7 carry the
# label deploy-step.
k -n "$NS" delete job dsw-minio-prepare dsw-server-prepare --ignore-not-found > /dev/null
k -n "$NS" apply -f "$STACK" -l 'deploy-step notin (prepare, open)' | sed 's/^/  /'

# The Deployments that read a changed key of madmp-secrets, in a container or
# an init container, restarted.
if [ -n "$changed" ]; then
  k -n "$NS" get deployments -l "$SELECTOR" -o jsonpath='{range .items[*]}{.metadata.name}{" "}{range .spec.template.spec.initContainers[*].env[*]}{.valueFrom.secretKeyRef.key}{" "}{end}{range .spec.template.spec.containers[*].env[*]}{.valueFrom.secretKeyRef.key}{" "}{end}{"\n"}{end}' |
  while read -r name keys; do
    for key in $changed; do
      case " $keys " in
        *" $key "*)
          k -n "$NS" rollout restart "deployment/$name" > /dev/null
          echo "  deployment.apps/$name restarted, reads $key"
          break ;;
      esac
    done
  done
fi

# --- 5. Wait ----------------------------------------------------------------
# Each Deployment has 10 minutes to roll out, counted from the apply
# (progressDeadlineSeconds). A Deployment this run changed and that fails goes
# back to its previous version (`rollout undo`). One it did not change is
# waited for again once the rollbacks are done. The Secret and the ConfigMap
# stay as applied, the previous ConfigMaps too, until the namespace is
# deleted.

# Whether a Deployment rolled out, `rollout status` tried 3 times: a watch the
# API server cuts ends one early. Its last error stays in rollout_error.
rolled_out() {
  for _ in 1 2 3; do
    if rollout_error="$(k -n "$NS" rollout status "$1" --timeout=600s 2>&1 > /dev/null)"; then
      return 0
    fi
  done
  return 1
}

echo ""
echo "Waiting:"
failed=""
for deployment in $(k -n "$NS" get deployments -l "$SELECTOR" -o name); do
  if rolled_out "$deployment"; then
    echo "  ${deployment#*/} ready"
  else
    echo "  ${deployment#*/} NOT READY: ${rollout_error##*$'\n'}"
    failed="$failed ${deployment#*/}"
  fi
done

if [ -n "$failed" ]; then
  echo ""
  echo "Rolling back:"
  culprits=""
  unchanged=""
  for name in $failed; do
    before=""
    for pair in $revisions_before; do
      [ "${pair%%=*}" != "$name" ] || before="${pair#*=}"
    done
    if [ "$before" = "$(revision "$name")" ]; then
      unchanged="$unchanged $name"
      continue
    fi
    culprits="$culprits $name"
    if [ -z "$before" ]; then
      echo "  $name: new, no previous version to go back to"
    elif ! k -n "$NS" rollout undo "deployment/$name" > /dev/null 2>&1; then
      echo "  $name: the rollback was refused"
    elif rolled_out "deployment/$name"; then
      echo "  $name: back to its previous version"
    else
      echo "  $name: its previous version does not come up either"
    fi
  done
  for name in $unchanged; do
    if rolled_out "deployment/$name"; then
      echo "  $name: unchanged, ready again"
    else
      echo "  $name: unchanged, still not ready"
      culprits="$culprits $name"
    fi
  done
  echo "" >&2
  echo "error: failed to roll out:$culprits. The events of the failed version, and the stack's logs:" >&2
  echo "  kubectl --context $CONTEXT -n $NS get events --sort-by=.lastTimestamp" >&2
  echo "  kubectl --context $CONTEXT -n $NS logs -l $SELECTOR --all-containers --prefix" >&2
  exit 1
fi

# Whether a Job completed, asked every 5 s for up to 10 minutes.
completed() {
  local conditions
  for ((i = 0; i < 120; i++)); do
    conditions="$(k -n "$NS" get job "$1" -o jsonpath='{.status.conditions[?(@.status=="True")].type}' 2>/dev/null || true)"
    case " $conditions " in
      *" Complete "*) return 0 ;;
      *" Failed "*) return 1 ;;
    esac
    sleep 5
  done
  return 1
}

if ! completed dsw-minio-prepare; then
  echo "error: dsw-minio-prepare failed, see: kubectl --context $CONTEXT -n $NS logs job/dsw-minio-prepare" >&2
  exit 1
fi
echo "  dsw-minio-prepare done"

# --- 6. Prepare DSW ---------------------------------------------------------
echo ""
echo "Preparing DSW:"
k -n "$NS" apply -f "$STACK" -l deploy-step=prepare | sed 's/^/  /'
if ! completed dsw-server-prepare; then
  k -n "$NS" logs job/dsw-server-prepare 2>&1 | tail -20 | sed 's/^/  /' >&2 || true
  echo "" >&2
  echo "error: dsw-server-prepare failed, nothing was rolled back. The ingresses of DSW stay as" >&2
  echo "they were, none after a first deployment. Its logs:" >&2
  echo "  kubectl --context $CONTEXT -n $NS logs job/dsw-server-prepare" >&2
  exit 1
fi
echo "  dsw-server-prepare done"

# --- 7. Open DSW ------------------------------------------------------------
echo ""
echo "Opening DSW:"
k -n "$NS" apply -f "$STACK" -l deploy-step=open | sed 's/^/  /'

# --- 8. Summary -------------------------------------------------------------
rest="${DSW_API_URL#*://}"
echo ""
echo "The stack is up on $CONTEXT, namespace $NS."
echo "  Client   $DSW_CLIENT_URL"
echo "  API      $DSW_API_URL"
echo "  DMP API  ${DSW_API_URL%%://*}://${rest%%/*}/dmp-api"
echo ""
