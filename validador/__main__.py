"""Linha de comandos: python -m validador validar|aprovar"""
import argparse
import json
import sys
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from . import __version__, comparar, regras, relatorio, verapdf
from .estrutura import ler


def pdfs_de(entrada):
    entrada = Path(entrada)
    if entrada.is_file():
        return [entrada], entrada.parent
    return sorted(p for p in entrada.rglob("*") if p.suffix.lower() == ".pdf"), entrada


def validar(a):
    lista, base = pdfs_de(a.entrada)
    if not lista:
        print(f"Não há PDF em {a.entrada}.")
        return 2
    perfil = relatorio.carregar_perfil(a.perfil)
    agora = datetime.now()
    saida = Path(a.relatorios) / agora.strftime("%Y-%m-%d_%H%M%S")
    saida.mkdir(parents=True, exist_ok=True)

    vera, versao, erro = {}, "", ""
    comando = None if a.sem_verapdf else ("docker" if a.docker else verapdf.procurar())
    if a.sem_verapdf:
        erro = "Foi pedido para não o usar."
    elif not comando:
        erro = "O veraPDF não foi encontrado neste computador. Abrir o instalador outra vez: instalar.bat no Windows, instalar-mac.command no Mac."
    else:
        try:
            vera, versao, bruto = verapdf.correr(lista, base, a.norma, comando)
            (saida / "verapdf.xml").write_bytes(bruto)
        except (RuntimeError, OSError) as ex:
            erro = f"O veraPDF deu erro: {ex}"

    docs = []
    for pdf in lista:
        nome = pdf.relative_to(base).as_posix()
        d = {"nome": nome, "doc": None, "problemas": [], "dif": [], "verapdf": "Não executado", "estrutura": "Não existe"}
        docs.append(d)
        if pdf in vera:
            ok, ps = vera[pdf]
            d["verapdf"] = {True: "Cumpre", False: "Não cumpre", None: "Não analisado"}[ok]
            d["problemas"] += ps
        try:
            d["doc"] = doc = ler(pdf)
        except Exception as ex:  # um PDF estragado não pode parar os outros
            d["erro"] = f"{type(ex).__name__}: {ex}"
            d["problemas"].append(regras.Problema("ilegivel", regras.FALHA, "Não foi possível abrir o ficheiro", "Não aplicável",
                                                  "O documento não foi testado.", "2. Regras próprias", exemplo=d["erro"]))
            continue
        d["problemas"] += regras.avaliar(doc, a.idioma)
        c = comparar.comparar(doc, comparar.ficheiro(a.aprovadas, pdf, base))
        if c is not None:
            d["problemas"] += c[0]
            d["dif"] = c[1]
            d["estrutura"] = "Diferente" if c[1] else "Igual"

    info = {"data": agora.strftime("%d/%m/%Y, %H:%M"), "versao": __version__, "verapdf_versao": versao, "verapdf_erro": erro,
            "norma": {"ua1": "PDF/UA-1", "ua2": "PDF/UA-2"}[a.norma], "idioma": a.idioma}
    (saida / "relatorio.html").write_text(relatorio.gerar(docs, perfil, info), encoding="utf-8")
    (saida / "resultados.json").write_text(json.dumps(
        {**info, "documentos": [{"nome": d["nome"], "resultado": relatorio.resultado(d["problemas"]), "verapdf": d["verapdf"],
                                 "estrutura": d["estrutura"], "problemas": [asdict(p) for p in d["problemas"]]} for d in docs]},
        ensure_ascii=False, indent=1), encoding="utf-8")

    for d in docs:
        print(f"{relatorio.resultado(d['problemas']):24} {d['nome']}")
    if erro:
        print(f"\nAVISO: nível 1 não executado. {erro}")
    print(f"\nRelatório: {(saida / 'relatorio.html').resolve()}")
    if a.abrir:
        import webbrowser
        webbrowser.open((saida / "relatorio.html").resolve().as_uri())
    return 1 if a.falhar and any(relatorio.resultado(d["problemas"]) == regras.FALHA for d in docs) else 0


def aprovar(a):
    lista, base = pdfs_de(a.entrada)
    if not lista:
        print(f"Não há PDF em {a.entrada}.")
        return 2
    for pdf in lista:
        doc = ler(pdf)
        if not doc.etiquetado:
            print(f"Não aprovado, sem etiquetas: {pdf.name}")
            continue
        comparar.aprovar(doc, comparar.ficheiro(a.aprovadas, pdf, base), a.por)
        print(f"Estrutura guardada: {pdf.name}")
    return 0


def janela(a):
    import os
    import subprocess
    cmd = verapdf.procurar()
    gui = Path(cmd).with_name("verapdf-gui.bat" if os.name == "nt" else "verapdf-gui") if cmd else None
    if not gui or not gui.is_file():
        print("O veraPDF não está instalado.")
        return 1
    return subprocess.run([str(gui)], env=verapdf.ambiente()).returncode


def main(argv=None):
    for s in (sys.stdout, sys.stderr):  # acentos na consola do Windows
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(prog="validador", description="Testes automáticos de acessibilidade de PDF.")
    sub = ap.add_subparsers(dest="acao", required=True)
    v = sub.add_parser("validar", help="analisa PDF e gera o relatório")
    v.add_argument("entrada", help="ficheiro PDF ou pasta")
    v.add_argument("--perfil", default="generico", choices=sorted(p.stem for p in relatorio.PERFIS.glob("*.json")))
    v.add_argument("--idioma", default="pt-PT", help="idioma esperado (predefinição: pt-PT)")
    v.add_argument("--norma", default="ua1", choices=["ua1", "ua2"])
    v.add_argument("--aprovadas", default="estruturas-aprovadas")
    v.add_argument("--relatorios", default="relatorios")
    v.add_argument("--docker", action="store_true", help="corre o veraPDF com Docker")
    v.add_argument("--sem-verapdf", action="store_true")
    v.add_argument("--falhar", action="store_true", help="termina com código 1 se houver falhas")
    v.add_argument("--abrir", action="store_true", help="abre o relatório no browser")
    v.set_defaults(f=validar)
    j = sub.add_parser("janela-verapdf", help="abre a janela do veraPDF")
    j.set_defaults(f=janela)
    p = sub.add_parser("aprovar", help="guarda a estrutura revista por uma pessoa")
    p.add_argument("entrada")
    p.add_argument("--por", required=True, help="nome de quem reviu")
    p.add_argument("--aprovadas", default="estruturas-aprovadas")
    p.set_defaults(f=aprovar)
    a = ap.parse_args(argv)
    return a.f(a)


if __name__ == "__main__":
    sys.exit(main())
