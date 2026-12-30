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
    assert kafka_srv["image"].startswith("bitnamilegacy/kafka:4.0.0@sha256:")
    kafka_env = kafka_srv["environment"]
    assert "INTERNAL://kafka:9092" in kafka_env["KAFKA_CFG_ADVERTISED_LISTENERS"]
    assert "EXTERNAL://127.0.0.1:9092" in kafka_env["KAFKA_CFG_ADVERTISED_LISTENERS"]
    assert (
        kafka_env["KAFKA_CFG_LISTENER_SECURITY_PROTOCOL_MAP"]
        == "INTERNAL:PLAINTEXT,EXTERNAL:PLAINTEXT,CONTROLLER:PLAINTEXT"
    )

    redis_srv = services["redis"]
    assert redis_srv["image"].startswith("redis:8.0-alpine@sha256:")

    postgres_srv = services["postgres"]
    assert postgres_srv["image"].startswith("postgres:17-alpine@sha256:")
    postgres_env = postgres_srv["environment"]
    assert "${POSTGRES_PASSWORD:?" in str(postgres_env.get("POSTGRES_PASSWORD", ""))


def test_env_example_exists() -> None:
    env_example_path = Path("infra/.env.example")
    assert env_example_path.exists(), "infra/.env.example must exist"
    content = env_example_path.read_text(encoding="utf-8")
    assert "POSTGRES_PASSWORD" in content


def test_app_profile_serves_backend_directly() -> None:
    compose_path = Path("infra/docker-compose.yml")
    data = yaml.safe_load(compose_path.read_text(encoding="utf-8"))
    services = data.get("services", {})

    assert {name for name, srv in services.items() if "app" in srv.get("profiles", [])} == {
        "case-api",
        "case-ui",
    }
    api_srv = services["case-api"]
    assert api_srv["build"]["dockerfile"] == "infra/Dockerfile.api"
    assert api_srv["depends_on"]["postgres"]["condition"] == "service_healthy"
    assert "127.0.0.1:8000:8000" in api_srv["ports"]
    assert "/healthz" in " ".join(api_srv["healthcheck"]["test"])
    assert "alembic upgrade head" in " ".join(api_srv["command"])

    ui_srv = services["case-ui"]
    assert ui_srv["build"]["dockerfile"] == "infra/Dockerfile.frontend"
    assert "healthcheck" in ui_srv

    dockerfile_api = Path("infra/Dockerfile.api")
    api_text = dockerfile_api.read_text(encoding="utf-8")
    assert "python:3.12-slim" in api_text
    assert "uv sync --frozen --no-dev" in api_text
    assert "USER " in api_text
    assert "EXPOSE 8000" in api_text
    assert "apps.case_api.main:app" in api_text


def test_compose_forwards_auth_configuration_without_overriding_api_defaults() -> None:
    services = yaml.safe_load(Path("infra/docker-compose.yml").read_text())["services"]
    for name in ("CASE_API_AUTH_MODE", "CASE_API_TOKEN", "CASE_API_TOKENS", "CASE_API_REVIEWERS"):
        assert services["case-api"]["environment"][name] == "${" + name + ":-}"
