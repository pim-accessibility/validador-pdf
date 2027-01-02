"""Linha de comandos: python -m validador validar|aprovar"""
import argparse
import json
import os
import signal
import sys
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from . import __version__, comparar, isolar, pac, regras, relatorio, verapdf

DESFAZER = "Deixar só a que vale na pasta das aprovações e mover as outras para fora."


def pdfs_de(entradas):
    """PDF a validar e a pasta a que os nomes se referem. Com várias entradas, é a pasta comum a todas."""
    if len(entradas) > 1:
        partes = [pdfs_de([e]) for e in entradas]
        lista = sorted({os.path.abspath(p): p for l, _ in partes for p in l}.items())
        if not lista:
            return [], Path(".")
        try:
            return [Path(p) for p, _ in lista], Path(os.path.commonpath([os.path.dirname(p) for p, _ in lista]))
        except ValueError:
            raise SystemExit("Os PDF estão em discos diferentes: validar um disco de cada vez.") from None
    entrada = Path(entradas[0])
    if entrada.is_file():
        return [entrada], entrada.parent
    return sorted(p for p in entrada.rglob("*") if p.suffix.lower() == ".pdf"), entrada


def validar(a):
    with isolar.Leitor(a.limite) as leitor:
        return _validar(a, leitor)


def _validar(a, leitor):
    lista, base = pdfs_de(a.entrada)
    if not lista:
        print(f"Não há PDF em {', '.join(a.entrada)}.")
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
            vera, versao, brutos = verapdf.correr(lista, base, a.norma, comando, a.limite)
            for i, bruto in enumerate(brutos, 1):
                (saida / ("verapdf.xml" if len(brutos) == 1 else f"verapdf-{i:03}.xml")).write_bytes(bruto)
        except (RuntimeError, OSError, ValueError) as ex:
            erro = f"O veraPDF deu erro: {ex}"

    # Calculadas uma só vez: um PDF exportado de novo a meio da execução continua a ser o mesmo.
    chaves = {pdf: comparar.deste(a.aprovadas, pdf) for pdf in lista}
    aprovacoes, ilegiveis, duplicadas = comparar.indice(a.aprovadas)
    avisos = [f"Não foi possível ler a estrutura aprovada {f}: {ex}" for f, ex, _ in ilegiveis]
    avisos += [f"Há mais do que uma aprovação do mesmo PDF e nenhuma foi usada: {', '.join(map(str, fs))}. {DESFAZER}" for fs in duplicadas.values()]
    usar_pac = bool(a.pac or a.correr_pac)
    do_pac, sem_pac, avisos_pac = (pac.juntar(a.pac, lista, leitor) if a.pac else pac.correr(lista, saida / "pac", a.limite, leitor) if a.correr_pac else ({}, {}, []))
    avisos += avisos_pac
    docs = []
    for pdf in lista:
        nome = pdf.relative_to(base).as_posix()
        d = {"nome": nome, "doc": None, "problemas": [], "dif": [], "faltas": [], "aprovacao_de": None, "verapdf": "Não executado", "estrutura": "Não existe",
             "pac": None}
        docs.append(d)
        if pdf in vera:
            ok, ps = vera[pdf]
            d["verapdf"] = {True: "Cumpre", False: "Não cumpre", None: "Não analisado"}[ok]
            d["problemas"] += ps
            if ok is None:
                d["faltas"].append("O veraPDF não analisou este documento.")
        else:
            d["faltas"].append("O veraPDF não foi executado.")
        if pdf in do_pac:
            d["pac"] = do_pac[pdf]
            d["problemas"] += pac.problemas(do_pac[pdf])
        elif usar_pac:
            d["faltas"].append(sem_pac[pdf])
        try:
            d["doc"] = doc = leitor.ler(pdf)
        except TimeoutError as ex:
            d["erro"] = str(ex)
            d["faltas"].append(f"{ex} As regras próprias e a estrutura aprovada não foram verificadas.")
            continue
        except Exception as ex:  # um PDF estragado não pode parar os outros
            d["erro"] = f"{type(ex).__name__}: {ex}"
            d["problemas"].append(regras.Problema("ilegivel", regras.FALHA, "Não foi possível abrir o ficheiro", "Não aplicável",
                                                  "O documento não foi testado.", "2. Regras próprias", exemplo=d["erro"]))
            continue
        try:
            d["problemas"] += regras.avaliar(doc, a.idioma)
        except Exception as ex:
            d["faltas"].append(f"As regras próprias deram erro: {type(ex).__name__}: {ex}")
        chave = chaves[pdf]
        aprovacao = comparar.ficheiro(a.aprovadas, pdf, base, aprovacoes, chave)
        try:
            if chave not in aprovacoes and (fs := comparar.repetidas(a.aprovadas, pdf, base, duplicadas, chave)):
                d["estrutura"] = "Duplicada"
                d["faltas"].append(f"Não foi comparado com a estrutura aprovada, porque há mais do que uma: {', '.join(map(str, fs))}.")
                continue
            c = comparar.comparar(doc, aprovacao, a.aprovadas)
        except Exception as ex:  # uma aprovação estragada não pode parar os outros
            c = None
            d["estrutura"] = "Ilegível"
            d["faltas"].append(f"A comparação com a estrutura aprovada ({aprovacao.name}) deu erro: {type(ex).__name__}: {ex}")
        if c is not None:
            d["problemas"] += c[0]
            d["dif"] = c[1]
            d["estrutura"] = "Diferente" if c[1] else "Igual"
            d["aprovacao_de"] = comparar.outro_ficheiro(aprovacao, a.aprovadas, pdf)
            if d["aprovacao_de"]:
                d["estrutura"] += f" (aprovação de {comparar.DESCONHECIDA if d['aprovacao_de'] == comparar.DESCONHECIDA else 'outro ficheiro'})"
        if (c is None or d["aprovacao_de"]) and d["estrutura"] != "Ilegível" and (f := comparar.ilegivel_deste(pdf, ilegiveis)):
            d["estrutura"] = "Ilegível"
            d["faltas"].append(f"A estrutura aprovada deste documento pode estar em {f.name}, que não se consegue ler.")

    resultados = [relatorio.resultado(d["problemas"], d["faltas"]) for d in docs]
    por_analisar = sum(d["verapdf"] == "Não analisado" for d in docs)
    if por_analisar:
        avisos.append(f"O veraPDF não analisou {relatorio.plural(por_analisar, 'documento', 'documentos')}. Ver a coluna veraPDF.")
    info = {"avisos": avisos, "data": agora.strftime("%d/%m/%Y, %H:%M"), "versao": __version__, "verapdf_versao": versao, "verapdf_erro": erro,
            "pac": usar_pac,
            "norma": {"ua1": "PDF/UA-1", "ua2": "PDF/UA-2"}[a.norma], "idioma": a.idioma}
    (saida / "relatorio.html").write_text(relatorio.gerar(docs, perfil, info), encoding="utf-8")
    (saida / "resultados.json").write_text(json.dumps(
        {**info, "documentos": [{"nome": d["nome"], "resultado": r, "verapdf": d["verapdf"], "estrutura": d["estrutura"],
                                 "aprovacao_de": d["aprovacao_de"], "faltas": d["faltas"], "pac": resumo_pac(d["pac"]), "problemas": [asdict(p) for p in d["problemas"]]} for d, r in zip(docs, resultados)]},
        ensure_ascii=False, indent=1), encoding="utf-8")

    for d, r in zip(docs, resultados):
        print(f"{r:24} {d['nome']}")
    if erro:
        print(f"\nAVISO: nível 1 não executado. {erro}")
    if a.bloquear_mudancas and (n := sum(d["estrutura"] == "Não existe" for d in docs)):
        avisos = avisos + [f"{n} de {len(docs)} PDF sem estrutura aprovada: nesses, --bloquear-mudancas não verifica nada."]
    for x in avisos:
        print(f"\nAVISO: {x}")
    print(f"\nRelatório: {(saida / 'relatorio.html').resolve()}")
    if a.abrir:
        import webbrowser
        webbrowser.open((saida / "relatorio.html").resolve().as_uri())
    if not (a.falhar or a.bloquear_mudancas):
        return 0
    if regras.FALHA in resultados:
        return 1
    # Dispensar o veraPDF com --sem-verapdf é uma escolha, não um erro.
    faltas = [f for d in docs for f in d["faltas"] if not (a.sem_verapdf and f == "O veraPDF não foi executado.")]
    if faltas:
        return 3
    return 4 if a.bloquear_mudancas and any(d["dif"] for d in docs) else 0


def resumo_pac(r):
    return None if r is None else {"versao": r["versao"], "resumo": pac.resumo(r), "pontos": r["pontos"]}


def aprovar(a):
    with isolar.Leitor(a.limite) as leitor:
        return _aprovar(a, leitor)


def _aprovar(a, leitor):
    lista, base = pdfs_de(a.entrada)
    if not lista:
        print(f"Não há PDF em {', '.join(a.entrada)}.")
        return 2
    chaves = {pdf: comparar.deste(a.aprovadas, pdf) for pdf in lista}
    aprovacoes, ilegiveis, duplicadas = comparar.indice(a.aprovadas)
    for f, ex, _ in ilegiveis:
        print(f"AVISO: não foi possível ler a estrutura aprovada {f}: {ex}")

    # Primeiro lê tudo; só depois grava. A aprovação de um PDF que falhou não pode ser ocupada por outro.
    prontos, protegidas, falhou = [], [], False
    for pdf in lista:
        nome, chave = pdf.relative_to(base).as_posix(), chaves[pdf]
        motivo, fs = None, []
        try:
            doc = leitor.ler(pdf)
            if doc.etiquetado:
                dados = comparar.conteudo(doc, a.por, a.aprovadas)
            else:
                motivo = "sem etiquetas"
            fs = comparar.repetidas(a.aprovadas, pdf, base, duplicadas, chave)
        except Exception as ex:  # um PDF estragado não pode parar os outros
            motivo = f"{type(ex).__name__}: {ex}"
        if not motivo and fs and (chave in duplicadas or a.substituir):
            motivo = f"há mais do que uma aprovação do mesmo PDF: {', '.join(map(str, fs))}. {DESFAZER}"
        if motivo:
            print(f"Não aprovado: {nome}. Motivo: {motivo}")
            falhou = True
            protegidas += [aprovacoes[chave]] if chave in aprovacoes else []
        else:
            prontos.append((pdf, nome, chave, dados))

    for pdf, nome, chave, dados in prontos:
        propria = aprovacoes.get(chave)
        destino, outro, anteriores = propria, None, []
        try:
            destino, existente = comparar.onde_guardar(a.aprovadas, pdf, base, aprovacoes, chave, a.substituir, protegidas)
            outro = existente and comparar.outro_ficheiro(existente, a.aprovadas, pdf)
            anteriores.append(comparar.guardar(destino, dados))
            protegidas.append(destino)
            if propria and not comparar.mesmo(propria, destino):
                anteriores.append(comparar.arquivar(propria))  # este PDF passou para «destino»
        except OSError as ex:
            print(f"Não aprovado, ou aprovado só em parte: {nome}. Motivo: {ex}")
            falhou = True
            protegidas += [f for f in (propria, destino) if f]
            for f in filter(None, anteriores):
                print(f"  A versão anterior de {destino.name} ({outro or nome}) ficou guardada em {f}")
            continue
        aprovacoes = {o: f for o, f in aprovacoes.items() if o != chave and not comparar.mesmo(f, destino)} | {chave: destino}
        print(f"Estrutura guardada: {nome}")
        if existente and destino == existente:
            print(f"  Substituiu a aprovação com o mesmo nome ({outro}).")
        elif existente:
            print(f"  Já havia uma aprovação com o mesmo nome ({outro}). Ficaram as duas; esta está em {destino.name}. "
                  "Se for uma nova versão do mesmo documento, repetir com --substituir.")
        for f in filter(None, anteriores):
            print(f"  A versão anterior ficou guardada em {f}")
    return 1 if falhou else 0


def janela(a):
    import os
    import subprocess
    cmd = verapdf.procurar()
    gui = Path(cmd).with_name("verapdf-gui.bat" if os.name == "nt" else "verapdf-gui") if cmd else None
    if not gui or not gui.is_file():
        print("O veraPDF não está instalado.")
        return 1
    return subprocess.run([str(gui)], env=verapdf.ambiente()).returncode


def segundos(x):
    n = int(x)
    if n < 1:
        raise argparse.ArgumentTypeError("tem de ser 1 ou mais")
    return n


def main(argv=None):
    # Um pedido para terminar também fecha o veraPDF, o contentor e a leitura.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    for s in (sys.stdout, sys.stderr):  # acentos na consola do Windows
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(prog="validador", description="Testes automáticos de acessibilidade de PDF.")
    sub = ap.add_subparsers(dest="acao", required=True)
    v = sub.add_parser("validar", help="analisa PDF e gera o relatório")
    v.add_argument("entrada", nargs="+", help="ficheiros PDF ou pastas")
    v.add_argument("--perfil", default="generico", choices=sorted(p.stem for p in relatorio.PERFIS.glob("*.json")))
    v.add_argument("--idioma", default="pt-PT", help="idioma esperado (predefinição: pt-PT)")
    v.add_argument("--norma", default="ua1", choices=["ua1", "ua2"])
    v.add_argument("--aprovadas", default="estruturas-aprovadas")
    v.add_argument("--relatorios", default="relatorios")
    v.add_argument("--docker", action="store_true", help="corre o veraPDF com Docker")
    v.add_argument("--sem-verapdf", action="store_true")
    v.add_argument("--falhar", action="store_true", help="termina com código 1 se houver falhas, ou 3 se faltarem verificações")
    v.add_argument("--bloquear-mudancas", action="store_true", help="como --falhar, e termina com código 4 se a estrutura for diferente da aprovada")
    x = v.add_mutually_exclusive_group()
    x.add_argument("--pac", metavar="PASTA", help="junta os relatórios WCAG exportados do PAC para esta pasta")
    x.add_argument("--correr-pac", action="store_true", help="experimental, só Windows: abre o PAC e exporta os relatórios. Não mexer no rato nem no teclado")
    v.add_argument("--abrir", action="store_true", help="abre o relatório no browser")
    v.set_defaults(f=validar)
    j = sub.add_parser("janela-verapdf", help="abre a janela do veraPDF")
    j.set_defaults(f=janela)
    p = sub.add_parser("aprovar", help="guarda a estrutura revista por uma pessoa")
    p.add_argument("entrada", nargs="+", help="ficheiros PDF ou pastas")
    p.add_argument("--por", required=True, help="nome de quem reviu")
    p.add_argument("--aprovadas", default="estruturas-aprovadas")
    p.add_argument("--substituir", action="store_true", help="substitui a aprovação de outro ficheiro com o mesmo nome")
    p.set_defaults(f=aprovar)
    for q in (v, p):
        q.add_argument("--limite", type=segundos, default=isolar.LIMITE, help=f"segundos por PDF em cada verificação (predefinição: {isolar.LIMITE})")
    a = ap.parse_args(argv)
    return a.f(a)


if __name__ == "__main__":
    sys.exit(main())
