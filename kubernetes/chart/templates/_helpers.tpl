{{/* The address of each database in step with STACK_SERVERS: the stack's own
server, dmp-postgres or dsw-postgres, when it runs it, another one otherwise. */}}
{{- define "madmp.check-servers" -}}
{{- $servers := splitList "," .Values.config.STACK_SERVERS -}}
{{- range list (list "DMP_DB_HOST" "dmp-database" "dmp-postgres") (list "DSW_DB_HOST" "dsw-database" "dsw-postgres") -}}
{{- $key := index . 0 -}}
{{- $server := index . 1 -}}
{{- $service := index . 2 -}}
{{- $host := index $.Values.config $key -}}
{{- $runs := has $server $servers -}}
{{- if ne $runs (eq $host $service) -}}
{{- fail (printf "%s is %s, but %s is %s STACK_SERVERS: the stack's own server is %s" $key $host $server (ternary "in" "not in" $runs) $service) -}}
{{- end -}}
{{- end -}}
{{- end }}

{{/* The hash of the values the pods read, those of dsw-server-prepare alone
left out: an annotation of each pod, which a changed value restarts. */}}
{{- define "madmp.checksum" -}}
{{- list .Values.config (omit .Values.secrets "DSW_ADMIN_USER" "DSW_ADMIN_PASSWORD") | toJson | sha256sum -}}
{{- end }}

{{/* The annotations of an ingress of DSW, which opens once dsw-server-prepare
has succeeded. On a first install, it is a hook run after that one, and again
when Helm goes back to that install. From the first upgrade on, it is part of
the release, and stays open: its label managed-by and the meta.helm.sh
annotations let Helm take it over. */}}
{{- define "madmp.once-prepared" -}}
{{- if .Release.IsInstall -}}
annotations:
  helm.sh/hook: post-install,post-rollback
  helm.sh/hook-weight: "1"
  helm.sh/hook-delete-policy: before-hook-creation
  meta.helm.sh/release-name: {{ .Release.Name }}
  meta.helm.sh/release-namespace: {{ .Release.Namespace }}
{{- end -}}
{{- end }}
