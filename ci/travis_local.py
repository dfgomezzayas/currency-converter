#!/usr/bin/env python3
"""Ejecuta en local los jobs definidos en .travis.yml, en el mismo orden de etapas.

No es Travis CI: es una simulación para comprobar que los comandos del
.travis.yml funcionan cuando no se puede usar la plataforma.

  - Etapa test: un contenedor python:<versión>-slim por cada versión de la
    matriz `python`, con una copia del repositorio; ejecuta install y script.
  - Etapas de jobs.include: se ejecutan en el equipo (necesitan Docker), con
    las variables de `env`; after_script se ejecuta siempre.
  - Si un job falla, las etapas siguientes no se ejecutan, como en Travis.

Uso (desde la raíz del repositorio):  python3 ci/travis_local.py
Requiere Docker y PyYAML (en Ubuntu: sudo apt install python3-yaml).
"""
import os
import shlex
import subprocess
import sys
import time

try:
    import yaml
except ImportError:
    sys.exit("Falta PyYAML. Instálalo con: sudo apt install python3-yaml")

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
# Argumentos extra para `docker run` (por ejemplo, un certificado de un proxy).
EXTRA = shlex.split(os.environ.get("TRAVIS_LOCAL_DOCKER_ARGS", ""))


def as_list(value):
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def banner(text):
    print(f"\n{'=' * 70}\n{text}\n{'=' * 70}", flush=True)


def run_matrix_job(cfg, version):
    """Job de la etapa test: install + script dentro de python:<versión>-slim."""
    cmds = ["set -e", "cp -r /src /build && cd /build"]
    for phase in ("install", "script"):
        for cmd in as_list(cfg.get(phase)):
            cmds.append(f"echo '$ {cmd}'")
            cmds.append(cmd)
    cmd = ["docker", "run", "--rm", *EXTRA, "-v", f"{REPO}:/src:ro",
           f"python:{version}-slim", "bash", "-c", "\n".join(cmds)]
    return subprocess.call(cmd)


def run_host_job(job):
    """Job de jobs.include: script en el equipo; after_script siempre."""
    env = dict(os.environ)
    for item in as_list(job.get("env")):
        key, _, value = str(item).partition("=")
        env[key] = value
    status = 0
    for cmd in as_list(job.get("script")):
        print(f"$ {cmd}", flush=True)
        status = subprocess.call(["bash", "-c", cmd], cwd=REPO, env=env)
        print(f'The command "{cmd}" exited with {status}.', flush=True)
        if status != 0:
            break
    for cmd in as_list(job.get("after_script")):
        print(f"$ {cmd}  (after_script)", flush=True)
        subprocess.call(["bash", "-c", cmd], cwd=REPO, env=env)
    return status


def main():
    with open(os.path.join(REPO, ".travis.yml"), encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    jobs = []  # (etapa, nombre, función)
    for v in as_list(cfg.get("python")):
        jobs.append(("test", f"Python {v}: pytest", lambda v=v: run_matrix_job(cfg, v)))
    for job in as_list(cfg.get("jobs", {}).get("include")):
        jobs.append((job.get("stage", "test"), job.get("name", "job"), lambda j=job: run_host_job(j)))

    stages = [s if isinstance(s, str) else s.get("name") for s in as_list(cfg.get("stages"))] or ["test"]
    results = []
    start = time.time()
    for stage in stages:
        stage_jobs = [j for j in jobs if j[0] == stage]
        failed = False
        for _, name, fn in stage_jobs:
            banner(f"Etapa {stage} | {name}")
            t0 = time.time()
            status = fn()
            results.append((stage, name, status, time.time() - t0))
            failed = failed or status != 0
        if failed:
            for later in stages[stages.index(stage) + 1:]:
                for _, name, _ in [j for j in jobs if j[0] == later]:
                    results.append((later, name, None, 0))
            break

    banner("Resumen (simulación local de .travis.yml, no es un build de Travis CI)")
    for stage, name, status, secs in results:
        state = "NO EJECUTADO" if status is None else ("OK" if status == 0 else f"FALLÓ ({status})")
        print(f"{stage:<8} {name:<55} {state:<14} {secs:6.1f} s")
    ok = all(s == 0 for _, _, s, _ in results)
    print(f"\nResultado: {'EXITOSO' if ok else 'FALLIDO'} en {time.time() - start:.1f} s")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
