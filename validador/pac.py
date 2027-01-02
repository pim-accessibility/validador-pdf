"""Junta ao relatório os relatórios WCAG exportados do PAC (separador WCAG, «PDF report»)."""
import csv
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pdfplumber
import pikepdf

from . import isolar
from .regras import FALHA, Problema

NIVEL = "4. PAC"
PONTOS = {
    "1.1": ("Alternativas em texto", "Quem não vê a imagem pode não receber a informação."),
    "1.2": ("Áudio e vídeo", "Quem não ouve ou não vê pode não receber a informação."),
    "1.3": ("Etiquetas, estrutura e ordem", "O leitor de ecrã pode não ler parte do conteúdo ou perder a estrutura."),
    "1.4": ("Contraste e apresentação", "Quem vê mal pode não conseguir ler o texto."),
    "2.1": ("Uso com teclado", "Quem não usa rato pode não conseguir usar o documento."),
    "2.2": ("Tempo suficiente", "Quem precisa de mais tempo pode não conseguir ler ou responder."),
    "2.3": ("Conteúdo que pisca", "Pode provocar convulsões."),
    "2.4": ("Navegação, títulos e ligações", "Quem usa leitor de ecrã pode não conseguir orientar-se no documento."),
    "2.5": ("Formas de interação", "Quem tem dificuldades de movimento pode não conseguir usar o documento."),
    "3.1": ("Idioma", "O leitor de ecrã pode ler com a pronúncia errada."),
    "3.2": ("Comportamento previsível", "O documento pode mudar sem a pessoa esperar."),
    "3.3": ("Ajuda no preenchimento", "A pessoa pode não perceber como preencher ou corrigir um campo."),
    "4.1": ("Compatibilidade com tecnologias de apoio", "O leitor de ecrã pode não identificar elementos."),
}
LINHA = re.compile(r"^(\d\.\d)\s.*?(-|\d+) (-|\d+) (-|\d+)$", re.M)


def ler_relatorio(caminho):
    """Relatório do PAC -> identificação do PDF, versão e {ponto: (passou, avisos, falhas)}. ValueError se não for um relatório completo."""
    with pdfplumber.open(caminho) as pdf:
        t = pdf.pages[0].extract_text() or "" if pdf.pages else ""
        if "PAC Test Report" not in t:
            raise ValueError("não é um relatório do PAC")
        t = "\n".join([t] + [p.extract_text() or "" for p in pdf.pages[1:]])
    titulo = re.search(r"^Title\n(.*?)\n?^Filename$", t, re.M | re.S)
    nome = re.search(r"^Filename\n(.+?)\nLanguage Tags Pages Size$", t, re.M | re.S)
    dados = re.search(r"^Language Tags Pages Size\n(.+) ([\d.,]+|\(no tags\)) (\d+) ([\d.,]+) ([KMG]?B)$", t, re.M)
    resultado = re.search(r"^RESULT\n(.+?)\nDate/Time", t, re.M | re.S)
    versao = re.search(r"^Version: ?(\S+)", t, re.M)
    n = lambda x: 0 if x == "-" else int(x)
    pontos = {c: (n(a), n(b), n(d)) for c, a, b, d in LINHA.findall(t)}
    if not (titulo and nome and dados and resultado) or set(pontos) != set(PONTOS):
        raise ValueError("não é um relatório WCAG completo do PAC")
    if "is not WCAG" in " ".join(resultado[1].split()) and not any(f for _, _, f in pontos.values()):
        raise ValueError("o relatório diz que o documento não cumpre, mas não indica nenhuma falha")
    return {"ficheiro": Path(caminho), "nome": nome[1].split("\n"), "titulo": titulo[1], "idioma": dados[1], "etiquetado": dados[2] != "(no tags)",
            "paginas": int(dados[3]), "tamanho": (dados[4].replace(",", "."), "KMG".find(dados[5][0]) + 1), "resultado": " ".join(resultado[1].split()),
             "versao": versao[1] if versao else "", "pontos": pontos}


def identidade(caminho):
    """O que o relatório do PAC também diz sobre o PDF."""
    with pikepdf.open(caminho) as pdf:
        with pdf.open_metadata(update_docinfo=False) as m:
            xmp = m.get("dc:title") or ""
        raiz = pdf.Root.get("/StructTreeRoot")
        return {"titulos": [str(pdf.docinfo.get("/Title", "")), str(xmp)], "etiquetado": raiz is not None and raiz.get("/K") is not None, "idioma": str(pdf.Root.get("/Lang", "")), "paginas": len(pdf.pages),
                "bytes": Path(caminho).stat().st_size}


def _e_deste(rel, pdf):
    """O PAC parte os nomes compridos em linhas ou corta-os a meio com «...». Um nome cortado só serve se o ficheiro
    do relatório mantiver o nome que o PAC propõe, que tem o nome completo."""
    if any(junta.join(x.strip() for x in rel["nome"]) == pdf.name for junta in ("", " ")):
        return True
    return "..." in "".join(rel["nome"]) and rel["ficheiro"].stem == f"{pdf.stem}_PAC_WCAG_Report"


def _diferencas(rel, quem):
    """Dois documentos podem ter o mesmo nome: confirma páginas, tamanho, título e idioma."""
    junto = lambda x: "" if re.fullmatch(r"\(no [a-z ]+\)", x.strip()) else "".join(x.split()).lower()  # o PAC escreve «(no language)»
    valor, k = rel["tamanho"]
    margem = 10 ** -len(valor.partition(".")[2])  # o PAC corta as casas decimais
    dif = []
    if rel["paginas"] != quem["paginas"]:
        dif.append("páginas")
    if all(abs(quem["bytes"] / b ** k - float(valor)) >= margem for b in ([1024] if k < 2 else [1024, 1000])):
        dif.append("tamanho")
    if "..." not in rel["titulo"] and junto(rel["titulo"]) not in [junto(x) for x in quem["titulos"]]:
        dif.append("título")
    if junto(rel["idioma"]) != junto(quem["idioma"]):
        dif.append("idioma")
    if rel["etiquetado"] != quem["etiquetado"]:
        dif.append("etiquetas")
    return dif


def juntar(pasta, lista, leitor):
    """Devolve ({pdf: relatório}, {pdf: motivo de faltar}, [avisos]). Na dúvida sobre a que PDF pertence, não usa o relatório."""
    lidos, avisos, usados = [], [], set()
    ficheiros = sorted(p for p in Path(pasta).rglob("*") if p.suffix.lower() == ".pdf")
    if not ficheiros:
        avisos.append(f"Não há relatórios do PAC em {pasta}.")
    for f in ficheiros:
        try:
            lidos.append(leitor.correr(ler_relatorio, f))
        except Exception as ex:
            avisos.append(f"Não foi possível usar {f.name} como relatório do PAC: {ex}")
    res, faltas = {}, {}
    for pdf in lista:
        meus = [r for r in lidos if _e_deste(r, pdf)]
        usados |= {r["ficheiro"] for r in meus}
        iguais = [p for p in lista if any(_e_deste(r, p) for r in meus)]
        if not meus:
            faltas[pdf] = "Não há relatório do PAC deste documento."
        elif len(meus) > 1 or len(iguais) > 1:
            faltas[pdf] = "Há mais do que um relatório do PAC ou mais do que um documento com este nome: nenhum foi usado."
        elif meus[0]["ficheiro"].stat().st_mtime < pdf.stat().st_mtime:
            faltas[pdf] = "O relatório do PAC é mais antigo do que o documento: repetir no PAC."
        else:
            try:
                dif = _diferencas(meus[0], leitor.correr(identidade, pdf))
            except Exception as ex:
                faltas[pdf] = f"Não foi possível confirmar que o relatório do PAC é deste documento: {ex}"
                continue
            if dif:
                faltas[pdf] = f"O relatório do PAC parece ser de outro documento com o mesmo nome. Diferente: {', '.join(dif)}."
            else:
                res[pdf] = meus[0]
    avisos += [f"O relatório do PAC {r['ficheiro'].name} não corresponde a nenhum documento validado." for r in lidos if r["ficheiro"] not in usados]
    return res, faltas, avisos


def problemas(rel):
    """Só as falhas contam como problema. Os avisos do PAC aparecem no detalhe: ele dá pelo menos um até em documentos corretos."""
    return [Problema(f"pac-{c}", FALHA, f"O PAC encontrou falhas: {PONTOS[c][0].lower()}", f"WCAG 2.2, diretriz {c}", PONTOS[c][1], NIVEL, ocorrencias=f)
            for c, (_, _, f) in rel["pontos"].items() if f]


def resumo(rel):
    a, f = (sum(v[i] for v in rel["pontos"].values()) for i in (1, 2))
    return "Sem falhas, " + _avisos(a) if not f else f"{f} {'falha' if f == 1 else 'falhas'}, {_avisos(a)}"


def _avisos(n):
    return "sem avisos" if not n else f"{n} {'aviso' if n == 1 else 'avisos'}"


# --- Correr o PAC neste computador (só Windows) ---------------------------------------

MACRO = Path(__file__).resolve().parent.parent / "terceiros" / "pac-checks" / "tools" / "pac-macro.ps1"


def instalado():
    f = Path(os.environ.get("LOCALAPPDATA", "")) / "PAC" / "PAC.exe"
    return f if os.name == "nt" and f.is_file() else None


def _escala():
    """Ampliação do ecrã principal, em percentagem. O controlo do PAC clica em posições medidas a 100 %."""
    import ctypes
    u, g = ctypes.windll.user32, ctypes.windll.gdi32
    u.GetDC.restype = ctypes.c_void_p
    dc = ctypes.c_void_p(u.GetDC(None))
    try:
        real, vista = g.GetDeviceCaps(dc, 118), g.GetDeviceCaps(dc, 8)  # DESKTOPHORZRES, HORZRES
        return round(100 * max(real / vista if vista else 1, g.GetDeviceCaps(dc, 88) / 96))  # LOGPIXELSX
    finally:
        u.ReleaseDC(None, dc)


def impedimento():
    """Porque não se pode correr o PAC sozinho neste computador, ou None."""
    if os.name != "nt":
        return "o PAC só existe para Windows"
    if not instalado():
        return "o PAC não está instalado. Abrir o instalar.bat e aceitar a licença"
    if (e := _escala()) != 100:
        return f"o ecrã está ampliado a {e} % e o controlo do PAC só funciona a 100 %. Mudar a escala nas definições de ecrã do Windows, ou exportar os relatórios à mão no PAC"
    r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq PAC.exe", "/NH"], capture_output=True, text=True, errors="replace")
    if "pac.exe" in r.stdout.lower():
        return "o PAC já está aberto. Fechar o PAC e repetir"
    return None


def correr(lista, destino, limite, leitor):
    """Abre o PAC e exporta um relatório por PDF para «destino». Devolve o mesmo que juntar()."""
    if m := impedimento():
        return {}, {p: f"O PAC não foi executado: {m}." for p in lista}, []
    destino = Path(destino)
    destino.mkdir(parents=True)
    copias, faltas, avisos = {}, {}, []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        for i, p in enumerate(lista, 1):  # nomes curtos e únicos
            try:
                shutil.copyfile(p, c := Path(t) / f"doc-{i:03}.pdf")
                copias[p] = c
            except OSError as ex:
                faltas[p] = f"Não foi possível dar este documento ao PAC: {ex}"
        cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-STA", "-File", str(MACRO), "-Mode", "check", "-InputDir", t,
               "-OutDir", str(destino), "-CheckTimeoutSec", str(limite), "-Pessoal"]
        geral = "O PAC não conseguiu analisar este documento."
        try:
            if copias:
                isolar.executar(cmd, 240 + (limite + 240) * len(copias))
        except subprocess.TimeoutExpired:
            geral = "O PAC demorou demasiado e foi interrompido."
        except OSError as ex:
            geral = f"O PAC não foi executado: {ex}"
        res, mais = recolher(copias, destino, leitor, geral)
    if Path(t).exists():
        avisos.append(f"Ficaram cópias dos PDF em {t}, porque outro programa as tem abertas. Fechar o PAC e apagar essa pasta.")
    return res, faltas | mais, avisos


def recolher(copias, destino, leitor, geral):
    """Só aceita o relatório se o controlo do PAC disser que correu bem e que o PAC completou todas as verificações."""
    try:
        with open(destino / "status.csv", newline="", encoding="mbcs" if os.name == "nt" else "utf-8", errors="replace") as f:
            estado = {x["file"]: x for x in csv.DictReader(f)}
    except OSError:
        estado = {}
    res, faltas = {}, {}
    for p, c in copias.items():
        e = estado.get(c.name)
        if not e or e["status"] != "ok":
            faltas[p] = geral + (f" Mensagem: {e['detail']}" if e and e["detail"] else "")
        elif e["pac_check_errors"] != "0":
            faltas[p] = "O PAC avisou que não completou todas as verificações. Abrir o documento no PAC."
        else:
            try:
                r = leitor.correr(ler_relatorio, destino / f"{c.stem}_PAC_WCAG_Report.pdf")
                if "".join(r["nome"]) != c.name:
                    raise ValueError("o relatório é de outro documento")
                res[p] = r
            except Exception as ex:
                faltas[p] = f"Não foi possível ler o relatório do PAC: {ex}"
    return res, faltas
