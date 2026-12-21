// Home: filtros da lista de tarefas (busca, GitHub, pendências, pessoa) e diálogo de detalhes.
// A âncora #<codigo> (usada pelas outras páginas e pelo organograma) abre o diálogo da tarefa.
(function () {
    var tiles = Array.prototype.slice.call(document.querySelectorAll("section.grupo .tile"));
    var grupos = Array.prototype.slice.call(document.querySelectorAll("section.grupo"));
    var busca = document.getElementById("t-busca");
    var chkPend = document.getElementById("t-pend");
    var selPessoa = document.getElementById("t-pessoa");
    var contagem = document.getElementById("t-contagem");
    var limpar = document.getElementById("t-limpar");
    var vazio = document.getElementById("t-vazio");
    var dlg = document.getElementById("tarefa-dialog");
    var dlgConteudo = dlg.querySelector(".dlg-conteudo");

    var estado = { github: "todas", pend: false, pessoa: "", busca: "" };
    var chaveOrganograma = "";

    function normal(s) { return (s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase(); }
    tiles.forEach(function (t) { t._busca = normal(t.dataset.busca); t._resp = t.dataset.resp ? t.dataset.resp.split("|") : []; });

    function passa(t, termo) {
        if (estado.github !== "todas" && (estado.github === "github") !== (t.dataset.github === "1")) return false;
        if (estado.pend && !(+t.dataset.pend > 0)) return false;
        if (estado.pessoa && t._resp.indexOf(estado.pessoa) < 0) return false;
        if (termo && t._busca.indexOf(termo) < 0) return false;
        return true;
    }

    function aplicar() {
        var termo = normal(estado.busca.trim()), visiveis = 0, codigos = [];
        tiles.forEach(function (t) {
            var ok = passa(t, termo);
            t.hidden = !ok;
            if (ok) { visiveis++; codigos.push(t.id); }
        });
        grupos.forEach(function (g) {
            var n = g.querySelectorAll(".tile:not([hidden])").length;
            g.hidden = n === 0;
            g.querySelector(".grupo-n .vis").textContent = n;
            var chip = document.querySelector('.grupos-nav [data-grupo="' + g.id + '"]');
            if (chip) { chip.hidden = n === 0; chip.querySelector(".n").textContent = n; }
        });

        var filtrando = estado.github !== "todas" || estado.pend || estado.pessoa || termo;
        contagem.textContent = filtrando ? visiveis + " de " + tiles.length + " tarefas" : tiles.length + " tarefas";
        limpar.hidden = !filtrando;
        vazio.hidden = visiveis > 0;

        document.querySelectorAll("[data-filtro-github]").forEach(function (b) {
            var on = b.dataset.filtroGithub === estado.github;
            b.classList.toggle("active", on);
            b.setAttribute("aria-pressed", on ? "true" : "false");
        });
        document.querySelectorAll(".pessoa-chip").forEach(function (b) {
            var on = b.dataset.pessoa === estado.pessoa;
            b.classList.toggle("active", on);
            b.setAttribute("aria-pressed", on ? "true" : "false");
        });
        chkPend.checked = estado.pend;
        selPessoa.value = estado.pessoa;
        if (busca.value !== estado.busca) busca.value = estado.busca;

        // o organograma mostra as mesmas tarefas da lista
        var chave = filtrando ? codigos.join(",") : "";
        if (chave !== chaveOrganograma && window.filtrarOrganograma) {
            chaveOrganograma = chave;
            window.filtrarOrganograma(filtrando ? new Set(codigos) : null);
        }
    }

    function irParaTarefas() {
        document.getElementById("estrutura").scrollIntoView({ behavior: "smooth", block: "start" });
    }

    busca.addEventListener("input", function () { estado.busca = busca.value; aplicar(); });
    chkPend.addEventListener("change", function () { estado.pend = chkPend.checked; aplicar(); });
    selPessoa.addEventListener("change", function () { estado.pessoa = selPessoa.value; aplicar(); });
    document.querySelectorAll("[data-filtro-github]").forEach(function (b) {
        b.addEventListener("click", function () { estado.github = b.dataset.filtroGithub; aplicar(); });
    });
    limpar.addEventListener("click", function () {
        estado = { github: "todas", pend: false, pessoa: "", busca: "" };
        aplicar();
    });
    document.querySelectorAll(".pessoa-chip").forEach(function (b) {
        b.addEventListener("click", function () {
            estado.pessoa = estado.pessoa === b.dataset.pessoa ? "" : b.dataset.pessoa;
            aplicar();
            if (estado.pessoa) irParaTarefas();
        });
    });
    document.querySelectorAll("[data-atalho]").forEach(function (b) {
        b.addEventListener("click", function () {
            var a = b.dataset.atalho;
            estado = { github: "todas", pend: a === "pendencias", pessoa: "", busca: "" };
            if (a === "github" || a === "fora") estado.github = a;
            aplicar();
            irParaTarefas();
        });
    });

    // ---------------- Diálogo de detalhes ----------------
    var aberta = null;

    function abrirTarefa(codigo) {
        var tile = document.getElementById(codigo);
        if (!tile || !tile.classList.contains("tile")) return false;
        var tpl = tile.querySelector("template.tile-detalhe");
        dlgConteudo.replaceChildren(tpl.content.cloneNode(true));
        var h = dlgConteudo.querySelector(".dlg-titulo");
        if (h) h.id = "dlg-titulo";
        aberta = codigo;
        if (!dlg.open) dlg.showModal();
        dlg.scrollTop = 0;
        return true;
    }

    function seguirAncora() {
        var alvo = decodeURIComponent(location.hash.slice(1));
        if (!alvo) return;
        if (abrirTarefa(alvo)) return;
        // #<sigla> (links do dashboard): abre a sigla no organograma
        var el = document.getElementById(alvo);
        if (el && el.classList.contains("grupo")) {
            estado = { github: "todas", pend: false, pessoa: "", busca: "" };
            aplicar();
            if (window.abrirSiglaOrganograma) window.abrirSiglaOrganograma(alvo);
            document.getElementById("estrutura").scrollIntoView();
        }
    }

    dlg.addEventListener("close", function () {
        // tira o #codigo da URL sem rolar a página, para o mesmo link poder abrir de novo
        if (aberta && location.hash === "#" + aberta) history.replaceState(null, "", location.pathname + location.search);
        aberta = null;
    });
    dlg.querySelector(".dlg-fechar").addEventListener("click", function () { dlg.close(); });
    dlg.addEventListener("click", function (ev) { if (ev.target === dlg) dlg.close(); });  // clique fora

    tiles.forEach(function (t) {
        t.addEventListener("click", function (ev) {
            if (ev.target.closest("a") && !ev.target.closest(".tile-tit")) return;  // GitHub e documentação
            ev.preventDefault();
            history.pushState(null, "", "#" + t.id);
            abrirTarefa(t.id);
        });
        t.addEventListener("keydown", function (ev) {
            if (ev.key === "Enter" && ev.target === t) { history.pushState(null, "", "#" + t.id); abrirTarefa(t.id); }
        });
    });

    // cards da lista por pessoa: apontam para a tarefa (data-codigo) e abrem o mesmo diálogo
    document.querySelectorAll(".tile.ref").forEach(function (t) {
        function abrir() { history.pushState(null, "", "#" + t.dataset.codigo); abrirTarefa(t.dataset.codigo); }
        t.addEventListener("click", function (ev) {
            if (ev.target.closest("a") && !ev.target.closest(".tile-tit")) return;
            ev.preventDefault();
            abrir();
        });
        t.addEventListener("keydown", function (ev) { if (ev.key === "Enter" && ev.target === t) abrir(); });
    });

    window.addEventListener("hashchange", seguirAncora);
    window.addEventListener("popstate", function () {
        if (!location.hash && dlg.open) dlg.close();
        else seguirAncora();
    });

    aplicar();
    seguirAncora();
})();
