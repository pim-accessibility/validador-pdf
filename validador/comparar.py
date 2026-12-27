"""Nível 3: compara a estrutura com a que uma pessoa aprovou."""
import difflib
import json
import os
import re
import unicodedata
from datetime import date
from pathlib import Path

from .estrutura import linhas
from .regras import REVER, criar

DESCONHECIDA = "origem desconhecida"
FORMATO = 2  # 2: guarda também o texto ao lado de ligações, listas e outros elementos


def ler_aprovacao(f):
    """Lê uma aprovação. Lança ValueError se o ficheiro não servir."""
    ref = json.loads(Path(f).read_text(encoding="utf-8"))
    e = ref.get("estrutura") if isinstance(ref, dict) else None
    if not isinstance(e, list) or not all(isinstance(l, str) for l in e):
        raise ValueError("não contém uma estrutura aprovada")
    return ref


def origem(pasta, pdf):
    """Identifica o PDF pelo caminho em relação à pasta das aprovações, seja qual for a pasta analisada."""
    pdf, pasta = Path(pdf).resolve(), Path(pasta).resolve()
    try:
        o = Path(os.path.relpath(pdf, pasta)).as_posix()
    except ValueError:  # Windows: discos diferentes
        o = pdf.as_posix()
    return unicodedata.normalize("NFC", o)  # o Mac pode devolver os acentos decompostos


def indice(pasta):
    """Devolve ({origem: ficheiro}, [(ficheiro ilegível, erro)])."""
    por_origem, ilegiveis = {}, []
    for f in sorted(Path(pasta).rglob("*.json")):
        try:
            o = ler_aprovacao(f).get("origem")
        except (OSError, ValueError, RecursionError) as ex:
            ilegiveis.append((f, ex))
            continue
        if isinstance(o, str):
            por_origem[o] = f
    return por_origem, ilegiveis


def pelo_nome(pasta, pdf, base):
    rel = Path(pdf).relative_to(base).with_suffix("")
    return Path(pasta) / Path(str(rel) + ".json")


def ficheiro(pasta, pdf, base, por_origem=None):
    """Aprovação deste PDF; se não houver, a do PDF com o mesmo nome dentro da pasta analisada."""
    return (por_origem or {}).get(origem(pasta, pdf)) or pelo_nome(pasta, pdf, base)


def ilegivel_deste(pdf, ilegiveis):
    """Aprovação ilegível que, pelo nome, pode ser a deste PDF."""
    nome = re.compile(re.escape(unicodedata.normalize("NFC", Path(pdf).stem)) + r"( \(\d+\))?")
    return next((f for f, _ in ilegiveis if nome.fullmatch(unicodedata.normalize("NFC", f.stem))), None)


def outro_ficheiro(aprovacao, pasta, pdf):
    """None se a aprovação for deste PDF. Se não, o caminho do outro PDF, ou DESCONHECIDA."""
    try:
        o = ler_aprovacao(aprovacao).get("origem")
    except (OSError, ValueError, RecursionError):
        return DESCONHECIDA
    return None if o == origem(pasta, pdf) else str(o or DESCONHECIDA)


def mesmo(a, b):
    """O mesmo ficheiro no disco, mesmo que o nome só mude nas maiúsculas."""
    return a == b or (a.exists() and b.exists() and a.samefile(b))


def onde_guardar(pasta, pdf, base, por_origem, substituir=False, guardados=()):
    """Devolve (ficheiro, aprovação de outro PDF que já lá estava com o mesmo nome ou None).

    Só escolhe a de outro PDF com «substituir», e nunca uma das que foram guardadas nesta execução.
    """
    f, nome = por_origem.get(origem(pasta, pdf)), pelo_nome(pasta, pdf, base)
    if f and (not substituir or not nome.exists() or mesmo(f, nome)):
        return f, None
    if not nome.exists():
        return nome, None
    if substituir and not any(mesmo(nome, g) for g in guardados):
        return nome, nome
    n, livre = 2, f
    while not livre or (not f and livre.exists()):
        livre = nome.with_name(f"{nome.stem} ({n}).json")
        n += 1
    return livre, nome


def aprovar(doc, destino, por, pasta=None):
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(
        {"formato": FORMATO, "pdf": Path(doc.caminho).name, "origem": origem(pasta or destino.parent, doc.caminho),
         "aprovado_por": por, "data": date.today().isoformat(),
         "estrutura": linhas(doc, True)}, ensure_ascii=False, indent=1), encoding="utf-8")


def comparar(doc, aprovacao, pasta=None):
    """Devolve (problemas, diferenças) ou None se não houver estrutura aprovada."""
    if not aprovacao.exists():
        return None
    ref = ler_aprovacao(aprovacao)
    dif = [l for l in difflib.unified_diff(ref["estrutura"], linhas(doc, True), lineterm="", n=1)
           if not l.startswith(("---", "+++"))]
    if not dif:
        return [], []
    n = sum(l[0] in "+-" for l in dif)
    nota = f"Aprovada em {ref.get('data', 'data desconhecida')} por {ref.get('aprovado_por', 'pessoa não indicada')}. "
    o = ref.get("origem")
    if o and o != origem(pasta or aprovacao.parent, doc.caminho):
        nota += f"A aprovação é de outro ficheiro: {o}. "
    if ref.get("formato") != FORMATO:
        nota += "Foi feita com uma versão anterior, que não guardava todo o texto: pode ser preciso aprovar de novo. "
    return [criar("estrutura-mudou", REVER, nivel="3. Estrutura aprovada", n=n,
                  exemplo=f"{nota}{n} linhas diferentes; ver o detalhe do documento.")], dif
