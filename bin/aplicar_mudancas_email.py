"""
Aplica as mudanças enviadas por e-mail pelas páginas de acompanhamento e de reuniões
(botão "✉ Enviar por e-mail", pensado para o celular) e apaga esses e-mails da caixa de entrada.

    python3 bin/aplicar_mudancas_email.py
    python3 bin/aplicar_mudancas_email.py --maildir ~/.offlineimap/maildir/INBOX   # (é o padrão)

Lê a caixa de entrada direto do Maildir sincronizado pelo offlineimap (o mesmo que o mutt usa),
procura nos e-mails o bloco "===== <arquivo>.json =====" ... "===== fim bytes=... crc32=... ====="
(ver fflch_common.extrair_mudancas_do_texto) ou um anexo mudancas-*.json / .txt, confere o tamanho e o
CRC32 e grava em content/mudancas/<arquivo>.json (o mesmo nome que o "Baixar" daria). Um bloco que
chegou alterado ou cortado é recusado e o e-mail fica na caixa. Arquivos que já estão na pasta ou que
já foram aplicados (content/mudancas/aplicadas.json) não são gravados de novo.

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
from fflch_common import perguntar_sim_nao, extrair_mudancas_do_texto  # noqa: E402

INBOX_PADRAO = os.path.expanduser("~/.offlineimap/maildir/INBOX")
ANEXO = re.compile(r"^(mudancas-[\w.-]+?)\.(json|txt)$")


def emails_da_caixa(maildir):
    """Caminhos das mensagens do Maildir (new/ e cur/)."""
    caminhos = []
    for sub in ("new", "cur"):
        pasta = os.path.join(maildir, sub)
        if os.path.isdir(pasta):
            caminhos += [os.path.join(pasta, f) for f in os.listdir(pasta) if not f.startswith(".")]
    return sorted(caminhos, key=lambda c: os.path.getmtime(c))


def _texto_da_parte(parte):
    """Texto de uma parte text/plain ou text/html ("" se não der para decodificar)."""
    try:
        texto = parte.get_content()
    except (LookupError, ValueError, KeyError):
        return ""
    if not isinstance(texto, str):
        return ""
    if parte.get_content_type() == "text/html":
        texto = html.unescape(re.sub(r"<[^>]+>", "\n", texto))
    elif parte.get_param("format", "").lower() == "flowed":
        # format=flowed (só importa para o formato antigo; o base64 ignora espaços e quebras)
        junta = "" if parte.get_param("delsp", "").lower() == "yes" else " "
        texto = re.sub(r" \r?\n", junta, texto)
    return texto


def blocos_do_email(caminho):
    """
    (assunto, [(nome, dados, erro)]) de um e-mail: os blocos do corpo (todas as partes de texto,
    plain e html) e os anexos mudancas-*.json / mudancas-*.txt (JSON puro ou o texto com o bloco).
    """
    with open(caminho, "rb") as f:
        msg = BytesParser(policy=policy.default).parse(f)
    assunto = str(msg.get("subject", "")).strip() or os.path.basename(caminho)
    achados = {}

    def junta(lista):
        for nome, dados, erro in lista:
            if nome not in achados or achados[nome][0] is None:
                achados[nome] = (dados, erro)

    for parte in msg.walk():
        if parte.is_multipart():
            continue
        arquivo = parte.get_filename() or ""
        m = ANEXO.match(os.path.basename(arquivo))
        if m:
            try:
                bruto = parte.get_payload(decode=True) or b""
                texto = bruto.decode("utf-8-sig")
            except (UnicodeDecodeError, LookupError):
                junta([(m.group(1) + ".json", None, "anexo ilegível")])
                continue
            try:
                dados = json.loads(texto)
            except json.JSONDecodeError:
                junta(extrair_mudancas_do_texto(texto) or [(m.group(1) + ".json", None, "anexo não é JSON")])
                continue
            if isinstance(dados, dict) and dados.get("tipo"):
                junta([(m.group(1) + ".json", dados, None)])
            else:
                junta([(m.group(1) + ".json", None, "anexo não é um arquivo de mudanças")])
        elif parte.get_content_type() in ("text/plain", "text/html") and not arquivo:
            junta(extrair_mudancas_do_texto(_texto_da_parte(parte)))
    return assunto, [(n, d, e) for n, (d, e) in achados.items()]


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
    problemas = 0
    for caminho in emails_da_caixa(maildir):
        try:
            assunto, blocos = blocos_do_email(caminho)
        except Exception as e:  # um e-mail estranho na caixa não pode parar o resto
            print(f"⚠ Não consegui ler {os.path.basename(caminho)} ({e}). Ignorado.")
            continue
        if not blocos:
            continue
        nomes, completo = [], True
        for nome, dados, erro in blocos:
            destino = os.path.join(aplicar_mudancas.MUDANCAS_DIR, nome)
            if nome in controle or os.path.exists(destino):
                nomes.append(nome)
                continue
            if erro:
                print(f"⚠ {nome} (e-mail: {assunto}): {erro}. Nada foi gravado e o e-mail fica na caixa;"
                      " reenvie pela página.")
                problemas += 1
                completo = False
                continue
            aplicar_mudancas.salvar(destino, dados)
            print(f"✔ {nome} (de: {assunto})")
            nomes.append(nome)
        if nomes and completo:
            arquivos_do_email[caminho] = (assunto, nomes)

    if not arquivos_do_email and not problemas:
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
