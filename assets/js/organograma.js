// Organograma interativo da home (D3). Dados em <script id="organograma-dados">.
(function () {
    var el = document.getElementById("organograma");
    if (!el || !window.d3) {
        if (el) el.innerHTML = '<p class="text-muted p-3">Não foi possível carregar o organograma (sem acesso à biblioteca D3).</p>';
        return;
    }
    var dados = JSON.parse(document.getElementById("organograma-dados").textContent);
    var COL = [0, 120, 350, 610];       // posição horizontal de cada nível
    var DX = 30;                         // distância vertical entre nós
    var tip = document.getElementById("org-tip");
    var root;

    // Cópia da árvore só com as tarefas visíveis (Set de códigos, ou null = todas), conforme os
    // filtros da barra acima do organograma (assets/js/home.js); siglas e áreas vazias somem.
    function podar(no, visiveis) {
        if (no.tipo === "tarefa") return !visiveis || visiveis.has(no.nome) ? no : null;
        var filhos = (no.children || []).map(function (c) { return podar(c, visiveis); }).filter(Boolean);
        if (no.tipo !== "raiz" && !filhos.length) return null;
        var copia = Object.assign({}, no, { children: filhos });
        if (no.tipo === "sigla") copia.pendencias = filhos.reduce(function (s, t) { return s + (t.pendencias || 0); }, 0);
        return copia;
    }

    function montar(visiveis) {
        root = d3.hierarchy(podar(dados, visiveis));
        root.descendants().forEach(function (d, i) {
            d.id = i;
            d.cor = d.data.tipo === "raiz" ? "#cfe8f5" : (d.data.cor || (d.parent && d.parent.cor) || "#fff");
            if (d.data.tipo === "sigla") d.cor = d.parent.cor;
            if (d.depth >= 2 && d.children) { d._children = d.children; d.children = null; }
        });
        gNode.selectAll("*").remove();
        gLink.selectAll("*").remove();
    }

    var svg = d3.select(el).append("svg");
    var gLink = svg.append("g");
    var gNode = svg.append("g");
    var arvore = d3.tree().nodeSize([DX, 1]).separation(function (a, b) { return a.parent === b.parent ? 1 : 1.5; });

    function corta(s, n) { return s.length > n ? s.slice(0, n - 1) + "…" : s; }
    function todos(d, out) { out = out || []; out.push(d); (d.children || d._children || []).forEach(function (c) { todos(c, out); }); return out; }
    function abrir(d) { if (d._children) { d.children = d._children; d._children = null; } }
    function fechar(d) { if (d.children) { d._children = d.children; d.children = null; } }

    function rotulo(sel) {
        sel.each(function (d) {
            var t = d3.select(this), x = d.data;
            t.selectAll("*").remove();
            if (x.tipo === "raiz") t.append("tspan").attr("class", "cod").text(x.nome);
            else if (x.tipo === "area") t.append("tspan").attr("class", "cod").text(x.nome);
            else if (x.tipo === "sigla") {
                t.append("tspan").attr("class", "cod").text(corta(x.titulo || x.nome, 34));
                t.append("tspan").attr("class", "seta").text(" " + (d.children ? "▾" : "▸ " + (d._children || []).length));
            } else {
                t.append("tspan").text(corta(x.titulo, 48));
                if (x.github) t.append("tspan").attr("class", "doc").text(" 🐙");
                if (x.documentacao) t.append("tspan").attr("class", "doc").text(" 📘");
                if (x.pendencias) t.append("tspan").attr("class", "pend").text("  ● " + x.pendencias);
            }
        });
    }

    function mostrarTip(ev, d) {
        var x = d.data, h;
        if (x.tipo === "tarefa") {
            h = '<div class="t">' + esc(x.titulo) + "</div>"
              + '<div class="m">' + esc((x.responsaveis.join(", ") || "sem responsável")
              + (x.pendencias ? " · " + x.pendencias + " pendência(s)" : "")) + "</div>"
              + '<div class="d">' + esc(x.descricao || "Sem descrição.") + "</div>"
              + (x.github ? '<div class="m mt-2 mb-0">🐙 ' + esc(x.github) + "</div>" : "")
              + (x.documentacao ? '<div class="m mt-2 mb-0">📘 Tem documentação extra (link no card da tarefa)</div>' : "");
        } else if (x.tipo === "sigla") {
            h = '<div class="t">' + esc(x.titulo || x.nome) + "</div>"
              + '<div class="m">' + (d.children || d._children || []).length + " tarefa(s)"
              + (x.pendencias ? " · " + x.pendencias + " pendência(s)" : "") + " · clique para "
              + (d.children ? "recolher" : "ver as tarefas") + "</div>";
        } else return;
        tip.innerHTML = h;
        tip.style.display = "block";
        moverTip(ev);
    }
    function moverTip(ev) {
        var x = ev.clientX + 16, y = ev.clientY + 16;
        if (x + tip.offsetWidth > window.innerWidth - 8) x = ev.clientX - tip.offsetWidth - 16;
        if (y + tip.offsetHeight > window.innerHeight - 8) y = ev.clientY - tip.offsetHeight - 16;
        tip.style.left = x + "px"; tip.style.top = y + "px";
    }
    function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }

    function update() {
        arvore(root);
        var x0 = Infinity, x1 = -Infinity;
        root.each(function (d) { d.y = COL[d.depth]; if (d.x < x0) x0 = d.x; if (d.x > x1) x1 = d.x; });

        var nos = gNode.selectAll("g.no").data(root.descendants(), function (d) { return d.id; })
            .join(function (enter) {
                var g = enter.append("g").attr("class", function (d) { return "no " + d.data.tipo; });
                g.append("rect").attr("rx", 6).attr("y", -11).attr("height", 22);
                g.append("text").attr("x", 8).attr("dy", "0.35em");
                g.on("click", function (ev, d) {
                    if (d.data.tipo === "tarefa") { tip.style.display = "none"; location.hash = "#" + d.data.nome; return; }
                    if (d.data.tipo === "raiz") return;
                    if (d.children) fechar(d); else abrir(d);
                    update();
                    if (d.data.tipo === "sigla") mostrarTip(ev, d);
                })
                .on("mouseenter", mostrarTip)
                .on("mousemove", moverTip)
                .on("mouseleave", function () { tip.style.display = "none"; });
                return g;
            });

        nos.attr("transform", function (d) { return "translate(" + d.y + "," + d.x + ")"; })
            .classed("achado", function (d) { return !!d.achado; });
        nos.select("text").call(rotulo);
        nos.each(function (d) {
            d.w = this.querySelector("text").getBBox().width + 16;
            d3.select(this).select("rect").attr("width", d.w)
                .attr("fill", d.data.tipo === "tarefa" ? null : d.cor);
        });

        gLink.selectAll("path.link").data(root.links(), function (l) { return l.target.id; })
            .join("path").attr("class", "link")
            .attr("d", function (l) {
                var sx = l.source.y + l.source.w, sy = l.source.x, tx = l.target.y, ty = l.target.x, mx = sx + (tx - sx) / 2;
                return "M" + sx + "," + sy + "H" + mx + "V" + ty + "H" + tx;
            });

        var largura = Math.max.apply(null, root.descendants().map(function (d) { return d.y + d.w; })) + 20;
        var altura = x1 - x0 + DX * 2;
        svg.attr("width", largura).attr("height", altura).attr("viewBox", [-10, x0 - DX, largura, altura].join(" "));
    }

    document.getElementById("org-expandir").addEventListener("click", function () { todos(root).forEach(abrir); update(); });
    document.getElementById("org-recolher").addEventListener("click", function () {
        todos(root).forEach(function (d) { if (d.depth >= 2) fechar(d); else abrir(d); }); update();
    });

    // chamado pelos filtros da home: com filtro ativo, já mostra todas as tarefas que sobraram
    window.filtrarOrganograma = function (visiveis) {
        montar(visiveis);
        if (visiveis) todos(root).forEach(abrir);
        update();
    };

    // abre (e destaca) uma sigla, ex.: index.html#dev vindo do dashboard
    window.abrirSiglaOrganograma = function (sigla) {
        todos(root).forEach(function (d) {
            d.achado = d.data.tipo === "sigla" && d.data.nome === sigla;
            if (d.achado) { d.ancestors().forEach(abrir); abrir(d); }
        });
        update();
    };

    montar(null);
    update();
})();
