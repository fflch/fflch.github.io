// Envio por e-mail dos arquivos de mudanças (acompanhamento e reuniões), para usar no celular,
// onde baixar o arquivo não ajuda. Abre o app de e-mail (mailto:) com:
// - assunto único a cada envio (data e hora com segundos), para cada envio virar um e-mail/conversa separado;
// - um resumo legível e o arquivo de mudanças num bloco à prova de quebra de linha:
//
//     ===== mudancas-2026-12-21-143205.json =====
//     eyJ0aXBvIjoibXVkYW5jYXMtYWNvbXBhbmhhbWVudG8iLCJ2ZXJzYW8iOjEs...   (base64 do JSON em UTF-8,
//     ...                                                               linhas de 60 caracteres)
//     ===== fim bytes=1234 crc32=89abcdef =====
//
//   O base64 não tem espaços, então o leitor junta tudo tirando qualquer espaço/quebra que o app
//   de e-mail tenha inserido; o tamanho e o CRC32 conferem que nada mudou nem foi cortado.
//   Quem lê é fflch_common.extrair_mudancas_do_texto (bin/aplicar_mudancas_email.py e aplicar_mudancas.py).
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

    // CRC32 (o mesmo do zlib.crc32 do Python)
    var TABELA = (function () {
        var t = [], c, n, k;
        for (n = 0; n < 256; n++) {
            c = n;
            for (k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1;
            t[n] = c >>> 0;
        }
        return t;
    })();
    function crc32(bytes) {
        var c = 0xFFFFFFFF;
        for (var i = 0; i < bytes.length; i++) c = TABELA[(c ^ bytes[i]) & 0xFF] ^ (c >>> 8);
        return ((c ^ 0xFFFFFFFF) >>> 0).toString(16).padStart(8, "0");
    }
    function base64(bytes) {
        var s = "";
        for (var i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
        return btoa(s);
    }

    // bloco do arquivo, à prova de quebra de linha (ver o topo do arquivo)
    function bloco(nome, obj) {
        var bytes = new TextEncoder().encode(JSON.stringify(obj));
        var b64 = base64(bytes), linhas = [];
        for (var i = 0; i < b64.length; i += 60) linhas.push(b64.slice(i, i + 60));
        return "===== " + nome + " =====\n" + linhas.join("\n")
            + "\n===== fim bytes=" + bytes.length + " crc32=" + crc32(bytes) + " =====\n";
    }

    // opcoes: { assunto: "Mudanças do acompanhamento: 3", nome: "mudancas-....json", obj: {...}, linhas: ["• ...", ...] }
    var ultimo = 0;
    function enviar(opcoes) {
        // dois toques seguidos no botão abririam dois e-mails iguais (o script também ignora repetidos)
        if (Date.now() - ultimo < 5000) return false;
        var destino = ler();
        if (!destino) { destino = pedirDestino(); if (destino === null) return false; }
        var a = new Date();
        var quando = dois(a.getDate()) + "/" + dois(a.getMonth() + 1) + "/" + a.getFullYear()
            + " " + dois(a.getHours()) + ":" + dois(a.getMinutes()) + ":" + dois(a.getSeconds());
        var assunto = "[TI FFLCH] " + opcoes.assunto + " em " + quando;
        var corpo = opcoes.assunto + " em " + quando + ":\n\n"
            + (opcoes.linhas || []).join("\n")
            + "\n\nPara aplicar no computador: python3 bin/aplicar_mudancas_email.py"
            + " (ou salve este e-mail como .json em ~/Downloads e rode python3 bin/aplicar_mudancas.py)."
            + " Não edite o bloco abaixo.\n\n"
            + bloco(opcoes.nome, opcoes.obj);
        ultimo = Date.now();
        location.href = "mailto:" + encodeURIComponent(destino).replace(/%40/g, "@")
            + "?subject=" + encodeURIComponent(assunto) + "&body=" + encodeURIComponent(corpo);
        return true;
    }

    window.EmailMudancas = { enviar: enviar, destino: ler, trocarDestino: pedirDestino, _bloco: bloco };
})();
