# validador-pdf

Testa a acessibilidade de PDF e gera um relatório em português, com recomendações de correção. Serve para qualquer PDF; o Quadient é um dos perfis.

> Um relatório sem falhas **não prova que o documento é acessível**. Falta sempre o teste manual com PAC, NVDA e uma pessoa.

## O que testa

| Nível | O que verifica |
| --- | --- |
| 1. veraPDF | Regras da norma PDF/UA que uma máquina consegue verificar |
| 2. Regras próprias | Título, idioma, títulos, imagens, tabelas, listas e texto que o leitor de ecrã não lê |
| 3. Estrutura aprovada | Se a ordem ou as etiquetas mudaram desde que uma pessoa as aprovou |

Porque são precisos os três: nos exemplos deste repositório há 12 PDF com um problema de propósito. O veraPDF rejeita 3. Os outros cumprem as regras automáticas da norma, mas têm problemas reais, como uma tabela sem cabeçalhos ou o prazo de pagamento num texto que não é lido.

## Instalar

O instalador põe o Java e o veraPDF na pasta `ferramentas`, dentro desta. Não precisa de administrador e não altera o resto do computador. Só é preciso ter o [Python](https://www.python.org/downloads/) 3.10 ou superior.

| | Windows | Mac |
| --- | --- | --- |
| Instalar | `instalar.bat` | `instalar-mac.command` |
| Validar PDF | `validar.bat` ou `validar-quadient.bat` | `validar-mac.command` |
| Abrir a janela do veraPDF | `abrir-verapdf.bat` | `abrir-verapdf-mac.command` |
| PAC | Instalado pelo `instalar.bat`, depois de aceitar a licença | Não existe para Mac |

No Mac, abrir o Terminal e colar esta linha. Fica tudo em `validador-pdf`, na pasta do utilizador:

```
cd ~ && curl -L https://github.com/pim-accessibility/validador-pdf/archive/refs/heads/main.zip -o validador-pdf.zip && unzip -q validador-pdf.zip && mv validador-pdf-main validador-pdf && rm validador-pdf.zip && bash validador-pdf/instalar-mac.command
```

## Usar

1. Colocar os PDF em `local/pdf`.
2. Abrir o ficheiro de validar. No Windows, também se pode arrastar uma pasta para cima dele.
3. O relatório abre no browser e fica guardado em `relatorios`.

## Linha de comandos

```
python -m validador validar local/pdf --perfil quadient
python -m validador validar documento.pdf --perfil word --idioma es-ES
python -m validador aprovar local/pdf --por "Nome de quem reviu"
```

- `--norma ua2`: valida PDF/UA-2 no veraPDF. As regras próprias não mudam.
- `--docker`: corre o veraPDF com Docker.
- `--falhar`: termina com erro se houver falhas, para usar em automatização.

### Aprovar uma estrutura

Só depois de ouvir o documento com o NVDA e confirmar a ordem. A partir daí, cada validação compara o PDF com o mesmo nome. Usar sempre os mesmos dados fictícios; os algarismos são ignorados na comparação.

## No GitHub

A cada alteração, o GitHub corre o veraPDF e os testes. Os PDF colocados em `para-testar` também são analisados: o relatório fica em **Actions**, na execução, em **Artifacts**.

**Este repositório é público.** Tudo o que estiver em `para-testar` e nos relatórios pode ser visto por qualquer pessoa. Usar só PDF fictícios ou públicos, nunca de clientes: esses testam-se no computador, em `local`. A pasta `local`, os relatórios e as estruturas aprovadas não são enviados para o GitHub.

### PAC (experimental)

O PAC só existe para Windows e não tem linha de comandos. O workflow **PAC (experimental)** abre-o numa máquina Windows do GitHub e controla a janela, com o código de [pac-checks](https://github.com/jgoetzmann/pac-checks).

> **Não substitui a revisão manual.** Só exporta o separador WCAG: os separadores PDF/UA, Quality e AI têm de ser vistos no PAC. Pode deixar de funcionar quando o PAC for atualizado.

1. Ler a [licença do PAC](https://pac.pdf-accessibility.org/en/resources/general-terms/end-user-license-agreement). Se concordar, criar a variável `ACCEPT_PAC_EULA` com o valor `true` em **Settings > Secrets and variables > Actions > Variables**.
2. Em **Actions > PAC (experimental) > Run workflow**, escolher a pasta e confirmar.
3. No fim, abrir a execução e descarregar `pac`, em **Artifacts**.

## Limites conhecidos

- Não mede contraste nem avalia se a ordem de leitura faz sentido.
- Pode falhar texto dentro de objetos reutilizados do PDF (*Form XObjects*). Em caso de dúvida, confirmar no PAC.
- As recomendações do perfil Quadient estão por confirmar com quem desenha os templates.

## Pastas

- `validador/`: a ferramenta
- `perfis/`: recomendações de correção por origem (`generico`, `quadient`, `word`)
- `exemplos/`: PDF fictícios, bons e maus, para testar a ferramenta
- `testes/`: testes automáticos
- `terceiros/`: código de outros autores, com a respetiva licença
