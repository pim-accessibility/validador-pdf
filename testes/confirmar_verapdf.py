"""Confirma, no GitHub, que o veraPDF foi mesmo executado em todos os exemplos."""
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
d = json.loads(next(Path(sys.argv[1]).rglob("resultados.json")).read_text(encoding="utf-8"))
for x in d["documentos"]:
    print(x["nome"], "|", x["verapdf"], "|", [(p["criterio"], p["original"][:110]) for p in x["problemas"] if p["original"]])
assert not d["verapdf_erro"], d["verapdf_erro"]
assert all(x["verapdf"] in ("Cumpre", "Não cumpre") for x in d["documentos"]), "Há PDF não analisados pelo veraPDF"
assert next(x for x in d["documentos"] if "sem-etiquetas" in x["nome"])["verapdf"] == "Não cumpre"
