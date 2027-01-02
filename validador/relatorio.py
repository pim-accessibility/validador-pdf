"""Gera o relatório HTML acessível, em português."""
import json
from html import escape as e
from pathlib import Path

from . import pac
from .estrutura import linhas
from .regras import FALHA, INCOMPLETO, REVER

PERFIS = Path(__file__).resolve().parent.parent / "perfis"

MANUAL = [
    "Ouvir o documento do princípio ao fim com o NVDA e o Adobe Acrobat Reader: percebe-se o valor, o prazo e o que fazer?",
    "Confirmar que a ordem de leitura faz sentido.",
    "Confirmar que os textos alternativos descrevem a informação da imagem.",
    "Confirmar que o que parece título está etiquetado como título.",
    "Medir o contraste do texto (4,5:1, ou 3:1 em texto grande) e dos gráficos (3:1).",
    "Confirmar que a cor não é a única forma de transmitir informação.",
    "Abrir o PDF no PAC e rever os separadores PDF/UA, WCAG, Quality e AI.",
]

CSS = """
body{font:1rem/1.6 system-ui,'Segoe UI',Arial,sans-serif;color:#1b1b1b;background:#fff;margin:0}
main,header,footer{max-width:64rem;margin:0 auto;padding:1rem 1.25rem}
header{border-bottom:3px solid #1d4f91}h1{font-size:1.9rem;line-height:1.25;margin:.5rem 0}
h2{font-size:1.45rem;margin-top:2.5rem}h3{font-size:1.15rem;margin-top:1.75rem}
a{color:#1d4f91}a:focus,summary:focus,[tabindex]:focus{outline:3px solid #b35c00;outline-offset:2px}
.saltar{position:absolute;left:-999rem}.saltar:focus{left:1rem;top:1rem;background:#fff;padding:.5rem}
.rolar{overflow-x:auto}table{border-collapse:collapse;width:100%}caption{text-align:left;font-weight:600;padding:.5rem 0}
th,td{border:1px solid #767676;padding:.5rem;text-align:left;vertical-align:top}thead th{background:#eef2f7}
.aviso{border-left:.4rem solid #b35c00;background:#fdf5ea;padding:.75rem 1rem}
.problema{border:1px solid #767676;border-left:.4rem solid #b35c00;padding:.25rem 1rem 1rem;margin:1rem 0}
.problema.falha{border-left-color:#a4161a}.estado{font-weight:700}.falha .estado{color:#a4161a}.rever .estado{color:#7a3e00}
dt{font-weight:600;margin-top:.5rem}dd{margin:0;overflow-wrap:anywhere}
pre{background:#f5f5f5;border:1px solid #767676;padding:.75rem;white-space:pre-wrap;overflow-wrap:anywhere}
summary{cursor:pointer;font-weight:600;padding:.35rem 0}
@media print{details>*{display:block}}
"""


def carregar_perfil(nome):
    p = json.loads((PERFIS / f"{nome}.json").read_text(encoding="utf-8"))
    if "base" in p:
        b = carregar_perfil(p["base"])
        p["recomendacoes"] = {**b["recomendacoes"], **p["recomendacoes"]}
    return p


def recomendacao(perfil, regra):
    r = perfil["recomendacoes"]
    if regra.startswith("pac-"):
        return r["pac"]
    chave = regra.split("-")[1] if regra.startswith("verapdf-") else regra
    if regra.startswith("verapdf-tipos-letra"):
        chave = "tipos-letra"
    return r.get(chave) or r["outro"]


def resultado(problemas, faltas=()):
    """faltas: verificações que não foram feitas. Sem elas, não se pode dizer que não há falhas."""
    if any(p.estado == FALHA for p in problemas):
        return FALHA
    if faltas:
        return INCOMPLETO
    return REVER if problemas else "Sem falhas automáticas"


def plural(n, um, varios):
    return f"{n} {um if n == 1 else varios}"


def agrupar(docs):
    """Junta a mesma regra em todos os documentos: uma causa, um problema."""
    g = {}
    for d in docs:
        for p in d["problemas"]:
            g.setdefault((p.estado, p.regra), []).append((d["nome"], p))
    return sorted(g.items(), key=lambda kv: (kv[0][0] != FALHA, -len({n for n, _ in kv[1]}), kv[0][1]))


def pac_celula(d):
    return f'<td>{e(pac.resumo(d["pac"]) if d["pac"] else "Não verificado")}</td>'


def pac_detalhe(r):
    l = [f"<li>{c} {e(pac.PONTOS[c][0])}: {plural(f, 'falha', 'falhas')}, {plural(a, 'aviso', 'avisos')}</li>" for c, (_, a, f) in r["pontos"].items() if a or f]
    return (f"<p><strong>PAC {e(r['versao'])}, separador WCAG:</strong> {e(pac.resumo(r))}. O PAC escreve: «{e(r['resultado'])}» Os avisos têm de ser vistos no PAC. "
            f"Os separadores PDF/UA, Quality e AI não estão incluídos.</p>" + (f"<ul>{''.join(l)}</ul>" if l else ""))


def gerar(docs, perfil, info):
    grupos = agrupar(docs)
    nf = sum(k[0] == FALHA for k, _ in grupos)
    nr = len(grupos) - nf
    o = [f"""<!doctype html>
<html lang="pt-PT"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Relatório de acessibilidade de PDF, {e(info['data'])}</title><style>{CSS}</style></head><body>
<a class="saltar" href="#conteudo">Saltar para o conteúdo</a>
<header><h1>Relatório de acessibilidade de PDF</h1>
<p>{e(info['data'])}. {plural(len(docs), 'documento analisado', 'documentos analisados')}. Perfil: {e(perfil['nome'])}.</p></header>
<main id="conteudo" tabindex="-1">
<h2>Resumo</h2>
<p><strong>{plural(nf, 'problema a corrigir', 'problemas a corrigir')}</strong> e <strong>{plural(nr, 'ponto a rever', 'pontos a rever')}</strong>.
Cada problema conta uma vez, mesmo que apareça em vários documentos.</p>
<p class="aviso">Este relatório mostra só o que se consegue verificar automaticamente.
<strong>Não prova que um documento é acessível.</strong> Falta fazer os <a href="#manual">testes manuais</a>.</p>"""]
    if info["verapdf_erro"]:
        o.append(f'<p class="aviso"><strong>O nível 1 (veraPDF) não foi executado.</strong> {e(info["verapdf_erro"])} '
                 'A conformidade com a norma PDF/UA não foi verificada.</p>')
    for x in info["avisos"]:
        o.append(f'<p class="aviso"><strong>Aviso:</strong> {e(x)}</p>')
    o.append('<div class="rolar" tabindex="0" role="region" aria-label="Resultado por documento"><table><caption>Resultado por documento</caption><thead><tr>'
             '<th scope="col">Documento</th><th scope="col">Resultado</th><th scope="col">Falhas</th><th scope="col">A rever</th>'
             '<th scope="col">veraPDF</th>' + ('<th scope="col">PAC (WCAG)</th>' if info["pac"] else "") + '<th scope="col">Estrutura aprovada</th></tr></thead><tbody>')
    for i, d in enumerate(docs):
        f = len({p.regra for p in d["problemas"] if p.estado == FALHA})
        r = len({p.regra for p in d["problemas"] if p.estado == REVER})
        o.append(f'<tr><th scope="row"><a href="#doc{i}">{e(d["nome"])}</a></th><td>{resultado(d["problemas"], d["faltas"])}</td>'
                 f'<td>{f}</td><td>{r}</td><td>{e(d["verapdf"])}</td>{pac_celula(d) if info["pac"] else ""}<td>{e(d["estrutura"])}</td></tr>')
    o.append("</tbody></table></div>")

    o.append(f'<h2>Problemas e correções</h2><p>{e(perfil["onde_corrigir"])}</p>')
    for (estado, regra), lista in grupos:
        p = lista[0][1]
        por_doc = {}
        for nome, x in lista:
            por_doc.setdefault(nome, []).append(x)
        onde = []
        for nome, xs in por_doc.items():
            pg = sorted({x.pagina for x in xs if x.pagina})
            total = sum(x.ocorrencias for x in xs)
            pgs = f", {'página' if len(pg) == 1 else 'páginas'} {', '.join(map(str, pg[:12]))}{' e outras' if len(pg) > 12 else ''}" if pg else ""
            onde.append(f"<li>{e(nome)}{pgs} ({plural(total, 'ocorrência', 'ocorrências')})</li>")
        exemplos = list(dict.fromkeys(x.exemplo for _, x in lista if x.exemplo))[:3]
        o.append(f'<section class="problema {estado.lower()}"><h3><span class="estado">{estado}:</span> {e(p.titulo)}</h3><dl>'
                 f'<dt>Quem afeta</dt><dd>{e(p.impacto)}</dd><dt>Como corrigir</dt><dd>{e(recomendacao(perfil, regra))}</dd>'
                 f'<dt>Onde</dt><dd><ul>{"".join(onde)}</ul></dd>')
        if exemplos:
            o.append(f'<dt>{"Exemplo" if len(exemplos) == 1 else "Exemplos"}</dt><dd><ul>{"".join(f"<li>{e(x)}</li>" for x in exemplos)}</ul></dd>')
        o.append(f"<dt>Critério</dt><dd>{e(p.criterio)}</dd><dt>Detetado por</dt><dd>Nível {e(p.nivel)}</dd>")
        if p.original:
            o.append(f'<dt>Mensagem original do veraPDF</dt><dd lang="en">{e(p.original)}</dd>')
        o.append("</dl></section>")
    if not grupos:
        o.append("<p>Não foram encontradas falhas automáticas, mas há verificações que não foram feitas. Ver o detalhe por documento.</p>"
                 if any(d["faltas"] for d in docs) else "<p>Não foram encontradas falhas automáticas.</p>")

    o.append('<h2 id="manual">Testes manuais que faltam</h2><ul>' + "".join(f"<li>{e(m)}</li>" for m in MANUAL) + "</ul>")

    o.append("<h2>Detalhe por documento</h2>")
    for i, d in enumerate(docs):
        x = d["doc"]
        o.append(f'<h3 id="doc{i}">{e(d["nome"])}</h3>')
        if d["faltas"]:
            o.append(f'<p><strong>Verificações por fazer:</strong> {e(" ".join(d["faltas"]))}</p>')
        if d["pac"]:
            o.append(pac_detalhe(d["pac"]))
        if x is None:
            o.append(f'<p>Não foi possível abrir este ficheiro: {e(d["erro"])}</p>')
            continue
        o.append(f'<dl><dt>Título</dt><dd>{e(x.titulo or "Em falta")}</dd><dt>Idioma</dt><dd>{e(x.idioma or "Em falta")}</dd>'
                 f'<dt>Norma declarada</dt><dd>{"PDF/UA-" + e(x.pdfua) if x.pdfua else "Nenhuma"}</dd><dt>Páginas</dt><dd>{x.paginas}</dd>'
                 f'<dt>Programa que gerou o PDF</dt><dd>{e(x.produtor or "Não indicado")}</dd></dl>')
        if d["aprovacao_de"]:
            o.append(f'<p>Não há uma aprovação confirmada deste ficheiro. Foi comparado com a que tem o mesmo nome: {e(d["aprovacao_de"])}.</p>')
        if d["dif"]:
            o.append("<details open><summary>Diferenças em relação à estrutura aprovada</summary>"
                     "<p>As linhas com «-» estavam na versão aprovada. As linhas com «+» são novas. Os algarismos aparecem como 9.</p>"
                     f'<pre>{e(chr(10).join(d["dif"][:200]))}</pre></details>')
        arv = linhas(x)
        if arv:
            corte = f"<p>Mostradas as primeiras 400 de {len(arv)} linhas.</p>" if len(arv) > 400 else ""
            o.append("<details><summary>O que o leitor de ecrã encontra, por ordem</summary>"
                     f'<p>Ler esta lista ajuda a rever a ordem de leitura. Não substitui o teste com NVDA.</p>{corte}<pre>{e(chr(10).join(arv[:400]))}</pre></details>')
    o.append(f"""</main><footer><p>validador-pdf {e(info['versao'])}; veraPDF {e(info['verapdf_versao'] or 'não executado')};
norma {e(info['norma'])}; idioma esperado {e(info['idioma'])}.</p></footer></body></html>""")
    return "\n".join(o)
