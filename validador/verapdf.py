"""Nível 1: corre o veraPDF e lê o relatório XML."""
import os
import shutil
import subprocess
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path, PurePosixPath

from . import isolar
from .regras import FALHA, Problema

# Tema por cláusula da PDF/UA-1. A mensagem original fica sempre no relatório.
TEMAS = [
    ("7.21", "tipos-letra", "Problema com os tipos de letra", "O texto pode ser lido com caracteres trocados."),
    ("7.18", "anotacoes", "Problema em ligações, formulários ou anotações",
     "Quem usa teclado ou leitor de ecrã pode não conseguir usar a ligação ou o campo."),
    ("7.5", "tabelas", "Problema na estrutura de uma tabela",
     "O leitor de ecrã pode associar mal os valores aos cabeçalhos."),
    ("7.4", "titulos", "Problema na hierarquia de títulos", "A navegação por títulos fica confusa."),
    ("7.3", "imagens", "Problema numa imagem", "Quem não vê a imagem pode não receber a informação."),
    ("7.2", "texto", "Problema no idioma, nas listas ou nas tabelas",
     "O leitor de ecrã pode ler mal o texto ou perder a estrutura."),
    ("7.1", "etiquetas", "Problema nas etiquetas ou nos metadados",
     "Parte do conteúdo pode não ser lida ou ser mal identificada."),
    ("6", "etiquetas", "O ficheiro não está marcado como PDF etiquetado",
     "O leitor de ecrã pode ignorar a estrutura do documento."),
    ("5", "identificacao", "O ficheiro não declara corretamente a norma PDF/UA",
     "Sem efeito direto na leitura, mas impede a conformidade."),
]


FERRAMENTAS = Path(__file__).resolve().parent.parent / "ferramentas"


def instalado_aqui():
    f = FERRAMENTAS / "verapdf" / ("verapdf.bat" if os.name == "nt" else "verapdf")
    return str(f) if f.is_file() else None


def java_local():
    """Pasta do Java instalado por instalar_ferramentas.py (no Mac fica em Contents/Home)."""
    for p in (FERRAMENTAS / "java" / "Contents" / "Home", FERRAMENTAS / "java"):
        if (p / "bin").is_dir():
            return p
    return None


def ambiente():
    amb = dict(os.environ)
    if j := java_local():
        amb["JAVA_HOME"] = str(j)
        amb["PATH"] = str(j / "bin") + os.pathsep + amb.get("PATH", "")
    return amb


def procurar():
    """Procura o veraPDF: variável VERAPDF, pasta «ferramentas», PATH e pastas habituais."""
    if v := os.environ.get("VERAPDF") or instalado_aqui():
        return v
    for nome in ("verapdf", "verapdf.bat"):
        if c := shutil.which(nome):
            return c
    casa = Path.home()
    for pasta in (casa / "verapdf", casa / "veraPDF", Path("C:/verapdf"), Path("C:/Program Files/veraPDF")):
        for nome in (("verapdf.bat",) if os.name == "nt" else ("verapdf",)):
            if (pasta / nome).is_file():
                return str(pasta / nome)
    return None


def tema(clausula):
    for prefixo, *resto in TEMAS:
        if clausula == prefixo or clausula.startswith(prefixo + "."):
            return resto
    return ["outro", "Outra regra da PDF/UA", "Ver a mensagem original."]


def ler_relatorio(xml, norma="ua1"):
    """XML -> {caminho: (conforme, [Problema])}. conforme=None se o ficheiro não foi analisado."""
    nome = {"ua1": "PDF/UA-1", "ua2": "PDF/UA-2"}[norma]
    saida = {}
    raiz = ET.fromstring(xml)
    for job in raiz.iter("job"):
        caminho = job.findtext("item/name", "")
        rel = job.find("validationReport")
        if rel is None:
            saida[caminho] = (None, [])
            continue
        problemas = []
        for r in rel.iter("rule"):
            if r.get("status", "").lower() != "failed":
                continue
            cl = r.get("clause", "")
            chave, titulo, impacto = tema(cl) if norma == "ua1" else (
                "outro", "Regra da PDF/UA-2 não cumprida", "Ver a mensagem original.")
            ch = r.find("check")
            msg = (ch.findtext("errorMessage") if ch is not None else "") or ""
            problemas.append(Problema(
                f"verapdf-{chave}-{cl}-{r.get('testNumber')}", FALHA, titulo,
                f"{nome} {cl}, teste {r.get('testNumber')}", impacto, "1. veraPDF",
                ocorrencias=int(r.get("failedChecks") or 1),
                original=" ".join(filter(None, [r.findtext("description"), msg.strip()]))))
        ok = rel.get("isCompliant") == "true"
        if rel.get("jobEndStatus", "normal") != "normal":  # análise interrompida: o que falta pode ter falhas
            ok = None
        if ok is False and not problemas:
            problemas.append(Problema("verapdf-outro-sem-detalhe", FALHA, "Não cumpre a norma, mas o veraPDF não indicou a regra",
                                      nome, "Abrir o ficheiro na janela do veraPDF para ver a causa.", "1. veraPDF"))
        saida[caminho] = (ok, problemas)
    return saida, (raiz.find("buildInformation/releaseDetails").get("version")
                   if raiz.find("buildInformation/releaseDetails") is not None else "")


def correr(pdfs, base, norma="ua1", comando=None, limite=isolar.LIMITE):
    """Devolve ({pdf: (conforme, problemas)}, versão, [xml]) ou lança RuntimeError.

    Primeiro todos juntos, que é mais rápido. Se não acabarem a tempo, um a um: só fica por analisar o que bloqueia."""
    try:
        res, versao, xml = _correr(pdfs, base, norma, comando, limite + 5 * len(pdfs))
        return res, versao, [xml]
    except subprocess.TimeoutExpired:
        pass
    res, versao, xmls, erros = {}, "", [], []
    for p in pdfs:
        try:
            r, v, xml = _correr([p], base, norma, comando, limite)
            res.update(r)
            versao = v or versao
            xmls.append(xml)
        except subprocess.TimeoutExpired:
            res[p] = (None, [])
        except RuntimeError as ex:
            res[p] = (None, [])
            erros.append(ex)
    if not xmls:
        raise RuntimeError(str(erros[0]) if erros else f"nenhum documento foi analisado em {limite} segundos")
    return res, versao, xmls


def _correr(pdfs, base, norma, comando, limite):
    base = Path(base).resolve()
    docker = comando == "docker"
    nome = f"validador-{uuid.uuid4().hex}"
    if docker:
        cmd = ["docker", "run", "--rm", "--name", nome, "--network", "none", "-v", f"{base}:/data:ro", "verapdf/cli"]
        nomes = {str(PurePosixPath("/data") / p.resolve().relative_to(base).as_posix()): p for p in pdfs}
    else:
        cmd = [comando]
        nomes = {str(p.resolve()): p for p in pdfs}
    try:
        r = isolar.executar(cmd + ["-f", norma, "--format", "xml"] + list(nomes), limite, ambiente())
    except BaseException:  # prazo, Ctrl+C ou pedido para terminar
        if docker:  # parar o cliente não para o contentor
            try:
                subprocess.run(["docker", "kill", nome], capture_output=True, timeout=30)
            except (OSError, subprocess.TimeoutExpired):
                pass
        raise
    try:
        lido, versao = ler_relatorio(r.stdout, norma)
    except ET.ParseError:
        raise RuntimeError(r.stderr.decode(errors="replace")[-600:] or "resposta vazia") from None
    chave = lambda s: os.path.normcase(s.replace("\\", "/"))
    por_nome = {chave(k): v for k, v in nomes.items()}
    res = {por_nome[chave(k)]: v for k, v in lido.items() if chave(k) in por_nome}
    return {p: res.get(p, (None, [])) for p in pdfs}, versao, r.stdout
