# Código de terceiros

Copiado de <https://github.com/jgoetzmann/pac-checks>, commit `22ce34bb04185ada0d1aedfe097e0a491a9a6060` (2026-11-01), licença MIT (ver `LICENSE`).

**Uma alteração nossa**, em `tools/pac-macro.ps1`: o parâmetro `-Pessoal`, para usar no computador de uma pessoa. Sem ele, o programa fecha à força o Edge e o Acrobat, o que só é aceitável numa máquina descartável do GitHub. Com ele, não fecha nada além do PAC que abriu e não tira capturas do ecrã.

Controla a janela do PAC no Windows, como faria uma pessoa. Não inclui o PAC, que é da axes4 e tem licença própria. Não é um projeto da axes4.
