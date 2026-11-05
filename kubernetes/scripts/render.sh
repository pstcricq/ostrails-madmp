#!/usr/bin/env bash
# Builds the objects of the stack on Kubernetes from its values, read from the
# environment, and prints them.
#
#   bash kubernetes/scripts/render.sh
#
#   1. the values: every key of .env.example set, the servers STACK_SERVERS
#      names, and the address of each database in step with them
#   2. the template filled in a copy of the charts, removed on exit, without
#      the components of the servers the stack does not run
#   3. the objects built by kustomize, no placeholder left
#
# The errors of a step are printed together, and stop the script.

set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."

errors=()
stop_on_errors() {
  [ ${#errors[@]} -eq 0 ] && return
  printf 'error: %s\n' "${errors[@]}" >&2
  exit 1
}

# --- 1. Values --------------------------------------------------------------
keys="$(sed -n 's/^\([A-Z][A-Z0-9_]*\)=.*/\1/p' .env.example)"
for key in $keys; do
  [ -n "${!key:-}" ] || errors+=("$key is not set")
done
stop_on_errors

server='(dmp-database|dsw-database|storage)'
if ! [[ $STACK_SERVERS =~ ^(none|$server(,$server)*)$ ]]; then
  errors+=("STACK_SERVERS is $STACK_SERVERS, not none or a list of dmp-database, dsw-database and storage")
fi
stop_on_errors

# Whether the stack runs the server $1.
runs() { case ",$STACK_SERVERS," in *",$1,"*) ;; *) return 1 ;; esac; }

for check in DMP_DB_HOST:dmp-database:dmp-postgres DSW_DB_HOST:dsw-database:dsw-postgres; do
  IFS=: read -r key name service <<< "$check"
  if runs "$name"; then there=in; else there="not in"; fi
  if [ "${!key}" = "$service" ]; then expected=in; else expected="not in"; fi
  [ "$there" = "$expected" ] ||
    errors+=("$key is ${!key}, but $name is $there STACK_SERVERS: the stack's own server is $service")
done
stop_on_errors

# The tools of the steps below. On macOS: brew install kubectl gettext
# (envsubst).
for tool in kubectl envsubst; do
  command -v "$tool" > /dev/null || errors+=("$tool not found")
done
stop_on_errors

# --- 2. Template ------------------------------------------------------------
COPY="$(mktemp -d)"
trap 'rm -rf "$COPY"' EXIT
cp -R kubernetes/charts "$COPY/charts"

for name in dmp-database dsw-database storage; do
  runs "$name" && continue
  grep -vx "  - components/$name" "$COPY/charts/kustomization.yaml" > "$COPY/kustomization.yaml"
  mv "$COPY/kustomization.yaml" "$COPY/charts/kustomization.yaml"
done

# The host of a URL: no scheme, no path, no port.
host_of() {
  local rest="${1#*://}"
  rest="${rest%%/*}"
  printf '%s' "${rest%%:*}"
}
# Each ingress on the host of its URL, the DMP API's on the one of DSW's API.
INGRESS_CLIENT_HOST="$(host_of "$DSW_CLIENT_URL")"
INGRESS_API_HOST="$(host_of "$DSW_API_URL")"
INGRESS_S3_HOST="$(host_of "$S3_URL")"
export INGRESS_CLIENT_HOST INGRESS_API_HOST INGRESS_S3_HOST
for key in DSW_CLIENT_URL DSW_API_URL S3_URL; do
  [ -n "$(host_of "${!key}")" ] || errors+=("$key is ${!key}, without a host")
done
stop_on_errors

# envsubst fills each hole of the template, ${KEY}, from the environment.
template="$COPY/charts/templates/kustomization.yaml"
envsubst < "$template" > "$template.filled"
mv "$template.filled" "$template"

# --- 3. Build ---------------------------------------------------------------
kubectl kustomize "$COPY/charts" > "$COPY/stack.yaml"
if grep -q placeholder "$COPY/stack.yaml"; then
  errors+=("placeholders left in the objects, in the lines: $(grep -n placeholder "$COPY/stack.yaml" | cut -d: -f1 | tr '\n' ' ')")
fi
stop_on_errors
cat "$COPY/stack.yaml"
