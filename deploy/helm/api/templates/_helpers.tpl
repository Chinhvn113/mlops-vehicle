{{- define "api.labels" -}}
app.kubernetes.io/name: api
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end -}}

{{- define "api.image" -}}
{{- $img := .Values.image -}}
{{- if not $img.repository }}{{ fail "image.repository is required" }}{{ end -}}
{{- if $img.digest -}}
{{ $img.repository }}{{ if $img.tag }}:{{ $img.tag }}{{ end }}@{{ $img.digest }}
{{- else if $img.tag -}}
{{ $img.repository }}:{{ $img.tag }}
{{- else -}}
{{ fail "image.tag or image.digest is required" }}
{{- end -}}
{{- end -}}
