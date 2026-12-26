"""Nível 3: compara a estrutura com a que uma pessoa aprovou."""
import difflib
import json
from datetime import date
from pathlib import Path

from .estrutura import linhas
from .regras import REVER, criar


def ficheiro(pasta, pdf, base):
    rel = Path(pdf).relative_to(base).with_suffix("")
    return Path(pasta) / Path(str(rel) + ".json")


def aprovar(doc, destino, por):
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(
        {"pdf": Path(doc.caminho).name, "aprovado_por": por, "data": date.today().isoformat(),
         "estrutura": linhas(doc, True)}, ensure_ascii=False, indent=1), encoding="utf-8")


def comparar(doc, origem):
    """Devolve (problemas, diferenças) ou None se não houver estrutura aprovada."""
    if not origem.exists():
        return None
    ref = json.loads(origem.read_text(encoding="utf-8"))
    dif = [l for l in difflib.unified_diff(ref["estrutura"], linhas(doc, True), lineterm="", n=1)
           if not l.startswith(("---", "+++"))]
    if not dif:
        return [], []
    n = sum(l[0] in "+-" for l in dif)
    return [criar("estrutura-mudou", REVER, nivel="3. Estrutura aprovada", n=n,
                  exemplo=f"Aprovada em {ref['data']} por {ref['aprovado_por']}. "
                          f"{n} linhas diferentes; ver o detalhe do documento.")], dif
