"""
Aplica as mudanças enviadas por e-mail pelas páginas de acompanhamento e de reuniões
(botão "✉ Enviar por e-mail", pensado para o celular) e apaga esses e-mails da caixa de entrada.

    python3 bin/aplicar_mudancas_email.py
    python3 bin/aplicar_mudancas_email.py --maildir ~/.offlineimap/maildir/INBOX   # (é o padrão)

Lê a caixa de entrada direto do Maildir sincronizado pelo offlineimap (o mesmo que o mutt usa),
procura nos e-mails o JSON que fica entre as linhas "===== <arquivo>.json =====" e "===== fim ====="
e grava em content/mudancas/<arquivo>.json (o mesmo nome que o "Baixar" daria). Arquivos que já estão
na pasta ou que já foram aplicados (content/mudancas/aplicadas.json) não são gravados de novo.

Depois chama o bin/aplicar_mudancas.py, que faz as mesmas perguntas de sempre: confirma o plano,
trata conflitos e pergunta se dispara os e-mails (convocação, cancelamento, avisos de issues).

No fim, apaga da caixa os e-mails cujos arquivos ficaram tratados (aplicados ou descartados); os
que continuam pendentes ficam na caixa. Apagar do Maildir faz o offlineimap apagar no servidor na
próxima sincronização.
"""
import argparse
import html
import json
import os
import re
import sys
from email import policy
from email.parser import BytesParser

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import aplicar_mudancas  # noqa: E402  (mesmo diretório: reaproveita o fluxo e as perguntas)
from fflch_common import perguntar_sim_nao  # noqa: E402

INBOX_PADRAO = os.path.expanduser("~/.offlineimap/maildir/INBOX")
# "===== mudancas-....json =====" ... "===== fim =====" (o formato do assets/js/enviar-email.js)
BLOCO = re.compile(r"=====\s*(mudancas-[\w.-]+?\.json)\s*=====\s*(.*?)\s*=====\s*fim\s*=====", re.S)


def emails_da_caixa(maildir):
    """Caminhos das mensagens do Maildir (new/ e cur/)."""
    caminhos = []
    for sub in ("new", "cur"):
        pasta = os.path.join(maildir, sub)
        if os.path.isdir(pasta):
            caminhos += [os.path.join(pasta, f) for f in os.listdir(pasta) if not f.startswith(".")]
    return sorted(caminhos, key=lambda c: os.path.getmtime(c))


def texto_do_email(caminho):
    """(assunto, texto) do e-mail: a parte text/plain (ou o HTML sem as tags, se só houver HTML)."""
    with open(caminho, "rb") as f:
        msg = BytesParser(policy=policy.default).parse(f)
    assunto = str(msg.get("subject", ""))
    parte = msg.get_body(preferencelist=("plain", "html"))
    if parte is None:
        return assunto, ""
    try:
        texto = parte.get_content()
    except (LookupError, ValueError):
        return assunto, ""
    if parte.get_content_type() == "text/html":
        texto = html.unescape(re.sub(r"<[^>]+>", "\n", texto))
    elif parte.get_param("format", "").lower() == "flowed":
        # format=flowed: linha terminada em espaço continua na próxima (o JSON vem numa linha só);
        # com DelSp=yes o espaço foi inserido pelo app e sai ao juntar
        junta = "" if parte.get_param("delsp", "").lower() == "yes" else " "
        texto = re.sub(r" \r?\n", junta, texto)
    return assunto, texto


def json_do_bloco(bruto):
    """
    O app de e-mail quebra a linha longa do JSON, e quebra nos espaços (o JSON compacto só tem espaço
    dentro dos textos: "Thiago Gomes" vira "Thiago\nGomes"). Por isso junta as linhas com UM espaço
    (sem duplicar se o espaço ficou no fim da linha); só se não der, junta sem espaço.
    """
    for t in (bruto, re.sub(r" ?\r?\n", " ", bruto), re.sub(r"\r?\n", "", bruto)):
        try:
            return json.loads(t)
        except json.JSONDecodeError:
            continue
    return None


def main():
    ap = argparse.ArgumentParser(description="Aplica mudanças recebidas por e-mail e apaga os e-mails.")
    ap.add_argument("--maildir", default=INBOX_PADRAO, help=f"caixa de entrada (padrão: {INBOX_PADRAO})")
    args = ap.parse_args()
    maildir = os.path.expanduser(args.maildir)
    if not os.path.isdir(os.path.join(maildir, "cur")):
        sys.exit(f"⚠ {maildir} não parece um Maildir (sem cur/).")

    os.makedirs(aplicar_mudancas.MUDANCAS_DIR, exist_ok=True)
    controle = aplicar_mudancas.carregar_controle()

    # e-mail → arquivos de mudanças que ele traz (para saber depois quais e-mails apagar)
    arquivos_do_email = {}
    for caminho in emails_da_caixa(maildir):
        assunto, texto = texto_do_email(caminho)
        blocos = BLOCO.findall(texto)
        if not blocos:
            continue
        nomes = []
        for nome, bruto in blocos:
            destino = os.path.join(aplicar_mudancas.MUDANCAS_DIR, nome)
            if nome not in controle and not os.path.exists(destino):
                dados = json_do_bloco(bruto)
                if not isinstance(dados, dict) or not dados.get("tipo"):
                    print(f"⚠ Não consegui ler o JSON de {nome} (e-mail: {assunto}). O e-mail fica na caixa.")
                    continue
                aplicar_mudancas.salvar(destino, dados)
                print(f"✔ {nome} (de: {assunto})")
            nomes.append(nome)
        if nomes:
            arquivos_do_email[caminho] = (assunto, nomes)

    if not arquivos_do_email:
        print(f"Nenhum e-mail de mudanças em {maildir}.")
    print()
    # o fluxo normal (com as mesmas perguntas) aplica tudo o que estiver pendente em content/mudancas/
    sys.argv = [sys.argv[0]]
    aplicar_mudancas.main()

    # apaga os e-mails cujos arquivos já foram tratados (aplicados ou descartados)
    controle = aplicar_mudancas.carregar_controle()
    tratados = [(c, a) for c, (a, nomes) in arquivos_do_email.items() if all(n in controle for n in nomes)]
    if not tratados:
        return
    print(f"\n{len(tratados)} e-mail(s) de mudanças já tratados na caixa de entrada:")
    for _, assunto in tratados:
        print(f"  {assunto}")
    if perguntar_sim_nao("Apagar esses e-mails da caixa de entrada?", padrao=True):
        for caminho, _ in tratados:
            try:
                os.remove(caminho)
            except FileNotFoundError:
                pass
        print("✔ Apagados (o offlineimap apaga no servidor na próxima sincronização).")


if __name__ == "__main__":
    main()
