"""Nível 2: regras próprias, para o que o veraPDF não avalia ou não explica."""
import re
from dataclasses import dataclass, field
from pathlib import Path

FALHA, REVER, INCOMPLETO = "Falha", "Rever", "Incompleto"


@dataclass
class Problema:
    regra: str
    estado: str
    titulo: str
    criterio: str
    impacto: str
    nivel: str
    pagina: int | None = None
    exemplo: str = ""
    ocorrencias: int = 1
    original: str = ""          # mensagem original, em inglês, do veraPDF


# regra: (título, critério, quem afeta)
CATALOGO = {
    "sem-etiquetas": ("O PDF não tem etiquetas", "EN 301 549 10.1.3.1; PDF/UA-1 7.1",
                      "Quem usa leitor de ecrã não tem títulos, tabelas nem ordem de leitura fiável."),
    "digitalizado": ("O PDF parece ser uma imagem digitalizada, sem texto", "EN 301 549 10.1.1.1 e 10.1.4.5",
                     "Quem usa leitor de ecrã não ouve nada."),
    "bloqueado": ("A proteção do PDF bloqueia as tecnologias de apoio", "PDF/UA-1 7.16",
                  "O leitor de ecrã pode não conseguir ler o conteúdo."),
    "titulo-falta": ("Falta o título do documento", "EN 301 549 10.2.4.2; PDF/UA-1 7.1",
                     "Quem usa leitor de ecrã não sabe que documento abriu."),
    "titulo-fraco": ("O título parece um nome de ficheiro ou é genérico", "EN 301 549 10.2.4.2",
                     "Quem usa leitor de ecrã ouve um título que não identifica o documento."),
    "titulo-janela": ("A janela mostra o nome do ficheiro em vez do título", "PDF/UA-1 7.1",
                      "O leitor de ecrã pode anunciar o nome do ficheiro."),
    "idioma-falta": ("Falta o idioma do documento", "EN 301 549 10.3.1.1; PDF/UA-1 7.2",
                     "O leitor de ecrã pode ler com a pronúncia de outra língua."),
    "idioma-outro": ("O idioma do documento não é o esperado", "EN 301 549 10.3.1.1",
                     "O leitor de ecrã lê com a pronúncia errada."),
    "pdfua-falta": ("O ficheiro não declara a norma PDF/UA", "PDF/UA-1 5",
                    "Sem efeito direto na leitura, mas impede a conformidade com a norma."),
    "sem-titulos": ("O documento não tem títulos etiquetados", "EN 301 549 10.1.3.1",
                    "Quem usa leitor de ecrã não consegue saltar entre secções."),
    "nivel-saltado": ("Há níveis de título saltados", "EN 301 549 10.1.3.1; PDF/UA-1 7.4.2",
                      "A hierarquia do documento fica confusa para quem navega por títulos."),
    "titulo-vazio": ("Há títulos etiquetados sem texto", "EN 301 549 10.1.3.1 e 10.2.4.6",
                     "O leitor de ecrã anuncia títulos vazios."),
    "imagem-sem-alt": ("Imagem sem texto alternativo", "EN 301 549 10.1.1.1; PDF/UA-1 7.3",
                       "Quem não vê a imagem não recebe a informação."),
    "alt-fraco": ("O texto alternativo parece um nome de ficheiro ou é genérico", "EN 301 549 10.1.1.1",
                  "Quem não vê a imagem ouve um texto que não a descreve."),
    "tabela-sem-th": ("Tabela sem células de cabeçalho", "EN 301 549 10.1.3.1; PDF/UA-1 7.5",
                      "Quem usa leitor de ecrã ouve valores sem saber a que coluna pertencem."),
    "th-sem-scope": ("Cabeçalhos de tabela sem âmbito (Scope)", "EN 301 549 10.1.3.1; PDF/UA-1 7.5",
                     "O leitor de ecrã pode associar mal os valores aos cabeçalhos."),
    "tabela-partida": ("Tabela possivelmente partida na mudança de página", "EN 301 549 10.1.3.1",
                       "O leitor de ecrã anuncia várias tabelas em vez de uma."),
    "lista-falsa": ("Texto que parece uma lista, mas não está etiquetado como lista", "EN 301 549 10.1.3.1",
                    "Quem usa leitor de ecrã não sabe que é uma lista nem quantos itens tem."),
    "texto-solto": ("Texto sem etiqueta nem marca de artefacto", "EN 301 549 10.1.3.1; PDF/UA-1 7.1",
                    "O leitor de ecrã pode não ler este texto."),
    "texto-ignorado": ("Texto marcado como artefacto: confirmar que não faz falta", "EN 301 549 10.1.3.1",
                       "O leitor de ecrã não lê este texto."),
    "pagina-vazia": ("Há páginas sem nenhum conteúdo", "Boa prática, sem critério próprio",
                     "Quem usa leitor de ecrã pode pensar que o documento acabou ou que falta conteúdo."),
    "estrutura-mudou": ("A estrutura é diferente da que foi aprovada", "EN 301 549 10.1.3.1 e 10.1.3.2",
                        "A ordem de leitura ou as etiquetas podem ter piorado."),
}

FICHEIRO = re.compile(r"\.(pdf|docx?|png|jpe?g|gif|svg|bmp|tiff?|wfd|indd)$|^[\w-]*_v?\d+\w*$", re.I)
GENERICO = re.compile(r"^(sem t[ií]tulo|untitled|documento?\s*\d*|document\s*\d*|template.*|"
                      r"(imagem|image|img|foto|figura|figure|picture|gr[aá]fico)[\s_-]*\d*)$", re.I)
MARCA = re.compile(r"^\s*(?:[•◦▪‣·–—*-]|\d{1,2}[.)]|[a-z]\))\s+\S")
# Um número de página em artefacto está certo segundo a PDF/UA-1: não é preciso rever.
NUM_PAGINA = re.compile(r"^(p[aá]g(ina|\.)?|page)?\s*\d+\s*((de|of|/)\s*\d+)?$", re.I)


def fraco(t):
    t = t.strip()
    return bool(FICHEIRO.search(t) or GENERICO.match(t))


def criar(regra, estado, pagina=None, exemplo="", nivel="2. Regras próprias", n=1):
    t, c, i = CATALOGO[regra]
    exemplo = exemplo if len(exemplo) < 260 else exemplo[:257] + "…"
    return Problema(regra, estado, t, c, i, nivel, pagina, exemplo, n)


def avaliar(doc, idioma="pt-PT"):
    p = []
    add = lambda *a, **k: p.append(criar(*a, **k))

    if not doc.tem_texto and doc.tem_imagens:
        add("digitalizado", FALHA)
    for pg in doc.vazias:
        add("pagina-vazia", REVER, pg)
    if doc.bloqueia_apoio:
        add("bloqueado", FALHA)
    if not doc.titulo:
        add("titulo-falta", FALHA)
    elif fraco(doc.titulo) or doc.titulo.lower() == Path(doc.caminho).stem.lower():
        add("titulo-fraco", REVER, exemplo=doc.titulo)
    if doc.titulo and not doc.mostra_titulo:
        add("titulo-janela", FALHA)
    if not doc.idioma:
        add("idioma-falta", FALHA)
    elif idioma and doc.idioma.lower() != idioma.lower():
        # «pt» para «pt-PT» é incompleto; outra língua é erro.
        mesma = doc.idioma.lower().split("-")[0] == idioma.lower().split("-")[0]
        add("idioma-outro", REVER if mesma else FALHA, exemplo=f"Encontrado: {doc.idioma}. Esperado: {idioma}.")
    if not doc.pdfua:
        add("pdfua-falta", FALHA)
    if not doc.etiquetado:
        add("sem-etiquetas", FALHA)
        return p

    nos = list(doc.nos())
    titulos = [n for n in nos if re.fullmatch(r"H[1-6]?", n.tipo)]
    if not titulos:
        add("sem-titulos", REVER)
    anterior = 0
    for n in titulos:
        if not n.texto():
            add("titulo-vazio", FALHA, n.primeira_pagina(), n.tipo)
        if n.tipo != "H":
            nivel = int(n.tipo[1])
            if nivel > anterior + 1:
                de = f"de H{anterior} para {n.tipo}" if anterior else f"começa em {n.tipo}"
                add("nivel-saltado", FALHA, n.primeira_pagina(), f"{n.texto()} ({de})")
            anterior = nivel

    for n in nos:
        if n.tipo == "Figure":
            if not n.alt:
                add("imagem-sem-alt", FALHA, n.primeira_pagina(), n.texto())
            elif fraco(n.alt):
                add("alt-fraco", REVER, n.primeira_pagina(), n.alt)

    tabelas = [n for n in nos if n.tipo == "Table"]
    cabecalhos = []
    for t in tabelas:
        ths = [n for n in t.percorrer() if n.tipo == "TH"]
        primeira = next((n for n in t.percorrer() if n.tipo == "TR"), None)
        cab = primeira.texto() if primeira else ""
        cabecalhos.append((t, cab))
        if not ths:
            add("tabela-sem-th", FALHA, t.primeira_pagina(), f"Primeira linha: {cab}")
        elif sem := [n for n in ths if not n.scope]:
            add("th-sem-scope", REVER, t.primeira_pagina(), ", ".join(n.texto() for n in sem[:5]), n=len(sem))
    for (a, ca), (b, cb) in zip(cabecalhos, cabecalhos[1:]):
        pa, pb = [n.pagina for n in a.percorrer() if n.pagina], b.primeira_pagina()
        if ca and ca == cb and pa and pb and pb == max(pa) + 1:
            add("tabela-partida", REVER, pb, f"O cabeçalho repete-se: {cb}")

    seguidos = []
    for n in [x for x in nos if x.tipo in ("P", "LI", "H1", "H2", "H3", "Table")] + [None]:
        if n is not None and n.tipo == "P" and MARCA.match(n.texto()):
            seguidos.append(n)
            continue
        if len(seguidos) > 1:
            add("lista-falsa", REVER, seguidos[0].primeira_pagina(), " / ".join(s.texto() for s in seguidos[:3]))
        seguidos = []

    for pg, t in doc.sem_etiqueta.items():
        add("texto-solto", FALHA, pg, t)
    for pg, t in doc.artefactos.items():
        if not NUM_PAGINA.match(t):
            add("texto-ignorado", REVER, pg, t)
    return p
