"""Render optional Kubernetes monitoring resources from shared config files."""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMAGE = 'prom/prometheus:v3.16.0'
DESTINATION = ROOT / 'k8s/monitoring.json'


def resources():
    labels = {'app': 'tracker-monitoring'}
    return {'apiVersion': 'v1', 'kind': 'List', 'items': [
        {'apiVersion': 'v1', 'kind': 'ConfigMap',
         'metadata': {'name': 'tracker-monitoring', 'labels': labels},
         'data': {'prometheus.yml': (ROOT / 'monitoring/prometheus.kubernetes.yml').read_text(encoding='utf-8-sig'),
                  'alerts.yml': (ROOT / 'monitoring/alerts.yml').read_text(encoding='utf-8-sig')}},
        {'apiVersion': 'v1', 'kind': 'Service',
         'metadata': {'name': 'research-tracker-metrics', 'labels': labels},
         'spec': {'type': 'ClusterIP', 'publishNotReadyAddresses': True,
                  'selector': {'app': 'research-tracker'},
                  'ports': [{'name': 'metrics', 'port': 8000, 'targetPort': 8000}]}},
        {'apiVersion': 'apps/v1', 'kind': 'Deployment',
         'metadata': {'name': 'tracker-monitoring', 'labels': labels},
         'spec': {'replicas': 1, 'selector': {'matchLabels': labels},
                  'template': {'metadata': {'labels': labels}, 'spec': {
                      'automountServiceAccountToken': False,
                      'securityContext': {'runAsNonRoot': True, 'runAsUser': 65534,
                                          'runAsGroup': 65534, 'fsGroup': 65534,
                                          'seccompProfile': {'type': 'RuntimeDefault'}},
                      'containers': [{'name': 'prometheus', 'image': IMAGE,
                          'args': ['--config.file=/etc/prometheus/prometheus.yml',
                                   '--storage.tsdb.path=/prometheus',
                                   '--storage.tsdb.retention.time=6h',
                                   '--storage.tsdb.retention.size=128MB'],
                          'ports': [{'containerPort': 9090}],
                          'securityContext': {'allowPrivilegeEscalation': False,
                                              'readOnlyRootFilesystem': True,
                                              'capabilities': {'drop': ['ALL']}},
                          'resources': {'requests': {'cpu': '100m', 'memory': '128Mi'},
                                        'limits': {'cpu': '500m', 'memory': '256Mi'}},
                          'volumeMounts': [{'name': 'config', 'mountPath': '/etc/prometheus', 'readOnly': True},
                                           {'name': 'metrics-data', 'mountPath': '/prometheus'}],
                          'readinessProbe': {'httpGet': {'path': '/-/ready', 'port': 9090},
                                             'initialDelaySeconds': 5, 'periodSeconds': 5},
                          'livenessProbe': {'httpGet': {'path': '/-/healthy', 'port': 9090},
                                            'initialDelaySeconds': 15, 'periodSeconds': 15}}],
                      'volumes': [{'name': 'config', 'configMap': {'name': 'tracker-monitoring'}},
                                  {'name': 'metrics-data', 'emptyDir': {'sizeLimit': '512Mi'}}]
                  }}}},
        {'apiVersion': 'v1', 'kind': 'Service',
         'metadata': {'name': 'tracker-monitoring', 'labels': labels},
         'spec': {'type': 'ClusterIP', 'selector': labels,
                  'ports': [{'name': 'web', 'port': 9090, 'targetPort': 9090}]}}
    ]}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    expected = resources()
    if args.check:
        if json.loads(DESTINATION.read_text(encoding='utf-8')) != expected:
            raise SystemExit('Monitoring resources are stale. Run python scripts/render-monitoring.py.')
        print('Kubernetes monitoring resources match their source configuration.')
    else:
        DESTINATION.write_text(json.dumps(expected, indent=2) + '\n', encoding='utf-8')
        print(DESTINATION)
