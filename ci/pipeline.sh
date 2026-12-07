#!/usr/bin/env bash
# Etapas del pipeline del conversor de monedas, compartidas por Travis CI
# (y reutilizables desde cualquier otra herramienta de CI).
#   Uso: ci/pipeline.sh <build|test|deploy|smoke|cleanup>
# Reproduce lo que hace el Jenkinsfile: construir, probar, desplegar y
# verificar la aplicación con Docker Compose.
set -euo pipefail

export COMPOSE_PROJECT_NAME="${COMPOSE_PROJECT_NAME:-cc-ci}"
export FRONTEND_PORT="${FRONTEND_PORT:-8090}"
REPORTS_DIR="${REPORTS_DIR:-reports}"

# Usa el plugin "docker compose" si existe; si no, el binario docker-compose.
if docker compose version >/dev/null 2>&1; then
    COMPOSE=(docker compose)
else
    COMPOSE=(docker-compose)
fi

etapa() { printf '\n===== %s =====\n' "$1"; }

build() {
    etapa "Construcción de imágenes"
    git log -1 --oneline || true
    "${COMPOSE[@]}" version
    "${COMPOSE[@]}" build
    docker image ls "${COMPOSE_PROJECT_NAME}-*"
}

test() {
    etapa "Pruebas unitarias (dentro de la imagen de la API)"
    mkdir -p "$REPORTS_DIR"
    docker rm -f "${COMPOSE_PROJECT_NAME}-tests" >/dev/null 2>&1 || true
    local estado=0
    docker run --name "${COMPOSE_PROJECT_NAME}-tests" --user root \
        "${COMPOSE_PROJECT_NAME}-api" \
        sh -c "pip install -q --no-cache-dir -r requirements-dev.txt && pytest -v --junitxml=/tmp/junit.xml" \
        || estado=$?
    docker cp "${COMPOSE_PROJECT_NAME}-tests:/tmp/junit.xml" "$REPORTS_DIR/junit.xml" || true
    docker rm -f "${COMPOSE_PROJECT_NAME}-tests" >/dev/null 2>&1 || true
    return "$estado"
}

deploy() {
    etapa "Despliegue"
    # --wait espera a que la API pase su healthcheck
    "${COMPOSE[@]}" up -d --wait
    "${COMPOSE[@]}" ps
}

smoke() {
    etapa "Pruebas de humo (nginx -> api)"
    # Igual que en el Jenkinsfile: se consulta desde el contenedor frontend,
    # con reintentos mientras nginx empieza a aceptar conexiones.
    local i
    for i in $(seq 1 15); do
        "${COMPOSE[@]}" exec -T frontend wget -qO- http://127.0.0.1/api/health > health.json 2>/dev/null && break
        sleep 2
    done
    cat health.json
    grep -q '"ok"' health.json
    "${COMPOSE[@]}" exec -T frontend wget -qO- "http://127.0.0.1/api/convert?de=USD&a=COP&valor=10.5" | tee convert.json
    echo
    grep -q CONVERSION_OK convert.json
    grep -q '"resultado": *"*42000' convert.json
    echo "Pruebas de humo OK: USD 10,5 -> COP 42000"
}

cleanup() {
    etapa "Limpieza"
    "${COMPOSE[@]}" logs --no-color > compose.log 2>&1 || true
    tail -n 20 compose.log || true
    "${COMPOSE[@]}" down --rmi local --volumes --remove-orphans || true
}

case "${1:-}" in
    build|test|deploy|smoke|cleanup) "$1" ;;
    *) echo "Uso: $0 <build|test|deploy|smoke|cleanup>" >&2; exit 2 ;;
esac
