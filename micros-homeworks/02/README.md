# Домашнее задание к занятию «Микросервисы: принципы»

### Задание 1

| Решение | Маршрутизация | Проверка аутентификации | HTTPS / TLS | Сложность эксплуатации |
| --- | --- | --- | --- | --- |
| **NGINX** | Да, через `location` и `upstream` | Да, через `auth_request` | Да | Низкая |
| **Kong Gateway** | Да | Да, через плагины JWT, Key Auth, OIDC | Да | Средняя |
| **Traefik** | Да, через routers и services | Да, через ForwardAuth | Да, поддерживает ACME | Низкая |
| **Envoy** | Да, гибкая маршрутизация | Да, через ext_authz | Да | Высокая |

Мой выбор - NGINX, причины:

- Поддерживает маршрутизацию запросов на основе конфигурации;
- Позволяет проверять авторизацию через механизм `auth_request`, обращаясь к внешнему сервису;
- Поддерживает терминацию HTTPS;
- Не требует отдельной базы данных или управляющего компонента;
- Прост в настройке и эксплуатации;
- Больше опыта в использовании, нежели Traefik

Механизм auth_request отправляет внутренний запрос в сервис авторизации. Если сервис возвращает HTTP 2xx, исходный запрос разрешается. Если возвращается 401 или 403, доступ запрещается.

Проверку JWT (подпись, срок действия и права) выполняет сервис авторизации, а не сам NGINX.

### Задание 2

| Критерий | RabbitMQ | Apache Kafka | NATS JetStream | Redis Streams |
| --- | --- | --- | --- | --- |
| **Кластеризация** | Да | Да | Да | Да |
| **Хранение сообщений на диске** | Да | Да | Да | Да |
| **Производительность** | Высокая | Очень высокая | Очень высокая | Высокая |
| **Поддержка форматов** | JSON, Protobuf, Avro и другие | JSON, Protobuf, Avro и другие | JSON, Protobuf и другие | Строки и поля |
| **Разграничение доступа** | Пользователи, virtual hosts, permissions | ACL для топиков и групп | Accounts, users, permissions | ACL и пользователи |
| **Сложность эксплуатации** | Высокая | Средняя/низкая | Высокая | Высокая |

Мой выбор - RabbitMQ, причины:

- Поддерживает кластеризацию и репликацию очередей между узлами.
- Поддерживает сохранение сообщений на диске с помощью durable queues и persistent messages.
- Обеспечивает высокую производительность для обмена сообщениями между микросервисами.
- Не ограничивает приложение определённым форматом сообщений. Можно использовать JSON, Protobuf, Avro и другие форматы.
- Позволяет разграничивать права доступа с помощью пользователей, virtual hosts и permissions.
- Проще в настройке и эксплуатации по сравнению с Kafka.

Kafka лучше подходит для обработки больших потоков событий и длительного хранения истории сообщений. RabbitMQ удобнее для стандартных задач микросервисной архитектуры: очередей команд, фоновых заданий и асинхронного взаимодействия.

Для обеспечения надёжности рекомендуется использовать кластер из трёх узлов и quorum queues. Это позволяет продолжать работу при отказе одного узла.

### Задание 3

[docker-compose.yaml](gateway/docker-compose.yaml) для запуска API Gateway и сервисов

```yaml
volumes:
  data:
  prometheus-data:
  grafana_data:

services:
  storage:
    image: cgr.dev/chainguard/minio:latest
    command: server /data
    restart: unless-stopped
    expose:
      - 9000
    environment:
      MINIO_ROOT_USER: ${Storage_AccessKey:-STORAGE_ACCESS_KEY}
      MINIO_ROOT_PASSWORD: ${Storage_Secret:-STORAGE_SECRET_KEY}
      MINIO_PROMETHEUS_AUTH_TYPE: public
    volumes:
      - data:/data
    healthcheck:
      test: [ "CMD", "curl", "-f", "http://localhost:9000/minio/health/live" ]
      interval: 30s
      timeout: 20s
      retries: 3

  createbuckets:
    image: pgsty/mc:RELEASE.2026-09-16T00-00-00Z
    depends_on:
      - storage
    restart: on-failure
    entrypoint: ["/bin/sh", "-c"]
    command:
      - |
        mc alias set local http://storage:9000 "${Storage_AccessKey-STORAGE_ACCESS_KEY}" "${Storage_Secret-STORAGE_SECRET_KEY}" &&
        mc mb --ignore-existing local/${Storage_Bucket:-data} &&
        mc anonymous set download local/${Storage_Bucket:-data}

  uploader:
    build: ./uploader
    depends_on:
      - storage
      - createbuckets
    expose:
      - 3000
    environment:
      PORT: 3000
      S3_HOST: storage
      S3_PORT: 9000
      S3_ACCESS_KEY: ${Storage_AccessKey:-STORAGE_ACCESS_KEY}
      S3_ACCESS_SECRET: ${Storage_Secret:-STORAGE_SECRET_KEY}
      S3_BUCKET: ${Storage_Bucket:-STORAGE_BUCKET}

  security:
    build: ./security
    expose:
      - 3000
    environment:
      PORT: 3000

  gateway:
    image: nginx:alpine
    volumes:
      - ./gateway/nginx.conf.template:/etc/nginx/templates/default.conf.template:ro
    ports:
      - "80:8080"
    environment:
      STORAGE_BUCKET: ${Storage_Bucket:-STORAGE_BUCKET}
    depends_on:
      - storage
      - uploader
      - security
```

Шаблон конфигурации nginx [nginx.conf.template](gateway/nginx.conf.template)

```nginx
upstream security {
    server security:3000;
}

upstream uploader {
    server uploader:3000;
}

upstream storage {
    server storage:9000;
}

server {
    listen 8080;
    server_name localhost;

    location = /_auth {
        internal;

        proxy_pass http://security/v1/token/validation;
        proxy_pass_request_body off;
        proxy_set_header Content-Length "";

        proxy_set_header Authorization $http_authorization;
        proxy_set_header X-Original-URI $request_uri;
        proxy_set_header X-Original-Method $request_method;
    }

    location = /v1/register {
        proxy_pass http://security/v1/user;
    }

    location = /v1/token {
        proxy_pass http://security/v1/token;
    }

    location = /v1/user {
        auth_request /_auth;

        proxy_pass http://security/v1/user;
        proxy_set_header Authorization $http_authorization;
    }

    location = /v1/upload {
        auth_request /_auth;

        proxy_pass http://uploader/v1/upload;
        proxy_set_header Authorization $http_authorization;
    }

    location ~ ^/v1/user/([^/]+)$ {
        auth_request /_auth;

        proxy_pass http://storage/${STORAGE_BUCKET}/$1;
    }
}
```

Проверка работы API Gateway

![image](images/task-3.png)
