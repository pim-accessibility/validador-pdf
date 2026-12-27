"""Resultados em que se pode confiar: nada por verificar pode parecer aprovado."""
import contextlib
import io
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pikepdf
from pikepdf import Array, Dictionary, Name, String

from validador import comparar, verapdf
from validador.__main__ import main
from validador.estrutura import Documento, No, ler, linhas

BOM = Path(__file__).resolve().parent.parent / "exemplos/pdf/bom/extrato-simples.pdf"


def pdf_com_ligacao(destino, antes, ligacao="Pagar agora", depois="ou no banco."):
    """PDF etiquetado: um parágrafo com texto, uma ligação e mais texto."""
    pdf = pikepdf.new()
    pag = pdf.add_blank_page(page_size=(595, 842))
    pag.obj.Resources = Dictionary(Font=Dictionary(F1=Dictionary(
        Type=Name.Font, Subtype=Name.Type1, BaseFont=Name.Helvetica, Encoding=Name.WinAnsiEncoding)))
    partes = [("P", antes, 50), ("Link", ligacao, 250), ("P", depois, 400)]
    pag.obj.Contents = pdf.make_stream("\n".join(
        f"/{t} <</MCID {i}>> BDC BT /F1 11 Tf {x} 700 Td ({s}) Tj ET EMC"
        for i, (t, s, x) in enumerate(partes)).encode("cp1252"))
    raiz = pdf.make_indirect(Dictionary(Type=Name.StructTreeRoot))
    p = pdf.make_indirect(Dictionary(Type=Name.StructElem, S=Name.P, P=raiz, Pg=pag.obj))
    link = pdf.make_indirect(Dictionary(Type=Name.StructElem, S=Name.Link, P=p, Pg=pag.obj, K=1))
    p.K = Array([0, link, 2])
    raiz.K = Array([p])
    pdf.Root.StructTreeRoot = raiz
    pdf.Root.MarkInfo = Dictionary(Marked=True)
    pdf.Root.Lang = String("pt-PT")
    pdf.save(destino)


def verapdf_falso(estados):
    """Substitui o processo do veraPDF. estados: nome do ficheiro -> «cumpre», «erro», «vazio» ou «omitido»."""
    corpo = {
        "cumpre": '<validationReport isCompliant="true"><details/></validationReport>',
        "vazio": '<validationReport isCompliant="false"><details/></validationReport>',
        "erro": "<taskException/>",
        "interrompido": '<validationReport jobEndStatus="cancelled" isCompliant="true"><details/></validationReport>',
    }

    def run(cmd, **_):
        jobs = "".join(f"<job><item><name>{c}</name></item>{corpo[estados[Path(c).name]]}</job>"
                       for c in cmd if c.endswith(".pdf") and estados[Path(c).name] != "omitido")
        xml = f'<report><buildInformation><releaseDetails version="1"/></buildInformation><jobs>{jobs}</jobs></report>'
        return subprocess.CompletedProcess(cmd, 0, xml.encode(), b"")
    return mock.patch.multiple(verapdf, procurar=lambda: "verapdf", subprocess=mock.Mock(run=run))


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.t = Path(t.name)
        self.entrada = self.t / "pdf"
        self.entrada.mkdir()
        self.aprovadas = self.t / "aprovadas"

    def correr(self, *args):
        """Devolve (código, texto da consola)."""
        s = io.StringIO()
        with contextlib.redirect_stdout(s):
            codigo = main([str(a) for a in args])
        return codigo, s.getvalue()

    def validar(self, entrada=None, *args):
        """Devolve (código, consola, {nome: documento}, html)."""
        r = Path(tempfile.mkdtemp(dir=self.t))
        codigo, consola = self.correr("validar", entrada or self.entrada, "--aprovadas", self.aprovadas,
                                      "--relatorios", r, "--falhar", *args)
        pasta = next(r.iterdir())
        dados = json.loads((pasta / "resultados.json").read_text(encoding="utf-8"))
        return codigo, consola, {d["nome"]: d for d in dados["documentos"]}, (pasta / "relatorio.html").read_text(encoding="utf-8")

    def aprovar(self, entrada, *args):
        return self.correr("aprovar", entrada, "--por", "Teste", "--aprovadas", self.aprovadas, *args)


class Incompleto(Base):
    def setUp(self):
        super().setUp()
        shutil.copy(BOM, self.entrada / "a.pdf")

    def test_analisado_continua_sem_falhas(self):
        with verapdf_falso({"a.pdf": "cumpre"}):
            codigo, _, d, _ = self.validar()
        self.assertEqual((codigo, d["a.pdf"]["resultado"]), (0, "Sem falhas automáticas"))

    def test_nao_analisado_nunca_parece_aprovado(self):
        for estado in ("erro", "omitido", "interrompido"):
            with self.subTest(estado), verapdf_falso({"a.pdf": estado}):
                codigo, consola, d, html = self.validar()
                self.assertEqual((codigo, d["a.pdf"]["resultado"]), (3, "Incompleto"))
                self.assertIn("AVISO", consola)
                self.assertNotIn("<td>Sem falhas automáticas</td>", html)
                self.assertIn("não analisou", html)

    def test_um_por_analisar_nao_muda_os_outros(self):
        shutil.copy(BOM, self.entrada / "b.pdf")
        with verapdf_falso({"a.pdf": "erro", "b.pdf": "cumpre"}):
            codigo, _, d, _ = self.validar()
        self.assertEqual((codigo, d["a.pdf"]["resultado"], d["b.pdf"]["resultado"]),
                         (3, "Incompleto", "Sem falhas automáticas"))

    def test_nao_cumpre_sem_detalhe_e_falha(self):
        with verapdf_falso({"a.pdf": "vazio"}):
            codigo, _, d, _ = self.validar()
        self.assertEqual((codigo, d["a.pdf"]["resultado"]), (1, "Falha"))

    def test_verapdf_ausente(self):
        with mock.patch.object(verapdf, "procurar", lambda: None):
            codigo, _, d, _ = self.validar()
        self.assertEqual((codigo, d["a.pdf"]["resultado"]), (3, "Incompleto"))

    def test_verapdf_com_erro(self):
        def falha(ex):
            def run(cmd, **_):
                if ex:
                    raise ex
                return subprocess.CompletedProcess(cmd, 1, b"isto nao e xml", b"erro do Java")
            return run
        for ex in (None, OSError("x"), ValueError("x")):
            with self.subTest(ex), mock.patch.multiple(verapdf, procurar=lambda: "verapdf", subprocess=mock.Mock(run=falha(ex))):
                codigo, consola, d, _ = self.validar()
                self.assertEqual((codigo, d["a.pdf"]["resultado"]), (3, "Incompleto"))
                self.assertIn("AVISO", consola)

    def test_dispensado_de_proposito(self):
        """O resultado diz a verdade, mas quem dispensou o nível 1 não recebe um erro."""
        codigo, _, d, _ = self.validar(None, "--sem-verapdf")
        self.assertEqual((codigo, d["a.pdf"]["resultado"]), (0, "Incompleto"))

    def test_falha_prevalece(self):
        (self.entrada / "a.pdf").write_bytes(b"estragado")
        with verapdf_falso({"a.pdf": "erro"}):
            codigo, _, d, _ = self.validar()
        self.assertEqual((codigo, d["a.pdf"]["resultado"]), (1, "Falha"))


class Comparacao(Base):
    def test_texto_ao_lado_de_uma_ligacao(self):
        a = self.entrada / "a.pdf"
        pdf_com_ligacao(a, "Pague em janeiro:")
        self.assertEqual(self.aprovar(a)[0], 0)
        self.assertEqual(self.validar(a, "--sem-verapdf")[2]["a.pdf"]["estrutura"], "Igual")
        pdf_com_ligacao(a, "Nunca pague em janeiro:")
        self.assertEqual(self.validar(a, "--sem-verapdf")[2]["a.pdf"]["estrutura"], "Diferente")

    def test_ordem_de_leitura_completa(self):
        a = self.entrada / "a.pdf"
        pdf_com_ligacao(a, "Pague em janeiro:")
        self.assertEqual(linhas(ler(a)), ["P", "  (texto): Pague em janeiro:", "  Link: Pagar agora", "  (texto): ou no banco."])

    def test_texto_direto_em_grupos(self):
        def doc(*raizes):
            return Documento("x.pdf", raizes=list(raizes))

        def no(tipo, *textos):
            return No(tipo, textos=list(textos), filhos=[t for t in textos if isinstance(t, No)])
        self.assertEqual(linhas(doc(no("Div", "solto"))), ["(texto): solto"])
        # Um Span não parte a frase; uma Div separa.
        self.assertEqual(linhas(doc(no("P", "um ", no("Span", "dois"), no("Link", "três")))),
                         ["P", "  (texto): um dois", "  Link: três"])
        self.assertEqual(linhas(doc(no("Div", "a"), no("Div", "b"))), ["(texto): a", "(texto): b"])
        # Sem filhos visíveis, tudo fica numa só linha, como antes.
        self.assertEqual(linhas(doc(no("P", "um ", no("Span", "dois")))), ["P: um dois"])

    def test_texto_de_substituicao_nao_esconde_os_filhos(self):
        link = No("Link", textos=["abc"])
        self.assertEqual(linhas(Documento("x.pdf", raizes=[No("P", textos=["Lido"], filhos=[link])])),
                         ["P", "  (texto): Lido", "  Link: abc"])


    def test_alternativa_de_um_grupo(self):
        def doc(alt):
            s = No("Span", alt=alt, textos=["€"])
            return linhas(Documento("x.pdf", raizes=[No("P", textos=["Custa 5 ", s], filhos=[s])]))
        self.assertEqual(doc("euros"), ["P", "  (texto): Custa 5", "  Span (alternativa: euros): €"])
        self.assertNotEqual(doc("euros"), doc("dólares"))
        self.assertEqual(doc(None), ["P: Custa 5 €"])

    def test_texto_de_substituicao_nao_repete_o_original(self):
        s = No("Span", textos=["orig"])
        self.assertEqual(linhas(Documento("x.pdf", raizes=[No("Div", textos=["Lido"], filhos=[s])])), ["(texto): Lido"])


class Identidade(Base):
    def setUp(self):
        super().setUp()
        for p in ("x", "y"):
            (self.entrada / p).mkdir()
        self.x, self.y = self.entrada / "x/a.pdf", self.entrada / "y/a.pdf"
        pdf_com_ligacao(self.x, "Texto do X")
        pdf_com_ligacao(self.y, "Texto do Y")

    def estrutura(self, entrada):
        return {n: d["estrutura"] for n, d in self.validar(entrada, "--sem-verapdf")[2].items()}

    def test_aprovar_pasta_e_validar_ficheiro(self):
        self.aprovar(self.entrada)
        self.assertEqual(self.estrutura(self.x), {"a.pdf": "Igual"})
        self.assertEqual(self.estrutura(self.entrada / "y"), {"a.pdf": "Igual"})

    def test_aprovar_ficheiro_e_validar_pasta(self):
        self.aprovar(self.x)
        self.assertEqual(self.estrutura(self.entrada), {"x/a.pdf": "Igual", "y/a.pdf": "Não existe"})

    def test_homonimos_aprovados_um_a_um(self):
        self.assertEqual(self.aprovar(self.x)[0], 0)
        codigo, consola = self.aprovar(self.y)
        self.assertEqual(codigo, 0)
        self.assertIn("x/a.pdf", consola)
        self.assertEqual(self.estrutura(self.entrada), {"x/a.pdf": "Igual", "y/a.pdf": "Igual"})
        self.assertEqual((self.estrutura(self.x), self.estrutura(self.y)), ({"a.pdf": "Igual"}, {"a.pdf": "Igual"}))

    def test_substituir_nao_perde_aprovacoes_da_mesma_execucao(self):
        shutil.copy(BOM, self.entrada / "a.pdf")
        self.aprovar(self.x)
        self.assertEqual(self.aprovar(self.entrada, "--substituir")[0], 0)
        self.assertEqual(self.estrutura(self.entrada), {"a.pdf": "Igual", "x/a.pdf": "Igual", "y/a.pdf": "Igual"})

    def test_substituir_troca_a_aprovacao(self):
        self.aprovar(self.x)
        self.aprovar(self.y, "--substituir")
        self.assertEqual(self.estrutura(self.y), {"a.pdf": "Igual"})
        self.assertEqual(self.estrutura(self.x), {"a.pdf": "Diferente (aprovação de outro ficheiro)"})
        self.assertEqual(len(list(self.aprovadas.rglob("*.json"))), 1)

    def test_homonimo_por_aprovar_nao_parece_aprovado(self):
        pdf_com_ligacao(self.x, "Total 10")
        pdf_com_ligacao(self.y, "Total 25")
        self.aprovar(self.x)
        _, _, d, html = self.validar(self.y, "--sem-verapdf")
        self.assertEqual(d["a.pdf"]["estrutura"], "Igual (aprovação de outro ficheiro)")
        self.assertIn("x/a.pdf", html)

    def test_aprovar_de_novo_o_mesmo_ficheiro(self):
        self.aprovar(self.entrada)
        pdf_com_ligacao(self.x, "Texto novo")
        self.assertEqual(self.aprovar(self.x)[0], 0)
        self.assertEqual(self.estrutura(self.entrada), {"x/a.pdf": "Igual", "y/a.pdf": "Igual"})
        self.assertEqual(len(list(self.aprovadas.rglob("*.json"))), 2)

    def test_diferenca_diz_de_que_ficheiro_e_a_aprovacao(self):
        self.aprovar(self.x)
        d = self.validar(self.y, "--sem-verapdf")[2]["a.pdf"]
        self.assertEqual(d["estrutura"], "Diferente (aprovação de outro ficheiro)")
        self.assertIn("x/a.pdf", next(p for p in d["problemas"] if p["regra"] == "estrutura-mudou")["exemplo"])

    def test_nova_versao_noutra_pasta(self):
        """O uso descrito no README: comparar com a aprovação do ficheiro com o mesmo nome."""
        self.aprovar(self.entrada / "x")
        nova = self.t / "novos"
        nova.mkdir()
        shutil.copy(self.x, nova / "a.pdf")
        self.assertEqual(self.estrutura(nova), {"a.pdf": "Igual (aprovação de outro ficheiro)"})

    def antiga(self):
        """Aprovação tal como a versão 0.1.0 a gravava: sem origem e sem o texto ao lado da ligação."""
        self.aprovadas.mkdir()
        (self.aprovadas / "a.json").write_text(json.dumps(
            {"pdf": "a.pdf", "aprovado_por": "Antes", "data": "2026-01-01", "estrutura": ["P", "  Link: Pagar agora"]}), encoding="utf-8")

    def test_aprovacao_antiga_pede_nova_revisao(self):
        self.antiga()
        d = self.validar(self.x, "--sem-verapdf")[2]["a.pdf"]
        self.assertEqual(d["estrutura"], "Diferente (aprovação de origem desconhecida)")
        self.assertIn("versão anterior", next(p for p in d["problemas"] if p["regra"] == "estrutura-mudou")["exemplo"])

    def test_aprovacao_antiga_igual_diz_que_a_origem_e_desconhecida(self):
        self.aprovar(self.x)
        f = self.aprovadas / "a.json"
        ref = json.loads(f.read_text(encoding="utf-8"))
        del ref["origem"]
        f.write_text(json.dumps(ref), encoding="utf-8")
        self.assertEqual(self.estrutura(self.x), {"a.pdf": "Igual (aprovação de origem desconhecida)"})

    def test_aprovacao_nova_estragada_nao_recua_para_a_antiga(self):
        self.antiga()
        self.aprovar(self.x)
        (self.aprovadas / "a (2).json").write_text("{", encoding="utf-8")
        d = self.validar(self.x, "--sem-verapdf")[2]["a.pdf"]
        self.assertEqual((d["estrutura"], d["resultado"] != "Sem falhas automáticas"), ("Ilegível", True))

    def test_substituir_depois_de_guardar_as_duas(self):
        """A consola sugere --substituir: tem de resultar também na segunda tentativa."""
        self.aprovar(self.x)
        self.aprovar(self.y)
        self.aprovar(self.y, "--substituir")
        self.assertEqual([f.name for f in self.aprovadas.rglob("*.json")], ["a.json"])
        self.assertEqual(self.estrutura(self.y), {"a.pdf": "Igual"})

    def test_substituir_nao_apaga_o_que_acabou_de_guardar(self):
        """0/a.pdf é tratado antes de a.pdf e a sua aprovação está no lugar do nome de a.pdf."""
        (self.entrada / "0").mkdir()
        zero = self.entrada / "0/a.pdf"
        pdf_com_ligacao(zero, "Texto do zero")
        shutil.copy(BOM, self.entrada / "a.pdf")
        self.aprovar(zero)
        self.aprovar(self.entrada, "--substituir")
        self.assertEqual(set(self.estrutura(self.entrada).values()), {"Igual"})
        self.assertEqual(len(list(self.aprovadas.rglob("*.json"))), 4)

    def test_aprovacao_antiga_nao_se_perde(self):
        self.antiga()
        self.assertEqual(self.aprovar(self.y)[0], 0)
        self.assertEqual(json.loads((self.aprovadas / "a.json").read_text(encoding="utf-8"))["aprovado_por"], "Antes")
        self.assertEqual(self.estrutura(self.y), {"a.pdf": "Igual"})


class AprovacaoEstragada(Base):
    def test_nao_impede_o_relatorio(self):
        for n in ("a", "b"):
            shutil.copy(BOM, self.entrada / f"{n}.pdf")
        self.aprovar(self.entrada)
        for conteudo in ('{"estrutura": [', "[]", "{}", '{"estrutura": "texto"}', '{"estrutura": [1]}', b"\xff\xfe\x00"):
            with self.subTest(conteudo), verapdf_falso({"a.pdf": "cumpre", "b.pdf": "cumpre"}):
                (self.aprovadas / "a.json").write_bytes(conteudo if isinstance(conteudo, bytes) else conteudo.encode())
                codigo, consola, d, html = self.validar()
                self.assertEqual((codigo, d["a.pdf"]["resultado"], d["a.pdf"]["estrutura"]), (3, "Incompleto", "Ilegível"))
                self.assertEqual((d["b.pdf"]["resultado"], d["b.pdf"]["estrutura"]), ("Sem falhas automáticas", "Igual"))
                self.assertIn("a.json", consola)
                self.assertIn("a.json", html)

    def test_estragada_nao_depende_da_pasta_indicada(self):
        (self.entrada / "x").mkdir()
        for n in ("x/a", "x/b"):
            shutil.copy(BOM, self.entrada / f"{n}.pdf")
        self.aprovar(self.entrada)
        (self.aprovadas / "x/a.json").write_text("{", encoding="utf-8")
        for entrada, nome in ((self.entrada, "x/a.pdf"), (self.entrada / "x", "a.pdf"), (self.entrada / "x/a.pdf", "a.pdf")):
            with self.subTest(entrada), verapdf_falso({"a.pdf": "cumpre", "b.pdf": "cumpre"}):
                codigo, _, d, _ = self.validar(entrada)
                self.assertEqual((codigo, d[nome]["resultado"], d[nome]["estrutura"]), (3, "Incompleto", "Ilegível"))
        with verapdf_falso({"b.pdf": "cumpre"}):
            self.assertEqual(self.validar(self.entrada / "x/b.pdf")[2]["b.pdf"]["resultado"], "Sem falhas automáticas")

    def test_erro_nas_regras_nao_impede_o_relatorio(self):
        shutil.copy(BOM, self.entrada / "a.pdf")
        with verapdf_falso({"a.pdf": "cumpre"}), mock.patch("validador.regras.avaliar", side_effect=RecursionError("x")):
            codigo, _, d, _ = self.validar()
        self.assertEqual((codigo, d["a.pdf"]["resultado"]), (3, "Incompleto"))


if __name__ == "__main__":
    unittest.main()
