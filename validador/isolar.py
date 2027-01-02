"""Corre cada passo demorado noutro processo, com um prazo: um PDF estragado não pode bloquear os outros."""
import multiprocessing
import os
import signal
import subprocess
import sys

from .estrutura import ler

LIMITE = 120  # segundos por PDF


def executar(cmd, limite, env=None):
    """subprocess.run com prazo que termina também os processos filhos (o veraPDF é um script que abre o Java)."""
    grupo = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, **grupo)
    try:
        saida, erro = p.communicate(timeout=limite)
    except BaseException:
        terminar(p)
        raise
    return subprocess.CompletedProcess(cmd, p.returncode, saida, erro)


def terminar(p):
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
        else:
            os.killpg(p.pid, signal.SIGKILL)
    except OSError:
        pass
    p.kill()
    try:
        p.communicate(timeout=10)
    except subprocess.TimeoutExpired:  # um processo que escapou ainda segura a saída: não se espera por ele
        pass


def _trabalhar(canal):
    signal.signal(signal.SIGINT, signal.SIG_IGN)  # Ctrl+C é tratado pelo processo principal
    sys.setrecursionlimit(20000)  # etiquetas muito encaixadas
    while True:
        try:
            funcao, args = canal.recv()
        except EOFError:
            return
        try:
            r = (funcao(*args), None)
        except Exception as ex:
            r = (None, (type(ex).__name__, str(ex)))
        try:
            canal.send(r)
        except Exception as ex:
            canal.send((None, (type(ex).__name__, str(ex))))


class Leitor:
    """Lê PDF num processo à parte. O mesmo processo serve para todos; só é trocado se bloquear ou morrer."""

    def __init__(self, limite=LIMITE):
        self.limite, self.processo, self.canal = limite, None, None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.fechar()

    def ler(self, pdf):
        return self.correr(ler, str(pdf))

    def correr(self, funcao, *args):
        if self.processo is None:
            ctx = multiprocessing.get_context("spawn")
            self.canal, outro = ctx.Pipe()
            self.processo = ctx.Process(target=_trabalhar, args=(outro,), daemon=True)
            self.processo.start()
            outro.close()
        try:
            self.canal.send((funcao, args))
            if not self.canal.poll(self.limite):
                self.fechar()
                raise TimeoutError(f"A leitura passou o limite de {self.limite} segundos e foi interrompida.")
            doc, erro = self.canal.recv()
        except (EOFError, ConnectionError):
            self.fechar()
            raise RuntimeError("O programa que lê o PDF terminou de repente.") from None
        if erro:
            raise type(erro[0], (Exception,), {})(erro[1])
        return doc

    def fechar(self):
        if self.processo is not None:
            self.processo.kill()
            self.processo.join()
            self.canal.close()
            self.processo = self.canal = None
