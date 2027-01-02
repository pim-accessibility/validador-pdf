"""Confirma, no GitHub, que o PAC foi mesmo executado pelo validador em todos os PDF."""
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
d = json.loads(next(Path(sys.argv[1]).rglob("resultados.json")).read_text(encoding="utf-8"))
for x in d["documentos"]:
    print(x["nome"], "|", x["pac"] and x["pac"]["resumo"], "|", x["faltas"])
assert d["documentos"] and all(x["pac"] for x in d["documentos"]), "Há PDF sem resultado do PAC"
for x in d["documentos"]:
    if "sem-etiquetas" in x["nome"] or "imagem-sem-alternativa" in x["nome"]:
        assert any(p["regra"].startswith("pac-") for p in x["problemas"]), x["nome"]
