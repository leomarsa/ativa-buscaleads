"""Relatório em PDF, Excel e CSV, com os mesmos números da tela."""
from datetime import datetime

import emitente
import estilo as E
import exportacao
import paths
import relatorios_dados as R


def planilha(res: R.Resultado) -> tuple:
    """(colunas, linhas) com números de verdade, para somar na planilha: reais, percentuais e dias com decimais."""
    def valor(v, tipo):
        if v is None or tipo in (R.TEXTO, R.INTEIRO):
            return v
        if tipo == R.DATA:
            return R.mostrar(v, tipo)
        return v / 100 if tipo == R.REAIS else round(float(v), 1)
    unidade = {R.REAIS: " (R$)", R.PERCENTUAL: " (%)", R.DIAS: " (dias)"}
    colunas = [(c.chave, c.titulo + unidade.get(c.tipo, ""), max(12, c.largura // 7)) for c in res.colunas]
    linhas = [{c.chave: valor(l.get(c.chave), c.tipo) for c in res.colunas} for l in [*res.linhas, *([_total(res)] if res.total else [])]]
    return colunas, linhas


def _total(res) -> dict:
    return {res.colunas[0].chave: "Total", **res.total}


def exportar(rel: R.Relatorio, res: R.Resultado, periodo: str, destino: str):
    if str(destino).lower().endswith(".pdf"):
        return _pdf(rel, res, periodo, str(destino))
    colunas, linhas = planilha(res)
    exportacao.exportar(linhas, destino, colunas, rel.nome)


# ------------------------------------------------------------ PDF
def _pdf(rel, res, periodo, destino):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.utils import ImageReader, simpleSplit
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.platypus import Flowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from xml.sax.saxutils import escape

    for nome, arquivo in (("Texto", "SourceSans3-Regular"), ("Forte", "SourceSans3-Bold"), ("Titulo", "Barlow-SemiBold")):
        pdfmetrics.registerFont(TTFont(nome, str(paths.ASSETS / "fontes" / f"{arquivo}.ttf")))
    cor = colors.HexColor
    tamanho = landscape(A4) if sum(c.largura for c in res.colunas) > 850 else A4
    margem, (larg, alt) = 40, tamanho
    util, e = larg - 2 * margem, emitente.obter()
    empresa = e["nome_fantasia"] or e["razao_social"] or "AtivaBuscaLEADs"
    contato = "  ·  ".join(v for v in (f"CNPJ {_cnpj(e['cnpj'])}" if e["cnpj"] else "", e["telefone"], e["email"], e["site"]) if v)
    gerado = f"Gerado em {datetime.now():%d/%m/%Y às %H:%M}"

    class Numerado(Canvas):
        """Guarda as páginas para escrever o total delas no rodapé."""

        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self._paginas = []

        def showPage(self):
            self._paginas.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            for estado in self._paginas:
                self.__dict__.update(estado)
                self.setFont("Texto", 8)
                self.setFillColor(cor(E.TEXTO_SUAVE))
                self.drawRightString(larg - margem, 24, f"Página {self._pageNumber} de {len(self._paginas)}")
                super().showPage()
            super().save()

    def moldura(cv, _doc):
        cv.drawImage(ImageReader(str(paths.ASSETS / "marca.png")), margem, alt - 62, 28, 28, mask="auto", preserveAspectRatio=True)
        cv.setFillColor(cor(E.TEXTO))
        cv.setFont("Titulo", 13)
        cv.drawString(margem + 38, alt - 46, empresa)
        cv.setFont("Texto", 8.5)
        cv.setFillColor(cor(E.TEXTO_SUAVE))
        cv.drawString(margem + 38, alt - 58, contato)
        cv.setStrokeColor(cor(E.TERRACOTA))
        cv.setLineWidth(1.2)
        cv.line(margem, alt - 72, larg - margem, alt - 72)
        cv.setFont("Texto", 8)
        cv.drawString(margem, 24, f"{rel.nome}  ·  {periodo}  ·  {gerado}")

    class Cards(Flowable):
        def wrap(self, *_):
            return util, 58

        def draw(self):
            vao = 8
            w = (util - vao * (len(res.cards) - 1)) / len(res.cards)
            for i, (titulo, _, valor, tipo, nota) in enumerate(res.cards):
                x = i * (w + vao)
                self.canv.setStrokeColor(cor(E.BORDA))
                self.canv.setFillColor(cor(E.FUNDO))
                self.canv.roundRect(x, 0, w, 58, 5, fill=1)
                for texto, fonte, corpo, tinta, y in ((titulo, "Texto", 8.5, E.TEXTO_SUAVE, 43), (R.mostrar(valor, tipo), "Titulo", 16, E.TEXTO, 23),
                                                      (nota, "Texto", 7.5, E.TEXTO_SUAVE, 9)):
                    while pdfmetrics.stringWidth(texto, fonte, corpo) > w - 16 and corpo > 5:
                        corpo -= .5
                    self.canv.setFillColor(cor(tinta))
                    self.canv.setFont(fonte, corpo)
                    self.canv.drawString(x + 8, y, texto)

    class Barras(Flowable):
        LINHA = 17

        def wrap(self, *_):
            return util, self.LINHA * len(res.barras)

        def draw(self):
            maior = max(n for _, n, _ in res.barras) or 1
            x0, x1 = 150, util - 90
            for i, (nome, n, texto) in enumerate(res.barras):
                y = self.LINHA * (len(res.barras) - i) - 12
                linhas = simpleSplit(nome, "Texto", 9, x0 - 12)
                self.canv.setFillColor(cor(E.TEXTO))
                self.canv.setFont("Texto", 9)
                self.canv.drawString(0, y, linhas[0] + ("…" if len(linhas) > 1 else "") if linhas else "")
                self.canv.setFillColor(cor(E.MARFIM_ESCURO))
                self.canv.roundRect(x0, y - 1, x1 - x0, 8, 4, stroke=0, fill=1)
                if n:
                    self.canv.setFillColor(cor(E.LARANJA_ATIVA))
                    self.canv.roundRect(x0, y - 1, max(8, (x1 - x0) * n / maior), 8, 4, stroke=0, fill=1)
                self.canv.setFillColor(cor(E.TEXTO))
                self.canv.setFont("Forte", 9)
                self.canv.drawRightString(util, y, texto)

    def estilo(nome, fonte, corpo, tinta=E.TEXTO, **k):
        return ParagraphStyle(nome, fontName=fonte, fontSize=corpo, leading=corpo * 1.25, textColor=cor(tinta), **k)
    subtitulo = estilo("s", "Titulo", 11.5, spaceBefore=14, spaceAfter=6)
    celula, forte = estilo("c", "Texto", 9), estilo("f", "Forte", 9)
    corpo = [Paragraph(escape(rel.nome), estilo("t", "Titulo", 19)), Spacer(1, 2),
             Paragraph(escape(f"{periodo}. {rel.descricao}"), estilo("d", "Texto", 10, E.TEXTO_SUAVE)), Spacer(1, 10), Cards()]
    if res.barras:
        corpo += [Paragraph(escape(res.grafico), subtitulo), Barras()]
    if res.linhas:
        def linha(l, fonte):
            return [Paragraph(escape(R.mostrar(l.get(c.chave), c.tipo)), fonte) if c.tipo == R.TEXTO
                    else R.mostrar(l[c.chave], c.tipo) if c.chave in l else "" for c in res.colunas]
        soma = sum(c.largura for c in res.colunas)
        tabela = Table([[c.titulo for c in res.colunas], *(linha(l, celula) for l in res.linhas), *([linha(_total(res), forte)] if res.total else [])],
                       [util * c.largura / soma for c in res.colunas], repeatRows=1)
        estilos = [("FONT", (0, 0), (-1, -1), "Texto", 9), ("FONT", (0, 0), (-1, 0), "Forte", 8), ("TEXTCOLOR", (0, 0), (-1, -1), cor(E.TEXTO)),
                   ("BACKGROUND", (0, 0), (-1, 0), cor(E.MARFIM_ESCURO)), ("LINEBELOW", (0, 1), (-1, -1), .5, cor(E.BORDA)),
                   ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]
        estilos += [("ALIGN", (i, 0), (i, -1), "RIGHT") for i, c in enumerate(res.colunas) if c.tipo != R.TEXTO]
        if res.total:
            estilos += [("FONT", (0, -1), (-1, -1), "Forte", 9), ("LINEABOVE", (0, -1), (-1, -1), 1, cor(E.TEXTO))]
        tabela.setStyle(TableStyle(estilos))
        corpo += [Paragraph("Detalhes", subtitulo), tabela]
    else:
        corpo.append(Paragraph("Nada registrado neste período.", subtitulo))
    corpo += [Spacer(1, 8), Paragraph(escape(res.nota), estilo("n", "Texto", 8, E.TEXTO_SUAVE))]
    SimpleDocTemplate(destino, pagesize=tamanho, leftMargin=margem, rightMargin=margem, topMargin=88, bottomMargin=44, title=rel.nome, author=empresa).build(
        corpo, onFirstPage=moldura, onLaterPages=moldura, canvasmaker=Numerado)


def _cnpj(c: str) -> str:
    return f"{c[:2]}.{c[2:5]}.{c[5:8]}/{c[8:12]}-{c[12:]}" if len(c) == 14 else c
