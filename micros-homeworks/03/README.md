# Домашнее задание к занятию «Микросервисы: подходы»

### Задание 1

Решение: GitLab + GitLab Runner. GitLab предоставляет все инструменты в рамках одной платформы:

- GitLab - облачная платформа для Git-репозиториев. Для каждого микросервиса создаётся отдельный репозиторий;
- GitLab CI/CD поддерживает сборки автоматически при push/merge request или вручную в интерфейсе;
- .gitlab-ci.yml позволяет описывать несколько конфигураций сборки, создавать шаблоны и переиспользовать настройки;
- GitLab CI/CD Variables обеспечивает безопасное хранение паролей, токенов и ключей доступа для использования при сборках;
- CI/CD поддерживает создание собственных шагов, использование Docker-образов и задание отдельных параметров для сборок;
- GitLab Runner для запуска сборок можно разворачивать на собственных серверах;
- GitLab Runner поддерживает параллельное выполнение сборок и тестов на нескольких хостах.

### Задание 2

Решение: Elasticsearch + Logstash + Kibana + Filebeat. ELK обеспечивает централизованный сбор, хранение и быстрый поиск логов, Filebeat упрощает требования к приложениям.

- Приложения выводят логи в stdout, Docker сохраняет их в лог-файлы, которые собирает Filebeat;
- Filebeat отправляет логи в Logstash, при временной недоступности происходит повторная отправка;
- Elasticsearch централизованно хранит логи и индексирует их для быстрого поиска;
- Kibana предоставляет веб-интерфейс для поиска, фильтрации и анализа логов;
- Kibana позволяет разграничивать права пользователей и делиться ссылками на сохранённые поисковые запросы.

### Задание 3

Решение: Prometheus + Grafana + Exporters. Prometheus - для сбора из множества источников, Grafana - для визуализации:

- Node Exporter на каждом хосте для сбора информации о CPU, RAM, HDD и Network;
- cAdvisor/подобные - для информации о потреблении ресурсов отдельными сервисами;
- HTTP endpoint /metrics готовых или собтвенных решений для специфичных метрик сервисов;
- Prometheus периодически опрашивает Exporters и приложения, собирая и сохраняя метрики в собственной базе данных;
- Язык запросов PromQL и интерфейс Prometheus или Grafana для фильтрации, агрегации и анализа метрик;
- Визуализация метрик при помощи создания дашбордов и панелей в Grafana.

### Задание 4

Дополнение [docker-compose.yaml](../02/gateway/docker-compose.yaml) - контейнеры с Vector, ElasticSearch, Kibana и elasticsearch-setup для создания пользователя admin:qwerty123456 в ElasticSearch

```yaml
volumes:
  ...
  elasticsearch-data:

  services:
    ...
    vector:
    image: timberio/vector:0.44.0-alpine
    restart: unless-stopped
    depends_on:
      elasticsearch-setup:
        condition: service_completed_successfully
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock:ro
      - ./vector/vector.yaml:/etc/vector/vector.yaml:ro
    command: ["--config", "/etc/vector/vector.yaml"]

  elasticsearch:
    image: docker.elastic.co/elasticsearch/elasticsearch:8.17.0
    restart: unless-stopped
    environment:
      discovery.type: single-node
      xpack.security.enabled: "true"
      ELASTIC_PASSWORD: elastic_password
    volumes:
      - elasticsearch-data:/usr/share/elasticsearch/data
    expose:
      - 9200
    healthcheck:
      test: ["CMD-SHELL", "curl -fsS -u elastic:$$ELASTIC_PASSWORD http://localhost:9200/_cluster/health >/dev/null || exit 1"]
      interval: 10s
      timeout: 5s
      retries: 20

  elasticsearch-setup:
    image: curlimages/curl:latest
    depends_on:
      elasticsearch:
        condition: service_healthy
    entrypoint: ["/bin/sh", "-c"]
    command:
      - |
        curl -fsS -u elastic:elastic_password \
          -X POST http://elasticsearch:9200/_security/user/kibana_system/_password \
          -H 'Content-Type: application/json' \
          -d '{"password":"kibana_password"}' &&

        curl -fsS -u elastic:elastic_password \
          -X PUT http://elasticsearch:9200/_security/user/admin \
          -H 'Content-Type: application/json' \
          -d '{"password":"qwerty123456","roles":["superuser"]}'

  kibana:
    image: docker.elastic.co/kibana/kibana:8.17.0
    restart: unless-stopped
    depends_on:
      elasticsearch-setup:
        condition: service_completed_successfully
    environment:
      ELASTICSEARCH_HOSTS: http://elasticsearch:9200
      ELASTICSEARCH_USERNAME: kibana_system
      ELASTICSEARCH_PASSWORD: kibana_password
    ports:
      - "8081:5601"
```

Конфигурация Vector [vector.yaml](../02/gateway/vector/vector.yaml) - сбор логов Docker и отправка в ElasticSearch

```yaml
sources:
  docker_logs:
    type: docker_logs

sinks:
  elasticsearch:
    type: elasticsearch
    inputs: [docker_logs]
    endpoints: ["http://elasticsearch:9200"]
    auth:
      strategy: basic
      user: admin
      password: qwerty123456
```

Профиль пользователя в интерфейсе Kibana

![image](images/task-4.png)

### Задание 5

Дополнение [docker-compose.yaml](../02/gateway/docker-compose.yaml) - контейнеры с Prometheus и Grafana, для Grafana используется порт 8082, так как 8081 уже используется для Kibana

```yaml
...
  services:
    ...
    prometheus:
      image: prom/prometheus:v3.1.0
      restart: unless-stopped
      volumes:
        - ./prometheus/prometheus.yaml:/etc/prometheus/prometheus.yaml:ro
        - prometheus-data:/prometheus
      command:
        - --config.file=/etc/prometheus/prometheus.yaml
      ports:
        - "9090:9090"

    grafana:
      image: grafana/grafana:11.5.0
      restart: unless-stopped
      depends_on:
        - prometheus
      ports:
        - "8082:3000"
      environment:
        GF_SECURITY_ADMIN_USER: admin
        GF_SECURITY_ADMIN_PASSWORD: qwerty123456
      volumes:
        - grafana_data:/var/lib/grafana
        - ./grafana/provisioning:/etc/grafana/provisioning:ro
```

Конфигурация Prometheus [prometheus.yaml](../02/gateway/prometheus/prometheus.yaml) - сбор метрик со всех сервисов

```yaml
global:
  scrape_interval: 15s

scrape_configs:
  - job_name: security
    metrics_path: /metrics
    static_configs:
      - targets: ["security:3000"]

  - job_name: uploader
    metrics_path: /metrics
    static_configs:
      - targets: ["uploader:3000"]

  - job_name: storage
    metrics_path: /minio/v2/metrics/cluster
    static_configs:
      - targets: ["storage:9000"]
```

Конфигурация источника для Grafana [prometheus.yaml](../02/gateway/grafana/provisioning/datasources/prometheus.yaml) - сбор метрик из Prometheus

```yaml
apiVersion: 1

datasources:
  - name: Prometheus
    type: prometheus
    access: proxy
    url: http://prometheus:9090
    isDefault: true
```

Конфигурация дашборда для Grafana [dashboard.yaml](../02/gateway/grafana/provisioning/dashboards/dashboard.yaml)

```yaml
apiVersion: 1

providers:
  - name: Default
    folder: API Gateway
    type: file
    options:
      path: /etc/grafana/provisioning/dashboards
```

Конфигурация панели для Grafana [api.json](../02/gateway/grafana/provisioning/dashboards/api.json) - количество запросов в секунду каждого из сервисов

```json
{
    "title": "API Gateway Monitoring",
    "uid": "api-monitoring",
    "schemaVersion": 39,
    "panels": [
        {
            "title": "Requests per second",
            "type": "timeseries",
            "datasource": {
                "type": "prometheus",
                "uid": "Prometheus"
            },
            "targets": [
                {
                    "expr": "sum by(job) (rate(http_request_total[5m]))",
                    "legendFormat": "{{job}}",
                    "refId": "A"
                },
                {
                    "expr": "sum by(job) (rate(minio_s3_requests_total[5m]))",
                    "legendFormat": "{{job}}",
                    "refId": "B"
                },
                {
                    "expr": "sum by(job) (rate(http_requests_total[4m]))",
                    "legendFormat": "{{job}}",
                    "refId": "C"
                }
            ],
            "gridPos": {
                "h": 12,
                "w": 24,
                "x": 0,
                "y": 0
            }
        }
    ]
}
```

Созданная панель в интерфейсе Grafana

![image](images/task-5.png)
