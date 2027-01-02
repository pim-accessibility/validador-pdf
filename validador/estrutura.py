"""Lê a árvore de etiquetas, o texto e os metadados de um PDF."""
import re
from collections import defaultdict
from dataclasses import dataclass, field

import pdfplumber
import pdfplumber.page
import pikepdf
from pdfminer.pdftypes import resolve1

NS_UA = "{http://www.aiim.org/pdfua/ns/id/}part"
NS_TITULO = "{http://purl.org/dc/elements/1.1/}title"


class _Marcas(pdfplumber.page.PDFPageAggregatorWithMarkedContent):
    """O pdfplumber só guarda a última marca: depois de uma marca interior fechar, o texto seguinte perdia a etiqueta.
    Aqui as marcas encaixam-se, e uma marca sem número (Span, por exemplo) continua a pertencer à de fora."""

    def begin_tag(self, tag, props=None):
        pilha = self.__dict__.setdefault("pilha", [])
        pilha.append((self.cur_tag, self.cur_mcid))
        fora_tag, fora_mcid = pilha[-1]
        super().begin_tag(tag, props)
        if self.cur_mcid is None and (fora_mcid is not None or fora_tag == "Artifact"):
            # Um artefacto dentro de texto etiquetado continua a ser artefacto.
            self.cur_mcid = None if self.cur_tag == "Artifact" else fora_mcid
            self.cur_tag = "Artifact" if "Artifact" in (self.cur_tag, fora_tag) else self.cur_tag

    def end_tag(self):
        pilha = self.__dict__.setdefault("pilha", [])
        self.cur_tag, self.cur_mcid = pilha.pop() if pilha else (None, None)

    # Um objeto reutilizado (Form XObject) mal fechado não pode mudar as marcas do resto da página.
    def begin_figure(self, *args):
        self.__dict__.setdefault("fora", []).append((list(self.__dict__.get("pilha", [])), self.cur_tag, self.cur_mcid))
        super().begin_figure(*args)

    def end_figure(self, *args):
        super().end_figure(*args)
        self.pilha, self.cur_tag, self.cur_mcid = self.fora.pop()


pdfplumber.page.PDFPageAggregatorWithMarkedContent = _Marcas


@dataclass
class No:
    tipo: str
    pagina: int | None = None
    alt: str | None = None
    idioma: str | None = None
    scope: str | None = None
    textos: list = field(default_factory=list)
    filhos: list = field(default_factory=list)

    def percorrer(self):
        yield self
        for f in self.filhos:
            yield from f.percorrer()

    def texto(self):
        """Texto do nó e dos descendentes, pela ordem da árvore."""
        return re.sub(r"\s+", " ", "".join(
            p if isinstance(p, str) else p.texto() + " " for p in self.textos)).strip()

    def primeira_pagina(self):
        return next((n.pagina for n in self.percorrer() if n.pagina), None)


@dataclass
class Documento:
    caminho: str
    paginas: int = 0
    etiquetado: bool = False
    titulo: str | None = None
    mostra_titulo: bool = False
    idioma: str | None = None
    pdfua: str | None = None
    produtor: str | None = None
    bloqueia_apoio: bool = False
    tem_texto: bool = False
    tem_imagens: bool = False
    vazias: list = field(default_factory=list)          # páginas sem nada
    raizes: list = field(default_factory=list)
    artefactos: dict = field(default_factory=dict)      # página -> texto ignorado
    sem_etiqueta: dict = field(default_factory=dict)    # página -> texto por etiquetar

    def nos(self):
        for r in self.raizes:
            yield from r.percorrer()


def _str(v):
    return str(v).strip() if v is not None else None


def _scope(elem):
    a = elem.get("/A")
    if a is None:
        return None
    for d in (a if isinstance(a, pikepdf.Array) else [a]):
        if isinstance(d, pikepdf.Dictionary) and "/Scope" in d:
            return str(d["/Scope"]).lstrip("/")
    return None


def _texto_paginas(caminho):
    """Texto por (página, mcid), texto em artefactos e texto sem etiqueta."""
    marcado, artefactos, soltos = defaultdict(list), defaultdict(list), defaultdict(list)
    texto = imagens = False
    vazias = []
    with pdfplumber.open(caminho) as pdf:
        for p in pdf.pages:
            imagens = imagens or bool(p.images)
            if not any(p.objects.values()) and not resolve1(p.page_obj.annots):
                vazias.append(p.page_number)
            anterior = None
            for c in p.chars:
                texto = True
                if c.get("mcid") is not None:
                    destino = marcado[(p.page_number, c["mcid"])]
                elif c.get("tag") == "Artifact":
                    destino = artefactos[p.page_number]
                else:
                    destino = soltos[p.page_number]
                # Repõe o espaço quando há salto visual entre caracteres.
                if destino and anterior and (
                        abs(c["top"] - anterior["top"]) > c["size"] * 0.6
                        or c["x0"] - anterior["x1"] > c["size"] * 0.2):
                    destino.append(" ")
                destino.append(c["text"])
                anterior = c
            p.close()
    limpa = lambda d: {k: t for k, v in d.items()
                       if (t := re.sub(r"\s+", " ", "".join(v)).strip())}
    return {k: "".join(v) for k, v in marcado.items()}, limpa(artefactos), limpa(soltos), texto, imagens, vazias


def ler(caminho):
    doc = Documento(str(caminho))
    textos, doc.artefactos, doc.sem_etiqueta, doc.tem_texto, doc.tem_imagens, doc.vazias = _texto_paginas(caminho)
    with pikepdf.open(caminho) as pdf:
        raiz = pdf.Root
        doc.paginas = len(pdf.pages)
        num = {p.objgen: i for i, p in enumerate(pdf.pages, 1)}
        doc.idioma = _str(raiz.get("/Lang")) or None
        doc.produtor = _str(pdf.docinfo.get("/Producer")) if pdf.docinfo is not None else None
        doc.mostra_titulo = bool(raiz.get("/ViewerPreferences", {}).get("/DisplayDocTitle", False))
        doc.bloqueia_apoio = pdf.is_encrypted and not pdf.allow.accessibility
        with pdf.open_metadata(set_pikepdf_as_editor=False, update_docinfo=False) as m:
            doc.pdfua = _str(m.get(NS_UA))
            doc.titulo = _str(m.get(NS_TITULO))
        if not doc.titulo and "/Title" in pdf.docinfo:
            doc.titulo = _str(pdf.docinfo["/Title"])

        arv = raiz.get("/StructTreeRoot")
        if arv is None or arv.get("/K") is None:
            return doc
        doc.etiquetado = True
        mapa = {str(k): str(v) for k, v in (arv.get("/RoleMap") or {}).items()}

        def papel(s):
            vistos = set()
            while s in mapa and s not in vistos:
                vistos.add(s)
                s = mapa[s]
            return s.lstrip("/")

        def pagina(obj, herdada):
            return num.get(obj["/Pg"].objgen, herdada) if "/Pg" in obj else herdada

        def lista(k):
            return list(k) if isinstance(k, pikepdf.Array) else [k]

        usados = set()

        def buscar(pg, mcid):
            usados.add((pg, mcid))
            return textos.get((pg, mcid), "")

        def construir(e, pg, nivel=0):
            pg = pagina(e, pg)
            no = No(papel(str(e.get("/S", "/?"))), alt=_str(e.get("/Alt")),
                    idioma=_str(e.get("/Lang")), scope=_scope(e))
            if nivel > 200:
                return no
            for k in lista(e.get("/K", pikepdf.Array())):
                if isinstance(k, int):
                    no.pagina = no.pagina or pg
                    no.textos.append(buscar(pg, k))
                elif isinstance(k, pikepdf.Dictionary):
                    if k.get("/Type") == "/MCR" or ("/MCID" in k and "/S" not in k):
                        p = pagina(k, pg)
                        no.pagina = no.pagina or p
                        no.textos.append(buscar(p, int(k["/MCID"])))
                    elif k.get("/Type") == "/OBJR":
                        no.pagina = no.pagina or pagina(k, pg)
                    else:
                        f = construir(k, pg, nivel + 1)
                        no.filhos.append(f)
                        no.textos.append(f)
            if "/ActualText" in e:
                no.textos = [str(e["/ActualText"])]
            no.pagina = no.pagina or (pg if "/Pg" in e else None)
            return no

        doc.raizes = [construir(k, None) for k in lista(arv["/K"]) if isinstance(k, pikepdf.Dictionary)]
        # Texto marcado que nenhuma etiqueta refere: também não chega ao leitor de ecrã.
        for (pg, mcid), t in sorted(textos.items()):
            if (pg, mcid) not in usados and t.strip():
                doc.sem_etiqueta[pg] = (doc.sem_etiqueta.get(pg, "") + " " + t.strip()).strip()
    return doc


GRUPOS = {"Document", "Part", "Sect", "Div", "Art", "NonStruct", "Span", "THead", "TBody", "TFoot"}


def linhas(doc, normalizar=False):
    """Árvore em linhas de texto, pela ordem em que o leitor de ecrã a percorre."""
    saida, pendente = [], []

    def limpar(t):
        t = re.sub(r"\s+", " ", t).strip()
        return re.sub(r"\d", "9", t) if normalizar else t

    def despejar(nivel):
        """Escreve o texto que está ao lado de outros elementos, e não dentro deles."""
        t = limpar("".join(pendente))
        pendente.clear()
        if t:
            saida.append("  " * nivel + f"(texto): {t}")

    def visivel(n):
        return n.tipo not in GRUPOS or n.alt is not None

    def visitar(n, nivel):
        mostra = visivel(n)
        folha = not any(visivel(f) for g in n.filhos for f in g.percorrer())
        if mostra:
            despejar(nivel)
            t = limpar(n.texto()) if folha else ""
            l = "  " * nivel + n.tipo
            if n.scope:
                l += f" [{n.scope}]"
            if n.alt is not None:
                l += f" (alternativa: {n.alt})"
            saida.append(l + (f": {t}" if t else ""))
            if folha:
                return
        separa = n.tipo != "Span"  # um Span faz parte da frase; os outros grupos são blocos
        if separa:
            despejar(nivel)
        # Com ActualText, os filhos não estão em «textos». Os que têm elementos visíveis continuam a contar.
        presentes = {id(x) for x in n.textos}
        for x in n.textos + [f for f in n.filhos if id(f) not in presentes and any(visivel(g) for g in f.percorrer())]:
            if isinstance(x, str):
                pendente.append(x)
            else:
                visitar(x, nivel + mostra)
        if separa:
            despejar(nivel + mostra)
        else:
            pendente.append(" ")

    for r in doc.raizes:
        visitar(r, 0)
    despejar(0)
    return saida
