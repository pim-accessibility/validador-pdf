"""Nível 3: compara a estrutura com a que uma pessoa aprovou."""
import difflib
import json
import os
import re
import shutil
import unicodedata
from datetime import date, datetime
from pathlib import Path

from .estrutura import linhas
from .regras import REVER, criar

DESCONHECIDA = "origem desconhecida"
ILEGIVEL = "ficheiro ilegível"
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
    pdf, pasta = Path(os.path.realpath(pdf)), os.path.realpath(pasta)  # realpath aceita atalhos circulares
    try:
        o = Path(os.path.relpath(pdf, pasta)).as_posix()
    except ValueError:  # Windows: discos diferentes
        o = pdf.as_posix()
    return unicodedata.normalize("NFC", o)  # o Mac pode devolver os acentos decompostos


def identidade(pasta, o):
    """O ficheiro no disco a que a origem corresponde, ou o próprio texto se já não existir.

    Assim, o mesmo PDF escrito com outras maiúsculas (Mac, Windows) não passa por outro.
    """
    try:
        s = os.stat(os.path.normpath(os.path.join(os.path.realpath(pasta), o)))  # a pasta das aprovações pode ainda não existir
    except (OSError, ValueError):
        return o
    return (s.st_dev, s.st_ino) if s.st_ino else o


def deste(pasta, pdf):
    return identidade(pasta, origem(pasta, pdf))


def indice(pasta):
    """Devolve ({identidade: ficheiro}, [(ficheiro ou pasta ilegível, erro, é pasta)], {identidade: [ficheiros]}).

    O último junta os PDF com mais do que uma aprovação: não se sabe qual vale, por isso nenhuma entra no primeiro.
    """
    encontradas, ilegiveis, ficheiros = {}, [], []
    if os.path.lexists(pasta):
        for raiz, _, nomes in os.walk(pasta, onerror=lambda ex: ilegiveis.append((Path(ex.filename), ex, True))):
            ficheiros += [Path(raiz) / n for n in nomes if n.lower().endswith(".json")]
    for f in sorted(ficheiros):
        try:
            o = ler_aprovacao(f).get("origem")
        except (OSError, ValueError, RecursionError) as ex:
            ilegiveis.append((f, ex, False))
            continue
        if isinstance(o, str) and o:
            encontradas.setdefault(identidade(pasta, o), []).append(f)
    return ({k: fs[0] for k, fs in encontradas.items() if len(fs) == 1}, ilegiveis,
            {k: fs for k, fs in encontradas.items() if len(fs) > 1})


def pelo_nome(pasta, pdf, base):
    rel = Path(pdf).relative_to(base).with_suffix("")
    return Path(pasta) / Path(str(rel) + ".json")


def ficheiro(pasta, pdf, base, por_origem, chave):
    """Aprovação deste PDF; se não houver, a do PDF com o mesmo nome dentro da pasta analisada."""
    return por_origem.get(chave) or pelo_nome(pasta, pdf, base)


def repetidas(pasta, pdf, base, duplicadas, chave):
    """Aprovações repetidas deste PDF, ou as de outro com o mesmo nome, se seriam usadas em vez da dele."""
    nome = pelo_nome(pasta, pdf, base)
    return duplicadas.get(chave) or next(
        (fs for fs in duplicadas.values() if any(mesmo(nome, f) for f in fs)), [])


def ilegivel_deste(pdf, ilegiveis):
    """Aprovação ilegível que, pelo nome, pode ser a deste PDF. Numa pasta ilegível pode estar a de qualquer um."""
    nome = re.compile(re.escape(unicodedata.normalize("NFC", Path(pdf).stem)) + r"( \(\d+\))?")
    return next((f for f, _, e_pasta in ilegiveis if e_pasta or nome.fullmatch(unicodedata.normalize("NFC", f.stem))), None)


def outro_ficheiro(aprovacao, pasta, pdf):
    """None se a aprovação for deste PDF. Se não, o caminho do outro PDF, DESCONHECIDA ou ILEGIVEL."""
    try:
        o = ler_aprovacao(aprovacao).get("origem")
    except (OSError, ValueError, RecursionError):
        return ILEGIVEL
    if not isinstance(o, str) or not o:
        return DESCONHECIDA
    return None if identidade(pasta, o) == deste(pasta, pdf) else o


def mesmo(a, b):
    """O mesmo ficheiro no disco, mesmo que o nome só mude nas maiúsculas."""
    return a == b or (a.exists() and b.exists() and a.samefile(b))


def onde_guardar(pasta, pdf, base, por_origem, chave, substituir=False, protegidas=()):
    """Devolve (ficheiro, aprovação de outro PDF que já lá estava com o mesmo nome ou None).

    Só escolhe a de outro PDF com «substituir», e nunca uma das protegidas: as que foram guardadas nesta execução
    e as dos PDF que não se conseguiu aprovar.
    """
    f, nome = por_origem.get(chave), pelo_nome(pasta, pdf, base)
    if f and (not substituir or not nome.exists() or mesmo(f, nome)):
        return f, None
    if not nome.exists():
        return nome, None
    if substituir and not any(mesmo(nome, g) for g in protegidas):
        return nome, nome
    n, livre = 2, f
    while not livre or (not f and livre.exists()):
        livre = nome.with_name(f"{nome.stem} ({n}).json")
        n += 1
    return livre, nome


def nome_da_anterior(f):
    """Nome livre para a versão anterior. Não acaba em .json, por isso nunca é usada como aprovação."""
    base = f"{f.name}.anterior-{datetime.now():%Y%m%d-%H%M%S}"
    livre, n = f.with_name(base), 2
    while livre.exists():
        livre = f.with_name(f"{base}-{n}")
        n += 1
    return livre


def arquivar(f):
    """Retira a aprovação de uso, sem a apagar. Devolve onde ficou."""
    return f.rename(nome_da_anterior(f))


def guardar(destino, dados):
    """Grava tudo ou nada. Devolve onde ficou a versão anterior, ou None se não havia."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_name(f"{destino.name}.{os.getpid()}.tmp")
    anterior = None
    try:
        with open(tmp, "wb") as s:
            s.write(dados)
            s.flush()
            os.fsync(s.fileno())
        if destino.exists():
            anterior = nome_da_anterior(destino)
            shutil.copy2(destino, anterior)
        os.replace(tmp, destino)
    except BaseException as ex:
        if anterior and tmp.exists():
            anterior.unlink(missing_ok=True)  # cópia sem uso: «destino» não chegou a mudar
        elif anterior and isinstance(ex, OSError):  # a troca pode ter acontecido, apesar do erro
            raise OSError(f"{ex}. A versão anterior ficou guardada em {anterior}") from ex
        raise
    finally:
        tmp.unlink(missing_ok=True)
    return anterior


def conteudo(doc, por, pasta):
    """Os dados da aprovação, prontos a gravar."""
    return json.dumps(
        {"formato": FORMATO, "pdf": Path(doc.caminho).name, "origem": origem(pasta, doc.caminho),
         "aprovado_por": por, "data": date.today().isoformat(),
         "estrutura": linhas(doc, True)}, ensure_ascii=False, indent=1).encode("utf-8")


def aprovar(doc, destino, por, pasta=None):
    return guardar(destino, conteudo(doc, por, pasta or destino.parent))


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
    o = outro_ficheiro(aprovacao, pasta or aprovacao.parent, doc.caminho)
    if o and o != DESCONHECIDA:
        nota += f"A aprovação é de outro ficheiro: {o}. "
    if ref.get("formato") != FORMATO:
        nota += "Foi feita com uma versão anterior, que não guardava todo o texto: pode ser preciso aprovar de novo. "
    return [criar("estrutura-mudou", REVER, nivel="3. Estrutura aprovada", n=n,
                  exemplo=f"{nota}{n} linhas diferentes; ver o detalhe do documento.")], dif
