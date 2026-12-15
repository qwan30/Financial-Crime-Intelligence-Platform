from pathlib import Path

import yaml


def test_compose_structure_and_local_binding() -> None:
    compose_path = Path("infra/docker-compose.yml")
    assert compose_path.exists(), "infra/docker-compose.yml must exist"
    data = yaml.safe_load(compose_path.read_text(encoding="utf-8"))

    services = data.get("services", {})
    assert "kafka" in services
    assert "redis" in services
    assert "postgres" in services

    for name, srv in services.items():
        assert "healthcheck" in srv, f"Service {name} missing healthcheck"
        ports = srv.get("ports", [])
        for p in ports:
            assert str(p).startswith("127.0.0.1:"), (
                f"Port mapping '{p}' in {name} must bind to 127.0.0.1"
            )

    kafka_srv = services["kafka"]
    assert kafka_srv["image"] == "bitnami/kafka:4.0"
    kafka_env = kafka_srv["environment"]
    assert "INTERNAL://kafka:9092" in kafka_env["KAFKA_CFG_ADVERTISED_LISTENERS"]
    assert "EXTERNAL://127.0.0.1:9092" in kafka_env["KAFKA_CFG_ADVERTISED_LISTENERS"]
    assert (
        kafka_env["KAFKA_CFG_LISTENER_SECURITY_PROTOCOL_MAP"]
        == "INTERNAL:PLAINTEXT,EXTERNAL:PLAINTEXT,CONTROLLER:PLAINTEXT"
    )

    redis_srv = services["redis"]
    assert redis_srv["image"] == "redis:8.0-alpine"

    postgres_srv = services["postgres"]
    assert postgres_srv["image"] == "postgres:17-alpine"
    postgres_env = postgres_srv["environment"]
    assert "${POSTGRES_PASSWORD:?" in str(postgres_env.get("POSTGRES_PASSWORD", ""))


def test_env_example_exists() -> None:
    env_example_path = Path("infra/.env.example")
    assert env_example_path.exists(), "infra/.env.example must exist"
    content = env_example_path.read_text(encoding="utf-8")
    assert "POSTGRES_PASSWORD" in content


def test_app_profile_services_and_dockerfiles_contract() -> None:
    compose_path = Path("infra/docker-compose.yml")
    data = yaml.safe_load(compose_path.read_text(encoding="utf-8"))
    services = data.get("services", {})

    assert "case-api" in services
    assert "investigator-web" in services

    api_srv = services["case-api"]
    web_srv = services["investigator-web"]

    assert api_srv.get("profiles") == ["app"]
    assert web_srv.get("profiles") == ["app"]
    assert "healthcheck" in api_srv
    assert "healthcheck" in web_srv
    assert "127.0.0.1:8000:8000" in [str(p) for p in api_srv.get("ports", [])]
    assert "127.0.0.1:8080:80" in [str(p) for p in web_srv.get("ports", [])]

    dockerfile_api = Path("infra/Dockerfile.api")
    dockerfile_web = Path("infra/Dockerfile.web")
    nginx_conf = Path("infra/nginx.conf")

    assert dockerfile_api.is_file()
    assert dockerfile_web.is_file()
    assert nginx_conf.is_file()

    api_text = dockerfile_api.read_text(encoding="utf-8")
    assert "python:3.12-slim" in api_text
    assert "uv sync --frozen --no-dev" in api_text
    assert "USER " in api_text
    assert "EXPOSE 8000" in api_text
    assert "apps.case_api.main:app" in api_text

    web_text = dockerfile_web.read_text(encoding="utf-8")
    assert "node:20-alpine" in web_text
    assert "npm ci" in web_text
    assert "npm run build" in web_text
    assert "nginx:1.27-alpine" in web_text

    nginx_text = nginx_conf.read_text(encoding="utf-8")
    assert "try_files $uri $uri/ /index.html;" in nginx_text
    assert "http://case-api:8000" in nginx_text
    assert "/cases" in nginx_text
    assert "/healthz" in nginx_text
    assert "/metrics" in nginx_text
