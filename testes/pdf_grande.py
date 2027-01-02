"""Cria um PDF fictício com mais de 1000 etiquetas e mais de 1,5 MB, para confirmar como o PAC escreve números grandes."""
import os
import sys

import pikepdf
from pikepdf import Array, Dictionary, Name

pdf = pikepdf.new()
raiz = pdf.make_indirect(Dictionary(Type=Name.StructTreeRoot))
filhos = []
for _ in range(30):
    pag = pdf.add_blank_page(page_size=(595, 842))
    pag.obj.Resources = Dictionary(Font=Dictionary(F1=Dictionary(Type=Name.Font, Subtype=Name.Type1, BaseFont=Name.Helvetica)))
    pag.obj.Contents = pdf.make_stream("\n".join(f"/P <</MCID {i}>> BDC BT /F1 9 Tf 50 {800 - 15 * i} Td (Linha {i}) Tj ET EMC" for i in range(50)).encode())
    filhos += [pdf.make_indirect(Dictionary(Type=Name.StructElem, S=Name.P, P=raiz, Pg=pag.obj, K=i)) for i in range(50)]
raiz.K = Array(filhos)
pdf.Root.StructTreeRoot = raiz
pdf.Root.MarkInfo = Dictionary(Marked=True)
pdf.Root.Lang = "pt-PT"
pdf.docinfo["/Title"] = "Documento fictício grande"
pdf.Root.Enchimento = pdf.make_stream(os.urandom(1_500_000))
pdf.save(sys.argv[1])
