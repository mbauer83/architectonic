{{- define "architectonic.name" -}}
{{- .Release.Name -}}
{{- end -}}

{{- define "architectonic.selector" -}}
app.kubernetes.io/name: architectonic
app.kubernetes.io/instance: {{ .Release.Name | quote }}
{{- end -}}

{{- define "architectonic.image" -}}
{{- if .Values.image.digest -}}
{{- printf "%s@%s" .Values.image.repository .Values.image.digest -}}
{{- else -}}
{{- printf "%s:%s" .Values.image.repository (default .Chart.AppVersion .Values.image.tag) -}}
{{- end -}}
{{- end -}}

{{- define "architectonic.settings" -}}
{{- $settings := deepCopy .Values.settings -}}
{{- $auth := default dict $settings.auth -}}
{{- $_ := set $settings "auth" $auth -}}
{{- $_ := set $auth "identity_store" "/app/.arch-identity" -}}
{{- $_ := set $auth "revocation_journal" "/app/.arch-identity-journal" -}}
{{- if .Values.ingress.enabled -}}
{{- $host := first .Values.ingress.hosts | required "ingress.hosts must contain a host" -}}
{{- $_ := set $auth "transport" "https" -}}
{{- $_ := set $auth "public_origin" (printf "https://%s" $host) -}}
{{- end -}}
{{- toYaml $settings -}}
{{- end -}}

{{- define "architectonic.secretName" -}}
{{- default (printf "%s-credentials" .Release.Name) .Values.secrets.existingSecret -}}
{{- end -}}

{{- define "architectonic.secretFiles" -}}
{{- $files := deepCopy .Values.secrets.files -}}
{{- if eq (default "required" (get (default dict .Values.settings.auth) "mode")) "required" -}}
{{- $_ := set $files "ARCH_IDENTITY_PEPPER_FILE" (default "identity-pepper" $files.ARCH_IDENTITY_PEPPER_FILE) -}}
{{- end -}}
{{- if .Values.assurance.enabled -}}
{{- $_ := set $files "ARCH_ASSURANCE_MASTER_PASSWORD_FILE" (default "assurance-master-password" $files.ARCH_ASSURANCE_MASTER_PASSWORD_FILE) -}}
{{- end -}}
{{- toYaml $files -}}
{{- end -}}

{{- define "architectonic.containerSecurity" -}}
allowPrivilegeEscalation: false
readOnlyRootFilesystem: true
capabilities:
  drop: ["ALL"]
{{- end -}}

{{- define "architectonic.podSecurity" -}}
runAsNonRoot: true
runAsUser: 10001
runAsGroup: 10001
seccompProfile:
  type: RuntimeDefault
{{- end -}}
