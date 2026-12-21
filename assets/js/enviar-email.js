// Envio por e-mail dos arquivos de mudanças (acompanhamento e reuniões), para usar no celular,
// onde baixar o arquivo não ajuda. Abre o app de e-mail (mailto:) com:
// - assunto único a cada envio (data e hora com segundos), para cada envio virar um e-mail/conversa separado;
// - um resumo legível e o JSON entre linhas "=====", que o bin/aplicar_mudancas.py aceita colado num arquivo.
// O destinatário é pedido na primeira vez e fica salvo neste navegador (o mesmo para as duas páginas).
(function () {
    var CHAVE = "acomp:email-destino:v1";

    function ler() { try { return JSON.parse(localStorage.getItem(CHAVE)) || ""; } catch (e) { return ""; } }
    function gravar(v) { try { localStorage.setItem(CHAVE, JSON.stringify(v)); } catch (e) { /* sem storage */ } }
    function dois(n) { return String(n).padStart(2, "0"); }

    function pedirDestino() {
        var v = prompt("Enviar as mudanças para qual e-mail? (fica salvo neste navegador)", ler());
        if (v === null) return null;
        v = v.trim();
        gravar(v);
        return v;
    }

    // opcoes: { assunto: "Mudanças do acompanhamento: 3", nome: "mudancas-....json", obj: {...}, linhas: ["• ...", ...] }
    function enviar(opcoes) {
        var destino = ler();
        if (!destino) { destino = pedirDestino(); if (destino === null) return false; }
        var a = new Date();
        var quando = dois(a.getDate()) + "/" + dois(a.getMonth() + 1) + "/" + a.getFullYear()
            + " " + dois(a.getHours()) + ":" + dois(a.getMinutes()) + ":" + dois(a.getSeconds());
        var assunto = "[TI FFLCH] " + opcoes.assunto + " em " + quando;
        var corpo = opcoes.assunto + " em " + quando + ":\n\n"
            + (opcoes.linhas || []).join("\n")
            + "\n\nPara aplicar: salve o texto entre as linhas ===== como " + opcoes.nome
            + " em ~/Downloads (ou content/mudancas/) e rode python3 bin/aplicar_mudancas.py\n\n"
            + "===== " + opcoes.nome + " =====\n" + JSON.stringify(opcoes.obj) + "\n===== fim =====\n";
        location.href = "mailto:" + encodeURIComponent(destino).replace(/%40/g, "@")
            + "?subject=" + encodeURIComponent(assunto) + "&body=" + encodeURIComponent(corpo);
        return true;
    }

    window.EmailMudancas = { enviar: enviar, destino: ler, trocarDestino: pedirDestino };
})();
