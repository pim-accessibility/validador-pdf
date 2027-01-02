# validador-pdf

Testa a acessibilidade de PDF e gera um relatório em português, com recomendações de correção. Serve para qualquer PDF; o Quadient é um dos perfis.

> Um relatório sem falhas **não prova que o documento é acessível**. Falta sempre o teste manual com PAC, NVDA e uma pessoa.

## O que testa

| Nível | O que verifica |
| --- | --- |
| 1. veraPDF | Regras da norma PDF/UA que uma máquina consegue verificar |
| 2. Regras próprias | Título, idioma, títulos, imagens, tabelas, listas e texto que o leitor de ecrã não lê |
| 3. Estrutura aprovada | Se a ordem ou as etiquetas mudaram desde que uma pessoa as aprovou |
| 4. PAC (opcional) | O separador WCAG do PAC, que inclui contraste. Ver [PAC](#pac) |

Porque são precisos os três: nos exemplos deste repositório há 12 PDF com um problema de propósito. O veraPDF rejeita 3. Os outros cumprem as regras automáticas da norma, mas têm problemas reais, como uma tabela sem cabeçalhos ou o prazo de pagamento num texto que não é lido.

## Instalar

O instalador põe o Java e o veraPDF na pasta `ferramentas`, dentro desta. Não precisa de administrador e não altera o resto do computador. No Windows, é preciso ter o [Python](https://www.python.org/downloads/) 3.10 ou superior, ou usar a linha única mais abaixo. No Mac, é instalado se faltar.

| | Windows | Mac |
| --- | --- | --- |
| Instalar | `instalar.bat` | `instalar-mac.command` |
| Validar PDF | Atalho **Validar PDF** no ambiente de trabalho, `validar.bat` ou `validar-quadient.bat` | Atalho **Validar PDF** no ambiente de trabalho, ou `validar-mac.command` |
| Abrir a janela do veraPDF | `abrir-verapdf.bat` | `abrir-verapdf-mac.command` |
| PAC | Instalado pelo `instalar.bat`, depois de aceitar a licença | Não existe para Mac |

No Mac, abrir o Terminal e colar esta linha. Instala tudo, incluindo o Python se faltar, em `validador-pdf`, na pasta do utilizador. Serve também para atualizar:

```
bash -c "$(curl -fsSL https://raw.githubusercontent.com/pim-accessibility/validador-pdf/main/obter-mac.sh)"
```

No Windows, abrir o **PowerShell** e colar esta linha. Instala tudo, incluindo o Python se faltar, em `validador-pdf`, na pasta do utilizador, e cria o atalho **Validar PDF** no ambiente de trabalho. Serve também para atualizar. No fim, pergunta se queres instalar o PAC:

```
powershell -ExecutionPolicy Bypass -c "irm https://raw.githubusercontent.com/pim-accessibility/validador-pdf/main/obter-windows.ps1 | iex"
```

## Usar

1. Largar um ou mais PDF, ou uma pasta, em cima do atalho **Validar PDF**, no ambiente de trabalho. No Mac, também se pode abrir o atalho e escolher.
2. Sem atalho: colocar os PDF em `local/pdf` e abrir o ficheiro de validar.
3. O relatório abre no browser e fica guardado em `relatorios`.

## Linha de comandos

```
python -m validador validar local/pdf --perfil quadient
python -m validador validar documento.pdf --perfil word --idioma es-ES
python -m validador aprovar local/pdf --por "Nome de quem reviu"
```

- `--norma ua2`: valida PDF/UA-2 no veraPDF. As regras próprias não mudam.
- `--docker`: corre o veraPDF com Docker.
- `--limite 120`: segundos por PDF em cada verificação. Se um PDF bloquear, fica «Incompleto» e os outros continuam.
- `--pac pasta`: junta os relatórios do PAC que estiverem nessa pasta. Ver [PAC](#pac).
- `--bloquear-mudancas`: como `--falhar`, e termina com o código 4 se a estrutura for diferente da aprovada. Um PDF sem estrutura aprovada não é bloqueado, só dá um aviso.
- `--falhar`: para usar em automatização. Termina com o código 1 se houver falhas, ou 3 se alguma verificação não tiver sido feita. Com `--sem-verapdf`, a falta do veraPDF não conta como erro.

### Resultados

| Resultado | Significado |
| --- | --- |
| Falha | Há pelo menos um problema a corrigir |
| Incompleto | Não se encontraram falhas, mas faltou uma verificação, por exemplo o veraPDF |
| Rever | Há pontos que uma pessoa tem de confirmar |
| Sem falhas automáticas | O veraPDF e as regras próprias foram executados e não encontraram problemas |

### Aprovar uma estrutura

Só depois de ouvir o documento com o NVDA e confirmar a ordem. A partir daí, cada validação compara esse PDF com a aprovação, seja qual for a pasta indicada. Um PDF que ainda não foi aprovado é comparado com a aprovação que tiver o mesmo nome e a mesma posição dentro da pasta indicada; o relatório avisa que é de outro ficheiro, ou de origem desconhecida se for da versão 0.1.0.

Aprovar um PDF não troca a aprovação de outro com o mesmo nome: ficam as duas. Para a trocar, por exemplo por uma nova versão guardada noutra pasta, usar `--substituir`.

Nenhuma aprovação é apagada. Quando uma é trocada, a anterior fica ao lado, com o nome terminado em `.anterior-` e a data. Para a repor, mover a atual para fora da pasta e retirar esse final do nome. Estes ficheiros podem ser apagados à mão quando já não fizerem falta.

Se algum PDF não puder ser aprovado, por estar estragado ou sem etiquetas, os outros são aprovados na mesma e o comando termina com o código 1.

As aprovações feitas com a versão 0.1.0 não guardavam o texto ao lado de ligações e de outros elementos. Os documentos que têm esse texto aparecem como diferentes até serem revistos e aprovados de novo.

A comparação não mostra as etiquetas que só agrupam conteúdo, como `Div`, `Sect` ou `THead`. Trocar uma por outra pode não ser detetado. Usar sempre os mesmos dados fictícios; os algarismos são ignorados na comparação.

## PAC

O PAC só existe para Windows, é gratuito e tem licença própria. Há duas formas de juntar os resultados dele ao relatório:

1. **À mão, a mais segura.** No PAC, abrir cada PDF, escolher o separador **WCAG** e carregar em **PDF report**. Guardar os relatórios numa pasta e correr `python -m validador validar local/pdf --pac pasta`. Funciona também no Mac, com relatórios trazidos do Windows.
2. **Automática, experimental.** Abrir `validar-com-pac.bat`. O validador abre o PAC e controla o rato e o teclado, por isso não se pode usar o computador até acabar. Exige o ecrã com a escala a 100 % e substitui o texto que estiver copiado.

Cada relatório é associado ao PDF pelo nome, e confirmado pelas páginas, pelo tamanho, pelo título e pelo idioma. Não mudar o nome que o PAC propõe para o relatório. Dois PDF feitos a partir do mesmo modelo podem coincidir em tudo isto: dar a cada PDF um nome único. Se faltar, se não condisser, se for mais antigo do que o PDF ou se houver nomes repetidos, não é usado e o documento fica «Incompleto». As falhas do PAC contam como falhas; os avisos aparecem no detalhe e têm de ser vistos no PAC. Os separadores PDF/UA, Quality e AI ficam sempre para a revisão manual.

## No GitHub

Depois de cada alteração no `main` passar em todos os testes, a [auditoria de sites](https://github.com/pim-accessibility/auditoria-wcag) passa a usá-la sozinha, a partir da auditoria seguinte. Um dos testes confirma que ela entende os resultados desta versão.

A cada alteração, o GitHub corre o veraPDF e os testes. Os PDF colocados em `para-testar` também são analisados: o relatório fica em **Actions**, na execução, em **Artifacts**.

**Este repositório é público.** Tudo o que estiver em `para-testar` e nos relatórios pode ser visto por qualquer pessoa. Usar só PDF fictícios ou públicos, nunca de clientes: esses testam-se no computador, em `local`. A pasta `local`, os relatórios e as estruturas aprovadas não são enviados para o GitHub.

### PAC (experimental)

O PAC só existe para Windows e não tem linha de comandos. O workflow **PAC (experimental)** abre-o numa máquina Windows do GitHub e controla a janela, com o código de [pac-checks](https://github.com/jgoetzmann/pac-checks).

> **Não substitui a revisão manual.** Só exporta o separador WCAG: os separadores PDF/UA, Quality e AI têm de ser vistos no PAC. Pode deixar de funcionar quando o PAC for atualizado.

1. Ler a [licença do PAC](https://pac.pdf-accessibility.org/en/resources/general-terms/end-user-license-agreement). Se concordar, criar a variável `ACCEPT_PAC_EULA` com o valor `true` em **Settings > Secrets and variables > Actions > Variables**.
2. Em **Actions > PAC (experimental) > Run workflow**, escolher a pasta e confirmar.
3. No fim, abrir a execução e descarregar `pac`, em **Artifacts**.

## Limites conhecidos

- Um PDF é reconhecido pelo sítio onde está. Se for movido ou mudar de nome, ou se a pasta das aprovações mudar de sítio, passa a ser comparado pelo nome, com aviso, ou deixa de ter aprovação. Outro documento posto no mesmo sítio é tratado como uma nova versão do primeiro.
- Se houver mais do que uma aprovação do mesmo PDF, por exemplo por ter sido copiada, nenhuma é usada: a verificação fica por fazer até se deixar só uma.
- Se a pasta das aprovações tiver atalhos para outras pastas, o que está dentro delas pode não ser encontrado.
- No Mac com processador Intel, só há versões antigas do pikepdf, a biblioteca que lê os PDF, sem as correções de segurança mais recentes. Usar só PDF de origem conhecida.
- Não mede contraste, a não ser com o PAC, nem avalia se a ordem de leitura faz sentido.
- As aprovações feitas antes da 0.3.0 podem aparecer como diferentes em PDF com marcas encaixadas, porque faltava parte do texto. Rever e aprovar de novo.
- Pode falhar texto dentro de objetos reutilizados do PDF (*Form XObjects*). Em caso de dúvida, confirmar no PAC.
- As recomendações do perfil Quadient estão por confirmar com quem desenha os templates.

## Pastas

- `validador/`: a ferramenta
- `perfis/`: recomendações de correção por origem (`generico`, `quadient`, `word`)
- `exemplos/`: PDF fictícios, bons e maus, para testar a ferramenta
- `testes/`: testes automáticos
- `terceiros/`: código de outros autores, com a respetiva licença
