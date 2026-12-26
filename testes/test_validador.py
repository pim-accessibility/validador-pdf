import json
import shutil
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

from validador import comparar, regras, relatorio, verapdf
from validador.__main__ import main
from validador.estrutura import ler

RAIZ = Path(__file__).resolve().parent.parent
PDF = RAIZ / "exemplos/pdf"
ESPERADO = {
    "bom/extrato-simples": set(),
    "mau/titulo-e-idioma": {"titulo-fraco", "idioma-outro"},
    "mau/imagem-alternativa-fraca": {"alt-fraco"},
    "mau/imagem-sem-alternativa": {"imagem-sem-alt"},
    "mau/titulos-saltados": {"nivel-saltado"},
    "mau/tabela-sem-cabecalhos": {"tabela-sem-th"},
    "mau/cabecalhos-sem-ambito": {"th-sem-scope"},
    "mau/lista-escrita-a-mao": {"lista-falsa"},
    "mau/tabela-longa": {"tabela-partida"},
    "mau/prazo-so-no-rodape": {"texto-ignorado"},
    "mau/texto-sem-etiqueta": {"texto-solto"},
    "mau/sem-etiquetas": {"sem-etiquetas", "titulo-janela", "pdfua-falta"},
    "mau/ordem-trocada": set(),  # só o nível 3 a deteta
}
# Formato descrito em https://docs.verapdf.org/cli/validation/
XML = b"""<report><buildInformation><releaseDetails id="gui" version="1.30.1"/></buildInformation><jobs>
<job><item size="1"><name>/data/a.pdf</name></item><validationReport isCompliant="false"><details passedRules="1" failedRules="1">
<rule specification="ISO 14289-1:2014" clause="7.21.4.1" testNumber="1" status="failed" passedChecks="0" failedChecks="300">
<description>Fonts shall be embedded</description><check status="failed"><errorMessage>Not embedded</errorMessage></check></rule>
</details></validationReport></job><job><item><name>/data/b.pdf</name></item><taskException/></job></jobs></report>"""


class Testes(unittest.TestCase):
    def test_regras_nos_exemplos(self):
        self.assertEqual(set(ESPERADO), {p.relative_to(PDF).with_suffix("").as_posix() for p in PDF.rglob("*.pdf")})
        for nome, esperado in ESPERADO.items():
            with self.subTest(nome):
                self.assertEqual({p.regra for p in regras.avaliar(ler(PDF / f"{nome}.pdf"))}, esperado)

    def test_estrutura_aprovada(self):
        ap = RAIZ / "exemplos/estruturas-aprovadas"
        for nome, muda in (("bom/extrato-simples", False), ("mau/ordem-trocada", True)):
            problemas, dif = comparar.comparar(ler(PDF / f"{nome}.pdf"), ap / f"{nome}.json")
            self.assertEqual(bool(dif), muda, nome)
            self.assertEqual(bool(problemas), muda, nome)

    def test_valores_diferentes_nao_contam_como_mudanca(self):
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "a.json"
            doc = ler(PDF / "bom/extrato-simples.pdf")
            comparar.aprovar(doc, f, "Teste")
            for n in doc.nos():
                n.textos = [x.replace("1250", "9876") if isinstance(x, str) else x for x in n.textos]
            self.assertEqual(comparar.comparar(doc, f), ([], []))

    def test_relatorio_verapdf(self):
        r, versao = verapdf.ler_relatorio(XML)
        self.assertEqual(versao, "1.30.1")
        ok, ps = r["/data/a.pdf"]
        self.assertFalse(ok)
        self.assertEqual((ps[0].ocorrencias, ps[0].titulo), (300, "Problema com os tipos de letra"))
        self.assertEqual(r["/data/b.pdf"], (None, []))

    def test_todas_as_regras_tem_recomendacao(self):
        for f in relatorio.PERFIS.glob("*.json"):
            r = relatorio.carregar_perfil(f.stem)["recomendacoes"]
            self.assertFalse((set(regras.CATALOGO) | {t[1] for t in verapdf.TEMAS}) - set(r), f.stem)

    def test_relatorio_completo_e_ficheiro_estragado(self):
        with tempfile.TemporaryDirectory() as t:
            e = Path(t) / "entrada"
            shutil.copytree(PDF / "mau", e)
            (e / "estragado.pdf").write_bytes(b"isto nao e um pdf")
            shutil.copy(PDF / "bom/extrato-simples.pdf", e / "nome com <b> & ção.pdf")
            self.assertEqual(main(["validar", str(e), "--sem-verapdf", "--relatorios", f"{t}/r", "--falhar"]), 1)
            pasta = next(Path(t, "r").iterdir())
            html = (pasta / "relatorio.html").read_text(encoding="utf-8")
            dados = json.loads((pasta / "resultados.json").read_text(encoding="utf-8"))
            self.assertIn("Não prova que um documento é acessível", html)
            self.assertIn("nome com &lt;b&gt; &amp; ção.pdf", html)
            self.assertEqual(next(d for d in dados["documentos"] if d["nome"] == "estragado.pdf")["resultado"], "Falha")
            ids, refs = [], []

            class H(HTMLParser):
                def handle_starttag(self, tag, attrs):
                    a = dict(attrs)
                    ids.extend([a["id"]] if "id" in a else [])
                    refs.extend([a["href"][1:]] if a.get("href", "").startswith("#") else [])
            H().feed(html)
            self.assertEqual(len(ids), len(set(ids)))
            self.assertFalse(set(refs) - set(ids))


if __name__ == "__main__":
    unittest.main()
