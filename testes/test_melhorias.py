"""0.3.0: prazos, marcas encaixadas, páginas vazias, mudanças que bloqueiam e relatórios do PAC."""
import os
import shutil
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

import pikepdf
from pikepdf import Array, Dictionary, Name

import atalho
from testes.test_fiabilidade import BOM, Base, pdf_com_ligacao, verapdf_falso
from validador import isolar, pac, verapdf
from validador.__main__ import pdfs_de
from validador.estrutura import ler
from validador.regras import avaliar

CALIBRACAO = Path(__file__).resolve().parent.parent / "terceiros/pac-checks/calibration"
REF = CALIBRACAO / "reference/26.1.0.0"


def pdf_com_conteudo(destino, conteudo, paginas_vazias=0):
    """PDF de uma página com um parágrafo etiquetado (MCID 0) e o conteúdo indicado."""
    pdf = pikepdf.new()
    pag = pdf.add_blank_page(page_size=(595, 842))
    pag.obj.Resources = Dictionary(Font=Dictionary(F1=Dictionary(Type=Name.Font, Subtype=Name.Type1, BaseFont=Name.Helvetica)))
    pag.obj.Contents = pdf.make_stream(conteudo.encode("cp1252"))
    raiz = pdf.make_indirect(Dictionary(Type=Name.StructTreeRoot))
    raiz.K = Array([pdf.make_indirect(Dictionary(Type=Name.StructElem, S=Name.P, P=raiz, Pg=pag.obj, K=0))])
    pdf.Root.StructTreeRoot = raiz
    for _ in range(paginas_vazias):
        pdf.add_blank_page(page_size=(595, 842))
    pdf.save(destino)


def t(x, s):
    return f"BT /F1 11 Tf {x} 700 Td ({s}) Tj ET"


class Leitura(Base):
    def regras(self, conteudo, **k):
        f = self.t / "x.pdf"
        pdf_com_conteudo(f, conteudo, **k)
        doc = ler(f)
        return doc, {p.regra for p in avaliar(doc)}

    def test_marca_interior_nao_tira_a_etiqueta(self):
        doc, r = self.regras(f"/P <</MCID 0>> BDC {t(50, 'Pague')} /Span <</Lang (en)>> BDC {t(120, 'online')} EMC {t(200, 'hoje')} EMC")
        self.assertNotIn("texto-solto", r)
        self.assertEqual(doc.raizes[0].texto(), "Pague online hoje")

    def test_marca_interior_num_artefacto(self):
        doc, r = self.regras(f"/Artifact BMC {t(50, 'Rodape')} /Span BMC {t(120, 'do')} EMC {t(200, 'banco')} EMC")
        self.assertNotIn("texto-solto", r)
        self.assertEqual(doc.artefactos, {1: "Rodape do banco"})

    def test_artefacto_dentro_de_texto_etiquetado(self):
        doc, r = self.regras(f"/P <</MCID 0>> BDC {t(50, 'Pague')} /Artifact BMC {t(120, 'linha')} EMC {t(200, 'hoje')} EMC")
        self.assertEqual((doc.artefactos, doc.raizes[0].texto()), ({1: "linha"}, "Pague hoje"))

    def test_texto_depois_de_fechar_continua_solto(self):
        doc, r = self.regras(f"/P <</MCID 0>> BDC {t(50, 'Pague')} EMC EMC {t(200, 'solto')}")
        self.assertIn("texto-solto", r)
        self.assertEqual(doc.sem_etiqueta, {1: "solto"})

    def test_objeto_mal_fechado_nao_muda_o_resto_da_pagina(self):
        f = self.t / "x.pdf"
        pdf_com_conteudo(f, f"/P <</MCID 0>> BDC {t(50, 'Pague')} EMC /X1 Do {t(200, 'solto')}")
        with pikepdf.open(f, allow_overwriting_input=True) as pdf:
            r = pdf.pages[0].obj.Resources
            r.XObject = Dictionary(X1=pdf.make_stream(f"/Artifact BMC {t(120, 'rodape')}".encode(), Type=Name.XObject, Subtype=Name.Form,
                                                      BBox=[0, 0, 595, 842], Resources=Dictionary(Font=r.Font)))
            pdf.save(f)
        doc = ler(f)
        self.assertEqual((doc.artefactos, doc.sem_etiqueta), ({1: "rodape"}, {1: "solto"}))

    def test_anotacao_sem_posicao_numa_pagina_vazia(self):
        f = self.t / "x.pdf"
        pdf_com_conteudo(f, f"/P <</MCID 0>> BDC {t(50, 'Pague')} EMC", paginas_vazias=1)
        with pikepdf.open(f, allow_overwriting_input=True) as pdf:
            pdf.pages[1].obj.Annots = Array([pdf.make_indirect(Dictionary(Type=Name.Annot, Subtype=Name.Text))])
            pdf.save(f)
        self.assertEqual(ler(f).vazias, [])

    def test_paginas_vazias(self):
        doc, r = self.regras(f"/P <</MCID 0>> BDC {t(50, 'Pague')} EMC", paginas_vazias=2)
        self.assertEqual(doc.vazias, [2, 3])
        self.assertIn("pagina-vazia", r)
        self.assertEqual(ler(BOM).vazias, [])


class Interrupcao(unittest.TestCase):
    def test_docker_e_parado_ao_interromper(self):
        for ex in (KeyboardInterrupt, SystemExit, subprocess.TimeoutExpired("x", 1)):
            with mock.patch("validador.isolar.executar", side_effect=ex), mock.patch("validador.verapdf.subprocess.run") as run:
                with self.assertRaises(BaseException):
                    verapdf._correr([BOM], BOM.parent, "ua1", "docker", 5)
            self.assertEqual(run.call_args[0][0][:2], ["docker", "kill"])


class Prazos(unittest.TestCase):
    def setUp(self):
        # Base substitui a leitura isolada; aqui testa-se a verdadeira.
        self.leitor = isolar.Leitor(60)
        self.addCleanup(self.leitor.fechar)

    def test_le_o_mesmo_e_reaproveita_o_processo(self):
        self.assertEqual(self.leitor.ler(BOM), ler(BOM))
        pid = self.leitor.processo.pid
        with self.assertRaises(Exception) as c:
            self.leitor.ler(__file__)
        self.assertEqual(type(c.exception).__name__, type(self.erro_direto()).__name__)
        self.leitor.ler(BOM)
        self.assertEqual(self.leitor.processo.pid, pid)

    def erro_direto(self):
        try:
            ler(__file__)
        except Exception as ex:
            return ex

    def test_bloqueio_e_morte_nao_impedem_o_seguinte(self):
        self.leitor.ler(BOM)
        primeiro = self.leitor.processo
        self.leitor.limite = 0
        with self.assertRaises(TimeoutError):
            self.leitor.ler(BOM)
        self.assertFalse(primeiro.is_alive() if primeiro._popen else False)
        self.leitor.limite = 60
        self.assertEqual(self.leitor.ler(BOM).paginas, 1)
        self.leitor.processo.kill()
        self.leitor.processo.join()
        with self.assertRaises(RuntimeError):
            self.leitor.ler(BOM)
        self.assertEqual(self.leitor.ler(BOM).paginas, 1)

    def test_executar_termina_tambem_os_filhos(self):
        """O veraPDF é um script que abre o Java: terminar só o script deixava o Java a correr e o programa à espera."""
        filho = "import time; time.sleep(60)"
        pai = f"import subprocess, sys; subprocess.run([sys.executable, '-c', {filho!r}])"
        inicio = time.monotonic()
        with self.assertRaises(subprocess.TimeoutExpired):
            isolar.executar([sys.executable, "-c", pai], 2)
        self.assertLess(time.monotonic() - inicio, 20)


class PrazosNoRelatorio(Base):
    def test_leitura_fora_do_prazo_fica_incompleta(self):
        for n in ("a.pdf", "b.pdf"):
            shutil.copy(BOM, self.entrada / n)

        def lento(_, pdf):
            if pdf.name == "a.pdf":
                raise TimeoutError("A leitura passou o limite.")
            return ler(pdf)
        with verapdf_falso({"a.pdf": "cumpre", "b.pdf": "cumpre"}), mock.patch("validador.isolar.Leitor.ler", lento):
            codigo, _, d, html = self.validar()
        self.assertEqual((codigo, d["a.pdf"]["resultado"], d["b.pdf"]["resultado"]), (3, "Incompleto", "Sem falhas automáticas"))
        self.assertIn("passou o limite", html)

    def test_verapdf_bloqueado_num_so_documento(self):
        for n in ("a.pdf", "b.pdf"):
            shutil.copy(BOM, self.entrada / n)
        with verapdf_falso({"a.pdf": "cumpre", "b.pdf": "cumpre"}):
            normal = isolar.executar

            def bloqueia(cmd, limite, *r):
                if any(c.endswith("a.pdf") for c in cmd):
                    raise subprocess.TimeoutExpired(cmd, limite)
                return normal(cmd, limite, *r)
            with mock.patch("validador.isolar.executar", bloqueia):
                codigo, _, d, _ = self.validar()
        self.assertEqual((codigo, d["a.pdf"]["verapdf"], d["b.pdf"]["verapdf"]), (3, "Não analisado", "Cumpre"))

    def test_verapdf_bloqueado_em_todos(self):
        shutil.copy(BOM, self.entrada / "a.pdf")

        def bloqueia(cmd, limite, *_):
            raise subprocess.TimeoutExpired(cmd, limite)
        with mock.patch.object(verapdf, "procurar", lambda: "verapdf"), mock.patch("validador.isolar.executar", bloqueia):
            codigo, consola, d, _ = self.validar()
        self.assertEqual((codigo, d["a.pdf"]["resultado"]), (3, "Incompleto"))
        self.assertIn("nível 1 não executado", consola)


class VariasEntradas(Base):
    def test_ficheiros_e_pastas_sem_repetir(self):
        for n in ("a/x.pdf", "b/x.pdf", "b/y.pdf"):
            (self.entrada / n).parent.mkdir(exist_ok=True)
            shutil.copy(BOM, self.entrada / n)
        lista, base = pdfs_de([str(self.entrada / "a/x.pdf"), str(self.entrada / "b"), str(self.entrada / "b/y.pdf")])
        self.assertEqual([p.relative_to(base).as_posix() for p in lista], ["a/x.pdf", "b/x.pdf", "b/y.pdf"])
        self.assertEqual(pdfs_de([str(self.entrada / "a/x.pdf")])[1], self.entrada / "a")
        self.assertEqual(pdfs_de([str(self.entrada / "b/x.pdf"), str(self.entrada / "b/y.pdf")])[1], self.entrada / "b")
        self.assertEqual(pdfs_de([str(self.t / "nada"), str(self.t / "nada2")])[0], [])


@unittest.skipUnless(sys.platform == "darwin", "Atalho do Mac")
class Atalho(Base):
    def test_cria_atualiza_e_nao_substitui_outro_programa(self):
        app = atalho.mac(self.t, Path('/pasta "com aspas"'))
        self.assertIn('pasta \\"com aspas\\"', subprocess.run(["osadecompile", app], capture_output=True, text=True).stdout)
        atalho.mac(self.t)
        subprocess.run(["codesign", "--verify", "--deep", app], check=True)
        shutil.rmtree(app)
        (app / "Contents").mkdir(parents=True)
        with self.assertRaises(RuntimeError):
            atalho.mac(self.t)
        self.assertTrue(app.exists())


class Mudancas(Base):
    def test_bloquear_mudancas(self):
        f = self.entrada / "a.pdf"
        shutil.copy(BOM, f)
        self.aprovar(self.entrada)
        with verapdf_falso({"a.pdf": "cumpre"}):
            self.assertEqual(self.validar(None, "--bloquear-mudancas")[0], 0)
            shutil.copy(BOM.parent.parent / "mau/ordem-trocada.pdf", f)
            self.assertEqual(self.validar()[0], 0)
            codigo, _, d, _ = self.validar(None, "--bloquear-mudancas")
        self.assertEqual((codigo, d["a.pdf"]["estrutura"]), (4, "Diferente"))


class Pac(Base):
    def setUp(self):
        super().setUp()
        self.pasta = self.t / "pac"
        self.pasta.mkdir()
        for n in ("tagged", "untagged"):
            shutil.copy(CALIBRACAO / f"{n}.pdf", self.entrada)
            os.utime(self.entrada / f"{n}.pdf", (1, 1))
            shutil.copyfile(REF / f"{n}_PAC_WCAG_Report.pdf", self.pasta / f"{n}.pdf")
        self.cumpre = {"tagged.pdf": "cumpre", "untagged.pdf": "cumpre"}

    def com_pac(self, *args):
        with verapdf_falso(self.cumpre):
            return self.validar(None, "--pac", self.pasta, *args)

    def test_resultados_do_pac_entram_no_relatorio(self):
        codigo, _, d, html = self.com_pac()
        self.assertEqual(codigo, 1)
        self.assertEqual(d["untagged.pdf"]["resultado"], "Falha")
        self.assertTrue(any(p["regra"].startswith("pac-") for p in d["untagged.pdf"]["problemas"]))
        self.assertEqual(d["untagged.pdf"]["pac"]["versao"], "26.1.0.0")
        self.assertEqual(len(d["tagged.pdf"]["pac"]["pontos"]), 13)
        self.assertIn("PAC (WCAG)", html)

    def test_sem_pac_nada_muda(self):
        with verapdf_falso(self.cumpre):
            codigo, _, d, html = self.validar()
        self.assertIsNone(d["tagged.pdf"]["pac"])
        self.assertFalse(any(p["regra"].startswith("pac-") for x in d.values() for p in x["problemas"]))
        self.assertEqual([x["faltas"] for x in d.values()], [[], []])
        self.assertNotIn("PAC (WCAG)", html)

    def test_relatorio_em_falta(self):
        (self.pasta / "tagged.pdf").unlink()
        _, _, d, _ = self.com_pac()
        self.assertIsNone(d["tagged.pdf"]["pac"])
        self.assertIn("Não há relatório do PAC", " ".join(d["tagged.pdf"]["faltas"]))

    def test_relatorio_mais_antigo_do_que_o_pdf(self):
        futuro = time.time() + 1000
        os.utime(self.entrada / "untagged.pdf", (futuro, futuro))
        _, _, d, _ = self.com_pac()
        self.assertIsNone(d["untagged.pdf"]["pac"])
        self.assertIn("mais antigo", " ".join(d["untagged.pdf"]["faltas"]))

    def test_nomes_repetidos_nao_sao_adivinhados(self):
        (self.entrada / "outra").mkdir()
        shutil.copy(BOM, self.entrada / "outra/untagged.pdf")
        _, _, d, _ = self.com_pac()
        for n in ("untagged.pdf", "outra/untagged.pdf"):
            self.assertIsNone(d[n]["pac"])
            self.assertIn("nenhum foi usado", " ".join(d[n]["faltas"]))

    def test_ficheiros_que_nao_sao_do_pac(self):
        shutil.copy(BOM, self.pasta / "outro.pdf")
        (self.pasta / "lixo.pdf").write_bytes(b"x")
        _, consola, d, _ = self.com_pac()
        self.assertIn("outro.pdf", consola)
        self.assertIn("lixo.pdf", consola)
        self.assertIsNotNone(d["untagged.pdf"]["pac"])

    def test_outro_documento_com_o_mesmo_nome(self):
        shutil.copy(BOM, self.entrada / "untagged.pdf")
        os.utime(self.entrada / "untagged.pdf", (1, 1))
        _, _, d, _ = self.com_pac()
        self.assertEqual((d["untagged.pdf"]["pac"], d["untagged.pdf"]["verapdf"]), (None, "Cumpre"))
        self.assertIn("outro documento", " ".join(d["untagged.pdf"]["faltas"]))

    def test_cada_diferenca_conta(self):
        for n in ("tagged", "untagged"):
            rel, quem = pac.ler_relatorio(REF / f"{n}_PAC_WCAG_Report.pdf"), pac.identidade(CALIBRACAO / f"{n}.pdf")
            self.assertEqual(pac._diferencas(rel, quem), [])
            for campo, valor, nome in (("paginas", 9, "páginas"), ("bytes", 9999, "tamanho"), ("titulos", ["", ""], "título"), ("titulos", ["Outro", "Outro"], "título"),
                                       ("idioma", "fr", "idioma"), ("etiquetado", not quem["etiquetado"], "etiquetas")):
                self.assertEqual(pac._diferencas(rel, {**quem, campo: valor}), [nome])
        rel = pac.ler_relatorio(REF / "tagged_PAC_WCAG_Report.pdf")
        quem = pac.identidade(CALIBRACAO / "tagged.pdf")
        self.assertEqual(pac._diferencas(rel, {**quem, "idioma": ""}), ["idioma"])
        self.assertEqual(pac._diferencas({**rel, "tamanho": ("1.2", 2)}, {**quem, "bytes": int(2.1 * 1024 ** 2)}), ["tamanho"])
        self.assertEqual(pac._diferencas({**rel, "tamanho": ("1.2", 2)}, {**quem, "bytes": int(1.25 * 1024 ** 2)}), [])

    def test_relatorio_que_se_contradiz(self):
        original = pac.LINHA
        so_passou = mock.Mock(findall=lambda t: [(c, a, b, "-") for c, a, b, _ in original.findall(t)])
        with mock.patch.object(pac, "LINHA", so_passou), self.assertRaisesRegex(ValueError, "não cumpre"):
            pac.ler_relatorio(REF / "untagged_PAC_WCAG_Report.pdf")

    def test_recolher_so_aceita_o_que_o_pac_completou(self):
        d = self.t / "saida"
        d.mkdir()
        copias = {Path(n): Path(f"{n}.pdf") for n in ("tagged", "untagged", "falhou", "sem-registo")}
        for n in ("tagged", "untagged"):
            shutil.copy(REF / f"{n}_PAC_WCAG_Report.pdf", d)
        (d / "status.csv").write_text('file,status,seconds,pac_check_errors,detail\r\n"tagged.pdf",ok,5,0,""\r\n'
                                      '"untagged.pdf",ok,5,1,""\r\n"falhou.pdf",failed,1,234,0,"timed out"\r\n', encoding="utf-8")
        with isolar.Leitor(60) as leitor:
            res, faltas = pac.recolher(copias, d, leitor, "Falhou.")
        self.assertEqual([p.name for p in res], ["tagged"])
        self.assertIn("não completou", faltas[Path("untagged")])
        self.assertEqual(set(faltas), {Path("untagged"), Path("falhou"), Path("sem-registo")})

    def test_nomes_compridos(self):
        corte = ["extrato-de-con...ro-2026.pdf"]
        for nome, relatorio, pdf, certo in (
                (["extrato-de-", "conta.pdf"], "r", "extrato-de-conta.pdf", True),
                (["extrato de", "conta.pdf"], "r", "extrato de conta.pdf", True),
                (corte, "extrato-de-conta-janeiro-2026_PAC_WCAG_Report", "extrato-de-conta-janeiro-2026.pdf", True),
                (corte, "extrato-de-conta-fevereiro-2026_PAC_WCAG_Report", "extrato-de-conta-janeiro-2026.pdf", False),
                (corte, "r", "extrato-de-conta-janeiro-2026.pdf", False)):
            self.assertEqual(pac._e_deste({"nome": nome, "ficheiro": Path(f"{relatorio}.pdf")}, Path(pdf)), certo, relatorio)

    @unittest.skipIf(os.name == "nt", "No Windows o PAC pode existir")
    def test_correr_fora_do_windows(self):
        for f in self.entrada.iterdir():
            shutil.copy(BOM, f)
        with verapdf_falso(self.cumpre):
            codigo, _, d, _ = self.validar(None, "--correr-pac")
        self.assertEqual((codigo, d["tagged.pdf"]["resultado"]), (3, "Incompleto"))
        self.assertIn("só existe para Windows", " ".join(d["tagged.pdf"]["faltas"]))


if __name__ == "__main__":
    unittest.main()
