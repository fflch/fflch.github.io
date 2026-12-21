"""
Lista as tarefas ativas de sistemas Laravel que estão sem a URL do sistema (campo "dominios" vazio).
Só lista (não grava nada nem envia e-mail), para conferência.

    python3 bin/tarefas_laravel_sem_url.py

Para cada tarefa ativa com "github" e sem "dominios", lê o composer.json do repositório pelo `gh`
(precisa estar logado, por causa dos privados) e considera Laravel quem exige "laravel/framework".
Ficam de fora as tarefas da sigla "bib" (Bibliotecas): são pacotes e ferramentas de desenvolvimento,
como o uspdev/senhaunica-faker, sem URL de produção.
Saída: código, repositório e versão principal do Laravel, separados por tab.
"""
import base64
import glob
import json
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TASKS_DIR = os.path.join(BASE_DIR, "content", "tasks")
SIGLAS_IGNORADAS = {"bib"}  # Bibliotecas: pacotes, não sistemas


def versao_laravel(repo):
    """Versão principal do laravel/framework exigida no composer.json ("13"), ou None se não for Laravel."""
    proc = subprocess.run(["gh", "api", f"repos/{repo}/contents/composer.json", "--jq", ".content"],
                          capture_output=True, text=True, timeout=60)
    if proc.returncode != 0:
        return None
    try:
        composer = json.loads(base64.b64decode(proc.stdout))
    except (ValueError, json.JSONDecodeError):
        return None
    restricao = (composer.get("require") or {}).get("laravel/framework")
    if not restricao:
        return None
    m = re.search(r"\d+", restricao)
    return m.group(0) if m else restricao


def main():
    if not shutil.which("gh"):
        sys.exit("⚠ `gh` não encontrado. Instale e faça `gh auth login`.")
    candidatas = []
    for f in sorted(glob.glob(os.path.join(TASKS_DIR, "*.json"))):
        with open(f, encoding="utf-8") as fh:
            t = json.load(fh)
        codigo = os.path.basename(f)[:-5]
        if re.sub(r"\d+$", "", codigo) in SIGLAS_IGNORADAS:
            continue
        if t.get("status") is True and t.get("github") and not t.get("dominios"):
            candidatas.append((codigo, t["github"].replace("https://github.com/", "")))

    with ThreadPoolExecutor(max_workers=8) as ex:
        versoes = list(ex.map(lambda c: versao_laravel(c[1]), candidatas))

    achadas = [(cod, repo, v) for (cod, repo), v in zip(candidatas, versoes) if v]
    for cod, repo, v in achadas:
        print(f"{cod}\t{repo}\t{v}")
    if not achadas:
        print("Nenhuma tarefa Laravel sem URL.")


if __name__ == "__main__":
    main()
