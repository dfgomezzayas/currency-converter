"""Pruebas de humo de la API sin Docker (usadas por CloudBees Unify).

Espera a que la API responda en /health y verifica la conversión
USD 10,5 -> COP 42000, la misma que validan Jenkins y Travis CI.
Uso: python ci/smoke_api.py [URL_BASE]   (por defecto http://127.0.0.1:5000)
"""
import json
import sys
import time
import urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:5000"


def get(path):
    with urllib.request.urlopen(BASE + path, timeout=5) as resp:
        return json.load(resp)


for _ in range(15):
    try:
        health = get("/health")
        break
    except OSError:
        time.sleep(2)
else:
    sys.exit("La API no respondió en /health")

print("health:", health)
assert health.get("status") == "ok", health

result = get("/convert?de=USD&a=COP&valor=10.5")
print("convert:", result)
assert result["code"] == "CONVERSION_OK", result
assert str(result["data"]["resultado"]) == "42000", result
print("Pruebas de humo OK: USD 10,5 -> COP 42000")
