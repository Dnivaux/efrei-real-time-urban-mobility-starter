# Prometheus avec sa configuration embarquée (aucun montage de fichier requis).
FROM prom/prometheus:v3.1.0
COPY prometheus.compose.yml /etc/prometheus/prometheus.yml
COPY alerts.yml /etc/prometheus/alerts.yml
