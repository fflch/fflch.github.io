"""
Confere os domínios do DNS (https://dns.fflch.usp.br/domains) com o campo "dominios" das tarefas.
Só lista (não grava nada nem envia e-mail), para conferência.

    python3 bin/conferir_dominios.py
    python3 bin/conferir_dominios.py --traefik ../traefik   # (é o padrão) separa os sites Drupal

Mostra:
- domínios do DNS que não estão em nenhuma tarefa, agrupados pelo IP; os sites Drupal
  (../traefik/drupal/sites/*.yml) ficam numa lista à parte, porque não vão nas tarefas;
- domínios das tarefas que não aparecem no DNS.
O "www." é ignorado (cada domínio aparece no DNS com e sem www).
"""
import argparse
import glob
import json
import os
import re
import sys
import urllib.request
from collections import defaultdict

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TASKS_DIR = os.path.join(BASE_DIR, "content", "tasks")
URL_PADRAO = "https://dns.fflch.usp.br/domains"
TRAEFIK_PADRAO = os.path.join(os.path.dirname(BASE_DIR), "traefik")
# "achadoseperdidos.fflch.usp.br. IN A 200.144.244.59"
LINHA = re.compile(r"^\s*(\S+?)\.?\s+(?:\d+\s+)?IN\s+(\S+)\s+(\S+)", re.I)


def sem_www(nome):
    nome = nome.strip().lower().rstrip(".")
    return nome[4:] if nome.startswith("www.") else nome


def dominios_do_dns(url):
    """{domínio: {ips}} a partir da lista do DNS."""
    with urllib.request.urlopen(url, timeout=30) as r:
        texto = r.read().decode("utf-8", "replace")
    dns = defaultdict(set)
    for linha in texto.splitlines():
        m = LINHA.match(linha)
        if m:
            dns[sem_www(m.group(1))].add(m.group(3))
    return dns


def dominios_das_tarefas():
    """{domínio: [(código, título, ativa)]}"""
    out = defaultdict(list)
    for f in sorted(glob.glob(os.path.join(TASKS_DIR, "*.json"))):
        with open(f, encoding="utf-8") as fh:
            t = json.load(fh)
        for d in t.get("dominios") or []:
            out[sem_www(d)].append((os.path.basename(f)[:-5], t.get("titulo", ""), t.get("status") is True))
    return out


def dominios_drupal(traefik):
    achados = set()
    for f in glob.glob(os.path.join(traefik, "drupal", "sites", "*.yml")):
        with open(f, encoding="utf-8") as fh:
            for linha in fh:
                m = re.match(r"^\s*domain\s*:\s*[\"']?([^\"'\s#]+)", linha)
                if m:
                    achados.add(sem_www(m.group(1)))
    return achados


def main():
    ap = argparse.ArgumentParser(description="Domínios do DNS que não batem com nenhuma tarefa.")
    ap.add_argument("--url", default=URL_PADRAO)
    ap.add_argument("--traefik", default=TRAEFIK_PADRAO, help="repositório do traefik (para separar os Drupal)")
    args = ap.parse_args()

    try:
        dns = dominios_do_dns(args.url)
    except OSError as e:
        sys.exit(f"⚠ Não consegui ler {args.url}: {e}")
    tarefas = dominios_das_tarefas()
    drupal = dominios_drupal(args.traefik) if os.path.isdir(args.traefik) else set()

    sem_tarefa = [d for d in dns if d not in tarefas]
    fora = sorted(d for d in sem_tarefa if d not in drupal)
    sites = sorted(d for d in sem_tarefa if d in drupal)
    print(f"DNS: {len(dns)} domínios · em tarefas: {len(dns) - len(sem_tarefa)}"
          f" · sem tarefa: {len(fora)} + {len(sites)} sites Drupal\n")

    print(f"Sem tarefa ({len(fora)}), por IP:")
    por_ip = defaultdict(list)
    for d in fora:
        por_ip[", ".join(sorted(dns[d]))].append(d)
    for ip in sorted(por_ip, key=lambda i: (-len(por_ip[i]), i)):
        print(f"  {ip}  ({len(por_ip[ip])})")
        for d in por_ip[ip]:
            print(f"      {d}")

    if sites:
        print(f"\nSites Drupal sem tarefa ({len(sites)}), não vão nas tarefas:")
        print("  " + "\n  ".join(", ".join(sites[i:i + 4]) for i in range(0, len(sites), 4)))

    inativas = sorted((d, c) for d, lst in tarefas.items() for c, _, ativa in lst if not ativa)
    if inativas:
        print("\nDomínios em tarefas inativas:")
        for d, c in inativas:
            print(f"  {d}  ({c})")

    nao_no_dns = sorted(d for d in tarefas if d not in dns)
    print(f"\nEm tarefas mas fora do DNS ({len(nao_no_dns)}):")
    for d in nao_no_dns:
        print(f"  {d}  ({', '.join(c for c, _, _ in tarefas[d])})")


if __name__ == "__main__":
    main()
