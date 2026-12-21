# CLAUDE.md

Site de **planejamento da TI da FFLCH-USP** (https://tiplanejamento.fflch.usp.br/): um gerador
estático em Python que transforma arquivos de `content/` (tarefas, issues, reuniões, tutoriais,
documentação) em HTML em `docs/`. Junto vêm scripts de terminal (`bin/`) para gerir tarefas,
issues e reuniões, com aviso por e-mail. Tudo em **português do Brasil**: código, comentários,
mensagens, commits e conteúdo.

## Comandos

```bash
source venv/bin/activate          # venv local (pip install -r requirements.txt)
python3 generate_site.py          # gera tudo em docs/ (também dio.html, topologia.png, vlans.html)
docker compose up --build         # mesmo build do deploy, servido em http://localhost:8000
```

- Não há testes nem linter. Para validar uma mudança, rode `python3 generate_site.py` e confira o HTML gerado em `docs/`.
- Para gerar as figuras é preciso ter o `graphviz` do sistema (pacotes `diagrams` e `pandas`).
- `docs/` está no **.gitignore**: nunca versionar. O deploy gera tudo de novo.

## Deploy

`.github/workflows/docker.yml`: a cada push na `main`, o Dockerfile roda o `generate_site.py`, publica a imagem no GHCR
(`latest` e `sha-<commit>`), extrai o `/usr/share/nginx/html` dela e publica no GitHub Pages (Source = GitHub Actions).
Ou seja, **um push na main publica o site**. Só faça commit ou push quando eu pedir.

## Estrutura

| Caminho | O que é |
|---|---|
| `generate_site.py` | Gerador (Jinja2 + markdown). `main()` mostra a ordem de geração de todas as páginas. |
| `fflch_common.py` | Código compartilhado pelo gerador e por `bin/`: pessoas, reuniões, issues (#N), tarefas, e-mail (msmtp), ajuda do Claude. |
| `bin/` | CLIs interativas (input no terminal) para tarefas, issues, reuniões e housekeeping. A lista com o uso de cada uma está no README. |
| `scripts/` | `dio.py` e `topologia.py` são chamados pelo gerador (`gerar_figuras`). `compras.py`, `monta_url_pncp.py` (PNCP) e `notion.py` são avulsos. |
| `templates/` | Templates Jinja2 de cada página (`index`, `acompanhamento`, `reunioes`, `dashboard`, `resolvidas`, `github`, `report`, `tutorial`, `documentation`). |
| `assets/` | Copiado inteiro para `docs/assets/`. Contém CSS e JS, arquivos para `[[include:...]]` (laravel, drupal...) e `camada2/camada2.csv` (topologia). |
| `content/` | Os dados. Ver abaixo. |

## Modelo de dados (`content/`)

- **Tarefas** (`tasks/<codigo>.json`): o código é `<sigla><nnn>` (ex: `dev040`). A sigla vem de `siglas.csv`.
  - Campos: `titulo`, `descricao`, `responsaveis` (lista), `status`. Não há estagiários nem peso.
  - `github`: link do repositório (`https://github.com/<org>/<repo>`) quando o título é um `org/repo` (fflch ou uspdev), senão `""`. Use `github_da_tarefa(titulo)`. A home filtra as tarefas por esse campo.
  - `dominios`: só nas tarefas com `github`. Lista dos domínios em produção do sistema (ex: `["gembib.fflch.usp.br"]`, vários no fflch/minibib), tirada de `../traefik` (`laravel/apps/*.yml`, `stacks/`, `dynamic/`). `[]` quando não há deploy. O site mostra os links no topo da descrição da tarefa.
  - `status: true` significa tarefa ativa. As inativas ficam fora do site.
  - O formato legado `responsavel` (string) também é aceito. Use o helper `responsaveis_da_tarefa`.
  - A `descricao` usa um LaTeX simplificado (`\bigskip`, `\textbf{}`, `itemize`, `\url{}`), convertido por `latex_to_html`.
  - Se a `descricao` for `"<codigo>.html"`, o texto fica no arquivo `tasks/<codigo>.html` (ver `descricao_da_tarefa`).
- **Issues** (`issues/<tarefa>-<n>.json`): campos `numero` (o #N global e sequencial, o único identificador público), `status` (true = aberta), `descricao`, `data` (dd/mm/aaaa), `responsavel`, `data_fechamento` e `comentarios` (`[{"data","texto"}]`).
  - O nome do arquivo é interno e muda se a issue trocar de tarefa. O `numero` nunca muda.
  - Para um número novo, use `proximo_numero_issue()`.
  - As páginas mostram o título da tarefa, não o código.
- **Reuniões** (`meetings/AAAA-MM-DD-<slug>.json`): campos `titulo`, `data` (ISO), `horario`, `participantes`, `issues`, `texto` e, quando houver, `email_enviado_em`, `cancelada_em` e `motivo_cancelamento`.
- **Mudanças** (`mudancas/*.json`): arquivos baixados pelas páginas `acompanhamento.html` e `reunioes.html`.
  - São aplicados por `bin/aplicar_mudancas.py`. O controle do que já foi aplicado fica em `aplicadas.json`, versionado.
  - O site é estático: **editar pelo navegador gera um JSON, e quem grava no repositório é esse script**.
- `pessoas.csv`: cadastro com `nome,email,telefone,local,vinculo,ativo`. Os nomes precisam bater exatamente com os usados nas tarefas e issues.
- `siglas.csv`: colunas `sigla,significado,area`. A `area` é uma chave do dict `AREAS` em `generate_site.py` e define o organograma da home.
- `github.json`: gerado **localmente** por `bin/gh_housekeeping_github.py` (precisa do `gh` com acesso aos repositórios privados) e versionado. O deploy só monta a página.
- `dio.csv`: fibras entre DIOs. Linhas com `#` são comentários. Ver o docstring de `scripts/dio.py`.
- Markdown:
  - `documentation/<codigo>.md` vira `docs/documentation/<codigo>.html`, ligada à tarefa.
  - `tutoriais/` e `reports/` aparecem listados na home.
  - `pages/*.md` gera páginas avulsas sem índice. Os `.html` de `pages/` são copiados sem alteração.
  - Includes: `[[include:caminho]]` vira um bloco de código com o arquivo de `assets/`. `[[include_html:caminho]]` insere o HTML bruto (ex: `../docs/dio.html`).
  - O título vem do front matter `title:` ou, sem ele, do primeiro `# H1`. O `[TOC]` é inserido automaticamente.

## Convenções e cuidados

- JSON com `ensure_ascii=False` e indentação de 2 espaços, como nos arquivos existentes. Datas exibidas em `dd/mm/aaaa`.
- Os scripts de `bin/` **enviam e-mail de verdade** (`msmtp -a sti`, de fflchsti@usp.br). Não rode esses scripts, nem `enviar_email`, sem eu pedir. Eles também são interativos e não servem para rodar de forma automática.
- Para mudar dados (criar ou fechar issue, editar tarefa), edite o JSON diretamente seguindo o modelo acima, sem disparar e-mail, a não ser que eu peça para usar o script.
- A ajuda do Claude em `fflch_common.py` usa `CLAUDE_MODEL`. Ela tenta primeiro o SDK `anthropic` (se houver `ANTHROPIC_API_KEY`) e, se não houver, o `claude -p`.
- Lógica comum ao gerador e aos scripts vai em `fflch_common.py`. Não duplique.
- O README cita `bin/claude_housekeeping_github.py`, mas o arquivo se chama `bin/gh_housekeeping_github.py`.
- O README tem, no fim, anotações soltas de trabalho (pixelfed, cabeamento, pregões). Elas não são documentação.
