"""Gera os PDF fictícios. Só é preciso para os recriar: pip install weasyprint==70.0"""
from pathlib import Path

import pikepdf
import weasyprint

AQUI = Path(__file__).parent / "pdf"
IMG = ("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='80' height='30'%3E"
       "%3Crect width='80' height='30' fill='%231d4f91'/%3E%3C/svg%3E")
CSS = """@page{size:A4;margin:2.2cm;@bottom-center{content:RODAPE;font-size:9pt}}
body{font:11pt 'DejaVu Sans'}table{border-collapse:collapse;width:100%}th,td{border:1px solid #555;padding:4pt;text-align:left}"""


def pagina(titulo="Extrato de conta, novembro de 2026", lang="pt-PT", alt="Banco Exemplo", h2="h2", th='th scope="col"',
           troca=False, lista=True, linhas=6, rodape="'Página ' counter(page)", sem_prazo=False):
    f = th.split()[0]
    saldo, prazo = "<p>Saldo final: 1250,00 euros.</p>", "<p>Pague a prestação até 15 de janeiro de 2027.</p>"
    if sem_prazo:
        prazo = ""
    itens = ["Comissão de manutenção: 5,00 euros", "Imposto do selo: 0,20 euros", "Juros: 0,00 euros"]
    ls = "<ul>" + "".join(f"<li>{i}</li>" for i in itens) + "</ul>" if lista else "".join(f"<p>- {i}</p>" for i in itens)
    corpo = "".join(f"<tr><td>{i % 28 + 1:02d}/11/2026</td><td>Compra {i}</td><td>{i},00</td></tr>" for i in range(1, linhas + 1))
    return f"""<html lang="{lang}"><head><title>{titulo}</title><style>{CSS.replace("RODAPE", rodape)}</style></head><body>
<img src="{IMG}" alt="{alt}"><h1>Extrato de conta</h1>{prazo + saldo if troca else saldo + prazo}
<{h2}>Movimentos</{h2}><table><thead><tr><{th}>Data</{f}><{th}>Descrição</{f}><{th}>Débito em euros</{f}></tr></thead><tbody>{corpo}</tbody></table>
<{h2}>Comissões</{h2}>{ls}</body></html>"""


def completar(caminho, scope=True, rodape_artefacto=True):
    """O WeasyPrint não escreve o âmbito dos cabeçalhos nem marca o rodapé como artefacto."""
    with pikepdf.open(caminho, allow_overwriting_input=True) as pdf:
        if scope:
            for o in pdf.objects:
                if isinstance(o, pikepdf.Dictionary) and o.get("/S") == "/TH":
                    o["/A"] = pikepdf.Dictionary(O=pikepdf.Name.Table, Scope=pikepdf.Name.Column)
        if rodape_artefacto:
            for pag in pdf.pages:
                ops = list(pikepdf.parse_content_stream(pag))
                ultimo = max(i for i, (a, b) in enumerate(ops) if str(b) == "BDC" and "/MCID" in a[1])
                mcid = int(ops[ultimo][0][1]["/MCID"])
                ops[ultimo] = ([pikepdf.Name.Artifact], pikepdf.Operator("BMC"))
                pag.Contents = pdf.make_stream(pikepdf.unparse_content_stream(ops))
                for o in pdf.objects:
                    if isinstance(o, pikepdf.Dictionary) and o.get("/Type") == "/StructElem" and "/K" in o:
                        k = o["/K"]
                        if isinstance(k, pikepdf.Array):
                            for i in reversed(range(len(k))):
                                x = k[i]
                                m = x if isinstance(x, int) else x.get("/MCID") if isinstance(x, pikepdf.Dictionary) else None
                                pg = (x.get("/Pg") if isinstance(x, pikepdf.Dictionary) else None) or o.get("/Pg")
                                if m == mcid and pg is not None and pg.objgen == pag.objgen:
                                    del k[i]
        pdf.save(caminho)


CASOS = {
    "bom/extrato-simples": {},
    "mau/titulo-e-idioma": dict(titulo="template_v3", lang="en"),
    "mau/imagem-alternativa-fraca": dict(alt="imagem1.png"),
    "mau/titulos-saltados": dict(h2="h4"),
    "mau/tabela-sem-cabecalhos": dict(th="td"),
    "mau/lista-escrita-a-mao": dict(lista=False),
    "mau/tabela-longa": dict(linhas=60),
    "mau/ordem-trocada": dict(troca=True),
    "mau/prazo-so-no-rodape": dict(sem_prazo=True, rodape="'Pague até 15 de janeiro de 2027'"),
}

if __name__ == "__main__":
    for nome, op in CASOS.items():
        d = AQUI / f"{nome}.pdf"
        d.parent.mkdir(parents=True, exist_ok=True)
        weasyprint.HTML(string=pagina(**op)).write_pdf(d, pdf_variant="pdf/ua-1")
        completar(d)
    d = AQUI / "mau/texto-sem-etiqueta.pdf"
    weasyprint.HTML(string=pagina()).write_pdf(d, pdf_variant="pdf/ua-1")
    completar(d, rodape_artefacto=False)
    d = AQUI / "mau/cabecalhos-sem-ambito.pdf"
    weasyprint.HTML(string=pagina()).write_pdf(d, pdf_variant="pdf/ua-1")
    completar(d, scope=False)
    weasyprint.HTML(string=pagina()).write_pdf(AQUI / "mau/sem-etiquetas.pdf")
    with pikepdf.open(AQUI / "bom/extrato-simples.pdf") as pdf:
        for o in pdf.objects:
            if isinstance(o, pikepdf.Dictionary) and o.get("/S") == "/Figure" and "/Alt" in o:
                del o["/Alt"]
        pdf.save(AQUI / "mau/imagem-sem-alternativa.pdf")
