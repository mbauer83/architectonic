{{- define "architectonic.backupJob" -}}
backoffLimit: 0
activeDeadlineSeconds: {{ add 60 (mul 2 .Values.backup.timeoutSeconds) }}
template:
  spec:
    serviceAccountName: {{ .Release.Name }}-backup
    restartPolicy: Never
    securityContext:
      {{- include "architectonic.podSecurity" . | nindent 6 }}
    containers:
      - name: snapshot
        image: {{ .Values.backup.image | quote }}
        command: [/bin/sh, -ec]
        args:
          - |
            {{- .Files.Get "scripts/snapshot.sh" | nindent 12 }}
        securityContext:
          {{- include "architectonic.containerSecurity" . | nindent 10 }}
        resources:
          requests:
            cpu: 50m
            memory: 64Mi
          limits:
            memory: 128Mi
        env:
          - name: RELEASE_NAME
            value: {{ .Release.Name | quote }}
          - name: JOB_NAME
            valueFrom:
              fieldRef:
                fieldPath: metadata.labels['batch.kubernetes.io/job-name']
          - name: SNAPSHOT_CLASS
            value: {{ .Values.backup.snapshotClass | quote }}
          - name: SNAPSHOT_TIMEOUT
            value: {{ .Values.backup.timeoutSeconds | quote }}
          - name: HOME
            value: /tmp
        volumeMounts:
          - name: tmp
            mountPath: /tmp
    volumes:
      - name: tmp
        emptyDir: {}
{{- end -}}
