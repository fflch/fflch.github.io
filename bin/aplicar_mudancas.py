"""
Aplica no repositório as mudanças feitas na página de acompanhamento
(docs/acompanhamento.html → botão "Baixar mudanças").

    python3 bin/aplicar_mudancas.py            # aplica os arquivos pendentes de content/mudancas/
    python3 bin/aplicar_mudancas.py arquivo.json   # copia o arquivo para content/mudancas/ e aplica os pendentes

Os arquivos baixados ficam versionados em content/mudancas/ e o controle do que já foi
aplicado (e quando) fica em content/mudancas/aplicadas.json, também versionado. Se houver
mudancas-*.json em ~/Downloads, o script oferece movê-los para a pasta antes.

Para cada issue do arquivo, pode haver uma ou mais destas mudanças:
- responsavel : atribui a outra pessoa ("" = sem responsável)
- descricao   : edita a descrição
- tarefa      : muda a issue de tarefa (o arquivo interno muda, ex: dev022-3 → dev010-5,
                mas o número global #N da issue continua o mesmo)
- fechar      : fecha a issue (status false + data_fechamento = dia em que foi marcada)
- comentarios : comentários novos (lista de textos), gravados em "comentarios" com a data

Também cria as issues novas ("nova": true) com o próximo número global (#N).

Arquivos de reunião (docs/reunioes.html → "+ Nova reunião" → "Baixar reunião", tipo
"reuniao-nova") gravam content/meetings/AAAA-MM-DD-<titulo>.json e perguntam se disparam
o e-mail de convocação para os participantes. Arquivos "reuniao-cancelar" (botão "Cancelar
reunião" da página) marcam a reunião como cancelada e perguntam se avisam por e-mail.
Arquivos "reuniao-editar" (botão "Editar") alteram título, data, horário, participantes,
issues ou texto e perguntam se enviam o e-mail de reunião atualizada.

Antes de gravar, mostra o plano e pede confirmação. Se a issue mudou no repositório
depois que a página foi gerada (conflito), pergunta o que fazer. No fim, oferece avisar
por e-mail quem recebeu issues novas e lembra de regenerar o site.
"""
import os
import re
import sys
import json
import shutil
import glob
from collections import defaultdict
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

from fflch_common import (  # noqa: E402
    load_pessoas, email_de, enviar_email, perguntar_sim_nao, primeiro_nome, SITE_URL, aviso_comentarios,
    salvar_reuniao, oferecer_email_reuniao, data_reuniao_br, cancelar_reuniao,
    proximo_numero_issue, com_numero, rotulo_issue, diferencas_reuniao, atualizar_reuniao, CAMPOS_EDITAVEIS,
    extrair_mudancas_do_texto, carregar_issues,
)


def rot(cod):
    """'#N' da issue pelo código interno (para mensagens)."""
    caminho = os.path.join(ISSUES_DIR, f"{cod}.json")
    return rotulo_issue(carregar(caminho)) if os.path.exists(caminho) else "#?"

ISSUES_DIR = os.path.join(BASE_DIR, "content", "issues")
TASKS_DIR = os.path.join(BASE_DIR, "content", "tasks")
MEETINGS_DIR = os.path.join(BASE_DIR, "content", "meetings")
MUDANCAS_DIR = os.path.join(BASE_DIR, "content", "mudancas")
CONTROLE = os.path.join(MUDANCAS_DIR, "aplicadas.json")
DOWNLOADS = os.path.expanduser("~/Downloads")


def carregar(caminho):
    """
    Lê o JSON. Aceita também o texto do e-mail "✉ Enviar por e-mail" salvo como arquivo: o bloco
    "===== mudancas-....json =====" é lido e conferido (tamanho e CRC32) por extrair_mudancas_do_texto.
    """
    with open(caminho, encoding="utf-8-sig") as f:
        texto = f.read()
    try:
        return json.loads(texto)
    except json.JSONDecodeError:
        blocos = extrair_mudancas_do_texto(texto)
        if not blocos:
            raise
        nome, dados, erro = blocos[0]
        if erro:
            raise ValueError(f"{nome}: {erro}")
        return dados


def salvar(caminho, data):
    with open(caminho, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")


def titulo_task(codigo):
    caminho = os.path.join(TASKS_DIR, f"{codigo}.json")
    return carregar(caminho).get("titulo", "") if os.path.exists(caminho) else ""


def proximo_codigo(task, reservados):
    padrao = re.compile(rf"^{re.escape(task)}-(\d+)\.json$")
    numeros = [int(m.group(1)) for f in os.listdir(ISSUES_DIR) if (m := padrao.match(f))]
    numeros += [int(c.rsplit("-", 1)[1]) for c in reservados if c.startswith(f"{task}-")]
    return f"{task}-{max(numeros) + 1 if numeros else 1}"


def data_br(iso):
    try:
        return datetime.strptime(iso, "%Y-%m-%d").strftime("%d/%m/%Y")
    except (TypeError, ValueError):
        return datetime.now().strftime("%d/%m/%Y")


def curto(texto, n=70):
    texto = " ".join(str(texto).split())
    return texto if len(texto) <= n else texto[: n - 1] + "…"


def atualizar_reunioes(antigo, novo):
    """Atualiza referências da issue nas pautas de reunião (content/meetings/*.json)."""
    if not os.path.isdir(MEETINGS_DIR):
        return
    for f in os.listdir(MEETINGS_DIR):
        if not f.endswith(".json"):
            continue
        caminho = os.path.join(MEETINGS_DIR, f)
        dados = carregar(caminho)
        lista = dados.get("issues", [])
        if antigo in lista:
            dados["issues"] = [novo if x == antigo else x for x in lista]
            salvar(caminho, dados)


def aplicar_edicao(arquivo):
    """Arquivo "reuniao-editar" (botão "Editar" da página de reuniões)."""
    nome = os.path.basename(arquivo.get("arquivo") or "")
    caminho = os.path.join(MEETINGS_DIR, nome)
    if not nome.endswith(".json") or not os.path.exists(caminho):
        print(f"⚠ Reunião {nome!r} não encontrada em content/meetings/.")
        return "invalido"
    antes = carregar(caminho)
    if antes.get("cancelada_em"):
        print(f"ℹ {nome} está cancelada — edição ignorada.")
        return "nada"
    r = arquivo.get("reuniao") or {}
    try:
        datetime.strptime(r.get("data", ""), "%Y-%m-%d")
    except ValueError:
        print("⚠ Data inválida na edição.")
        return "invalido"
    novo = {k: antes.get(k) for k in CAMPOS_EDITAVEIS}
    novo.update({"titulo": (r.get("titulo") or antes.get("titulo") or "Reunião").strip(), "data": r["data"],
                 "horario": (r.get("horario") or "").strip(), "texto": (r.get("texto") or "").strip(),
                 "participantes": [n for n in r.get("participantes", []) if n]})
    novo["issues"] = []
    for cod in r.get("issues", []):
        if os.path.exists(os.path.join(ISSUES_DIR, f"{cod}.json")):
            novo["issues"].append(cod)
        else:
            print("⚠ Uma issue da pauta não existe mais (movida ou apagada?) — fora da pauta.")
    if antes.get("atualizada_em") and arquivo.get("versao_base") and arquivo["versao_base"] != antes["atualizada_em"]:
        print(f"⚠ A reunião foi alterada no repositório ({antes['atualizada_em']}) depois que a página foi gerada.")
    mudancas = diferencas_reuniao(antes, novo)
    print(f"\nEditar reunião: {antes.get('titulo')} · {data_reuniao_br(antes['data'])}")
    if not mudancas:
        print("  Nenhuma alteração.")
        return "nada"
    print("  " + "\n  ".join(mudancas))
    if not perguntar_sim_nao("Gravar as alterações?", padrao=True):
        print("Nada foi alterado.")
        return "recusado"
    atualizar_reuniao(caminho, novo, padrao_email=bool(arquivo.get("enviar_email")))
    return "aplicado"


def aplicar_cancelamento(arquivo):
    """Arquivo "reuniao-cancelar" baixado da página de reuniões."""
    nome = os.path.basename(arquivo.get("arquivo") or "")
    caminho = os.path.join(MEETINGS_DIR, nome)
    if not nome.endswith(".json") or not os.path.exists(caminho):
        print(f"⚠ Reunião {nome!r} não encontrada em content/meetings/.")
        return "invalido"
    r = carregar(caminho)
    if r.get("cancelada_em"):
        print(f"ℹ {nome} já estava cancelada ({r['cancelada_em']}).")
        return "nada"
    print(f"\nCancelar reunião: {r.get('titulo')} · {data_reuniao_br(r['data'])}"
          + (f" · {r['horario']}" if r.get("horario") else ""))
    if arquivo.get("motivo"):
        print(f"  Motivo: {arquivo['motivo']}")
    if not perguntar_sim_nao("Confirmar cancelamento?", padrao=True):
        print("Nada foi alterado.")
        return "recusado"
    cancelar_reuniao(caminho, arquivo.get("motivo") or "", padrao_email=bool(arquivo.get("enviar_email")))
    return "aplicado"


def aplicar_reuniao(arquivo):
    """Arquivo "reuniao-nova" baixado da página de reuniões."""
    r = arquivo.get("reuniao") or {}
    try:
        datetime.strptime(r.get("data", ""), "%Y-%m-%d")
    except ValueError:
        print("⚠ Reunião sem data válida.")
        return "invalido"
    pessoas = load_pessoas()
    participantes = [n for n in r.get("participantes", []) if n]
    issues = []
    for cod in r.get("issues", []):
        caminho = os.path.join(ISSUES_DIR, f"{cod}.json")
        if not os.path.exists(caminho):
            print("⚠ Uma issue da pauta não existe mais (movida ou apagada?) — fora da pauta.")
        else:
            if carregar(caminho).get("status") is not True:
                print(f"ℹ Issue {rot(cod)} já está fechada (fica na pauta mesmo assim).")
            issues.append(cod)
    desconhecidos = [n for n in participantes if n not in pessoas]
    if desconhecidos:
        print("ℹ Fora de pessoas.csv (sem e-mail):", ", ".join(desconhecidos))

    dados = {"titulo": (r.get("titulo") or "Reunião").strip(), "data": r["data"],
             "horario": (r.get("horario") or "").strip(), "participantes": participantes,
             "issues": issues, "texto": (r.get("texto") or "").strip()}
    # mesma reunião enviada de novo (dois cliques em "Enviar", ou baixada e enviada): não duplica
    if os.path.isdir(MEETINGS_DIR):
        for f in sorted(os.listdir(MEETINGS_DIR)):
            if f.endswith(".json"):
                e = carregar(os.path.join(MEETINGS_DIR, f))
                if (e.get("data"), (e.get("titulo") or "").strip(), (e.get("horario") or "").strip()) == \
                        (dados["data"], dados["titulo"], dados["horario"]):
                    print(f"ℹ A reunião {dados['titulo']} · {data_reuniao_br(dados['data'])} já existe ({f}) — nada a fazer.")
                    return "nada"
    print(f"\nNova reunião: {dados['titulo']} · {data_reuniao_br(dados['data'])}"
          + (f" · {dados['horario']}" if dados["horario"] else ""))
    print(f"  Participantes ({len(participantes)}): {', '.join(participantes) or '-'}")
    for cod in issues:
        i = carregar(os.path.join(ISSUES_DIR, f"{cod}.json"))
        print(f"  • {rotulo_issue(i)} ({i.get('responsavel') or 'sem responsável'}) {curto(i.get('descricao', ''), 70)}")
    if dados["texto"]:
        print("  Texto: " + curto(dados["texto"], 200))
    if not perguntar_sim_nao("\nGravar a reunião?", padrao=True):
        print("Nada foi alterado.")
        return "recusado"
    caminho = salvar_reuniao(dados)
    print(f"✔ {os.path.relpath(caminho, BASE_DIR)}")
    oferecer_email_reuniao(caminho, padrao=bool(arquivo.get("enviar_email")))
    return "aplicado"


def aplicar_arquivo(caminho_arquivo):
    """Aplica um arquivo de mudanças. Retorna "aplicado", "nada", "recusado" ou "invalido"."""
    try:
        arquivo = carregar(caminho_arquivo)
    except (OSError, ValueError) as e:  # JSONDecodeError é um ValueError
        print(f"⚠ Não consegui ler este arquivo: {e}")
        return "invalido"
    if not isinstance(arquivo, dict):
        print("⚠ Este arquivo não é um arquivo de mudanças.")
        return "invalido"
    if arquivo.get("tipo") == "reuniao-nova":
        return aplicar_reuniao(arquivo)
    if arquivo.get("tipo") == "reuniao-cancelar":
        return aplicar_cancelamento(arquivo)
    if arquivo.get("tipo") == "reuniao-editar":
        return aplicar_edicao(arquivo)
    if arquivo.get("tipo") != "mudancas-acompanhamento":
        print("⚠ Este arquivo não parece ter sido baixado da página de acompanhamento.")
        return "invalido"

    pessoas = load_pessoas()
    tarefas_existentes = {f[:-5] for f in os.listdir(TASKS_DIR) if f.endswith(".json")}

    plano = []  # (codigo, caminho, issue, depois, em)
    novas = []  # (depois, em)
    # o mesmo envio pode chegar mais de uma vez (dois cliques em "Enviar", ou um envio que repete as
    # mudanças do anterior, porque a página só as esquece quando o site é atualizado): issue nova com a
    # mesma descrição de uma existente e comentário com o mesmo texto já gravado não são aplicados de novo
    existentes = {(d.get("descricao") or "").strip(): d for _, d in carregar_issues()}
    for m in arquivo.get("mudancas", []):
        if m.get("nova"):
            d = m.get("depois", {})
            ja = existentes.get((d.get("descricao") or "").strip())
            if d.get("tarefa") not in tarefas_existentes or not (d.get("descricao") or "").strip():
                print(f"⚠ Nova issue inválida (tarefa {d.get('tarefa')!r}) — ignorada.")
            elif ja is not None:
                print(f"ℹ Issue nova já criada antes ({rotulo_issue(ja)}: {curto(d['descricao'], 50)}) — ignorada.")
            else:
                novas.append((d, m.get("em")))
            continue
        cod, antes, depois = m["issue"], m.get("antes", {}), dict(m.get("depois", {}))
        caminho = os.path.join(ISSUES_DIR, f"{cod}.json")
        if not depois:
            continue
        if not os.path.exists(caminho):
            print(f"⚠ Issue {cod} não existe mais (já movida ou apagada?) — ignorada.")
            continue
        issue = carregar(caminho)
        if issue.get("status") is not True:
            print(f"ℹ Issue {rotulo_issue(issue)} já está fechada — ignorada.")
            continue

        # conflitos: o campo mudou no repositório depois que a página foi gerada
        for campo in ("responsavel", "descricao"):
            atual = (issue.get(campo) or "").strip()
            if campo in depois and (antes.get(campo) or "").strip() != atual:
                print(f"\n⚠ Conflito na issue {rotulo_issue(issue)} ({campo}):")
                print(f"   no repositório agora: {curto(atual) or '(vazio)'}")
                print(f"   na página era:        {curto(antes.get(campo)) or '(vazio)'}")
                print(f"   você quer:            {curto(depois[campo]) or '(vazio)'}")
                if not perguntar_sim_nao("   Sobrescrever com o seu valor?"):
                    del depois[campo]
            elif campo in depois and depois[campo] == atual:
                del depois[campo]

        if depois.get("comentarios"):
            gravados = {(c.get("texto") or "").strip() for c in issue.get("comentarios") or []}
            novos = [t for t in depois["comentarios"] if t and t.strip() and t.strip() not in gravados]
            if len(novos) < len(depois["comentarios"]):
                print(f"ℹ Issue {rotulo_issue(issue)}: comentário(s) já gravado(s) antes — não repetidos.")
            if novos:
                depois["comentarios"] = novos
            else:
                del depois["comentarios"]
        if depois.get("tarefa") and depois["tarefa"] == cod.rsplit("-", 1)[0]:
            del depois["tarefa"]
        if depois.get("tarefa") and depois["tarefa"] not in tarefas_existentes:
            print(f"⚠ Issue {rotulo_issue(issue)}: a tarefa nova não existe — mudança de tarefa ignorada.")
            del depois["tarefa"]
        if depois.get("responsavel") and depois["responsavel"] not in pessoas:
            print(f"ℹ Issue {rotulo_issue(issue)}: '{depois['responsavel']}' não está em pessoas.csv (será gravado mesmo assim).")

        if depois:
            plano.append((cod, caminho, issue, depois, m.get("em")))

    if not plano and not novas:
        print("\nNada a aplicar (mudanças já presentes no repositório).")
        return "nada"

    # códigos novos para issues que mudam de tarefa e para as issues novas
    reservados = []
    novos_codigos = {}
    for cod, _, _, depois, _ in plano:
        if depois.get("tarefa"):
            novo = proximo_codigo(depois["tarefa"], reservados)
            reservados.append(novo)
            novos_codigos[cod] = novo
    codigos_novas, numeros_novas = [], []
    for d, _ in novas:
        novo = proximo_codigo(d["tarefa"], reservados)
        reservados.append(novo)
        codigos_novas.append(novo)
        numeros_novas.append(proximo_numero_issue(numeros_novas))   # número global (#N)

    if novas:
        print(f"\n{len(novas)} issue(s) nova(s):\n")
        for (d, _), num in zip(novas, numeros_novas):
            print(f"  + #{num}  ({titulo_task(d['tarefa'])}) → {d.get('responsavel') or '(sem responsável)'}")
            print(f"      {curto(d['descricao'])}")
            for t in d.get("comentarios") or []:
                print(f"      💬 {curto(t)}")

    if plano:
        print(f"\n{len(plano)} issue(s) com mudanças:\n")
    for cod, _, issue, depois, em in plano:
        print(f"  {rotulo_issue(issue)}  ({curto(issue.get('descricao', ''), 60)})")
        if "responsavel" in depois:
            print(f"      → responsável: {issue.get('responsavel') or '(ninguém)'} → {depois['responsavel'] or '(ninguém)'}")
        if "descricao" in depois:
            print(f"      → descrição:   {curto(depois['descricao'])}")
        if "tarefa" in depois:
            print(f"      → tarefa:      {titulo_task(cod.rsplit('-', 1)[0])} → {titulo_task(depois['tarefa'])}")
        if depois.get("fechar"):
            print(f"      → fechar       (data_fechamento {data_br(em)})")
        for t in depois.get("comentarios") or []:
            print(f"      💬 comentário: {curto(t)}")

    if not perguntar_sim_nao("\nAplicar todas?", padrao=True):
        print("Nada foi alterado.")
        return "recusado"

    atribuicoes = defaultdict(list)  # nome -> [(rotulo #N, task, descricao, data)]
    comentados = defaultdict(list)   # nome -> [(rotulo #N, task, titulo, descricao, [textos])]

    def novos_comentarios(lista, em):
        return [{"data": data_br(em), "texto": t.strip()} for t in (lista or []) if t and t.strip()]

    for (d, em), novo, num in zip(novas, codigos_novas, numeros_novas):
        issue = com_numero({"status": True, "descricao": d["descricao"].strip(), "data": data_br(em),
                            "responsavel": d.get("responsavel") or ""}, num)
        if novos_comentarios(d.get("comentarios"), em):
            issue["comentarios"] = novos_comentarios(d.get("comentarios"), em)
        salvar(os.path.join(ISSUES_DIR, f"{novo}.json"), issue)
        if issue["responsavel"]:
            atribuicoes[issue["responsavel"]].append((rotulo_issue(issue), d["tarefa"], issue["descricao"], issue["data"]))
        print(f"✔ criada a issue {rotulo_issue(issue)}")

    for cod, caminho, issue, depois, em in plano:
        if "descricao" in depois:
            issue["descricao"] = depois["descricao"]
        if "responsavel" in depois:
            issue["responsavel"] = depois["responsavel"]
        if depois.get("fechar"):
            issue["status"] = False
            issue["data_fechamento"] = data_br(em)
        comentarios = novos_comentarios(depois.get("comentarios"), em)
        if comentarios:
            issue.setdefault("comentarios", []).extend(comentarios)

        codigo_final = cod
        if cod in novos_codigos:
            codigo_final = novos_codigos[cod]
            salvar(os.path.join(ISSUES_DIR, f"{codigo_final}.json"), issue)
            os.remove(caminho)
            atualizar_reunioes(cod, codigo_final)
        else:
            salvar(caminho, issue)

        if depois.get("responsavel") and not depois.get("fechar"):
            atribuicoes[depois["responsavel"]].append(
                (rotulo_issue(issue), codigo_final.rsplit("-", 1)[0], issue.get("descricao", ""), issue.get("data", "")))

        if comentarios and issue.get("responsavel"):
            task = codigo_final.rsplit("-", 1)[0]
            comentados[issue["responsavel"]].append(
                (rotulo_issue(issue), task, titulo_task(task), issue.get("descricao", ""), [c["texto"] for c in comentarios]))

        print(f"✔ issue {rotulo_issue(issue)}")

    # avisos por e-mail: um e-mail por pessoa com todas as issues que ela recebeu
    com_email = [n for n in atribuicoes if email_de(n, pessoas)]
    if com_email and perguntar_sim_nao(f"\nAvisar por e-mail quem recebeu issues ({', '.join(com_email)})?"):
        for nome in com_email:
            itens = atribuicoes[nome]
            linhas = "\n\n".join(
                f"- Issue {c} ({titulo_task(t)}), aberta em {d}\n  {desc}\n  {SITE_URL}#{t}"
                for c, t, desc, d in itens)
            corpo = (
                f"Olá {primeiro_nome(nome)},\n\n"
                f"{'As issues abaixo foram atribuídas' if len(itens) > 1 else 'A issue abaixo foi atribuída'} a você:\n\n"
                f"{linhas}\n\n"
                f"Planejamento da TI-FFLCH: {SITE_URL}\n\n--\nTI FFLCH\n"
            )
            assunto = (f"[TI-FFLCH] {len(itens)} issues atribuídas a você" if len(itens) > 1
                       else f"[TI-FFLCH] Issue {itens[0][0]} atribuída a você")
            enviar_email([(nome, email_de(nome, pessoas))], assunto, corpo)

    # comentários: um e-mail por responsável com todos os comentários novos nas issues dele
    com_email = [n for n in comentados if email_de(n, pessoas)]
    sem_email = [n for n in comentados if n not in com_email]
    if sem_email:
        print("ℹ Sem e-mail em pessoas.csv (comentários não avisados):", ", ".join(sem_email))
    if com_email and perguntar_sim_nao(f"\nEnviar os comentários por e-mail para os responsáveis ({', '.join(com_email)})?"):
        for nome in com_email:
            assunto, corpo = aviso_comentarios(nome, comentados[nome])
            enviar_email([(nome, email_de(nome, pessoas))], assunto, corpo)

    return "aplicado"


# ----------------------------------------------------------------------
# Pasta de mudanças e controle do que já foi aplicado
# ----------------------------------------------------------------------
def carregar_controle():
    return carregar(CONTROLE) if os.path.exists(CONTROLE) else {}


def trazer_para_pasta(origem):
    destino = os.path.join(MUDANCAS_DIR, os.path.basename(origem))
    if os.path.abspath(origem) == os.path.abspath(destino):
        return
    if os.path.exists(destino):
        print(f"ℹ {os.path.basename(origem)} já está em content/mudancas/.")
        return
    shutil.copy2(origem, destino)
    print(f"✔ {os.path.basename(origem)} copiado para content/mudancas/")


def oferecer_downloads(controle):
    if not os.path.isdir(DOWNLOADS):
        return
    achados = sorted(f for f in glob.glob(os.path.join(DOWNLOADS, "mudancas-*.json"))
                     if not os.path.exists(os.path.join(MUDANCAS_DIR, os.path.basename(f)))
                     and os.path.basename(f) not in controle)
    if not achados:
        return
    print(f"Encontrei {len(achados)} arquivo(s) de mudanças em ~/Downloads:")
    for f in achados:
        print(f"  {os.path.basename(f)}")
    if perguntar_sim_nao("Mover para content/mudancas/?", padrao=True):
        for f in achados:
            shutil.move(f, os.path.join(MUDANCAS_DIR, os.path.basename(f)))
        print("✔ Movidos.")


def ordem_arquivo(caminho):
    try:
        return (carregar(caminho).get("gerado_em") or "", os.path.basename(caminho))
    except (OSError, ValueError):
        return ("", os.path.basename(caminho))


def main():
    os.makedirs(MUDANCAS_DIR, exist_ok=True)
    controle = carregar_controle()

    for origem in sys.argv[1:]:
        if not os.path.exists(origem):
            sys.exit(f"⚠ {origem} não existe.")
        trazer_para_pasta(origem)
    oferecer_downloads(controle)

    pendentes = sorted((f for f in glob.glob(os.path.join(MUDANCAS_DIR, "*.json"))
                        if os.path.basename(f) != os.path.basename(CONTROLE)
                        and os.path.basename(f) not in controle), key=ordem_arquivo)
    if not pendentes:
        print("Nenhum arquivo de mudanças pendente em content/mudancas/.")
        return

    print(f"\n{len(pendentes)} arquivo(s) pendente(s): " + ", ".join(os.path.basename(f) for f in pendentes))
    aplicou_algo = False
    for caminho in pendentes:
        nome = os.path.basename(caminho)
        print("\n" + "=" * 70 + f"\n{nome}\n" + "=" * 70)
        status = aplicar_arquivo(caminho)
        if status == "recusado":
            if perguntar_sim_nao(f"Descartar {nome} (marcar como tratado sem aplicar)?"):
                status = "descartado"
            else:
                print(f"{nome} continua pendente.")
                continue
        if status == "invalido":
            print(f"{nome} continua pendente (remova-o da pasta se não for um arquivo de mudanças).")
            continue
        controle[nome] = {"aplicado_em": datetime.now().strftime("%d/%m/%Y %H:%M"), "resultado": status}
        salvar(CONTROLE, dict(sorted(controle.items())))
        aplicou_algo = aplicou_algo or status == "aplicado"

    if aplicou_algo:
        print("\nPronto. Regenere o site (python3 generate_site.py) e faça commit/push"
              " (inclua content/mudancas/).")
        print("Ao reabrir a página, o navegador remove sozinho as mudanças já aplicadas.")


if __name__ == "__main__":
    main()
