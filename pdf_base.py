"""Base dos documentos em PDF: fontes do programa, cores e cabeçalho com o logotipo e os dados do emitente."""
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import BaseDocTemplate, Frame, Image, PageTemplate, Paragraph, Table

import emitente
import paths
from clientes_dados import endereco, formatar_documento, formatar_telefone

NOITE, SUAVE, TERRACOTA = colors.HexColor("#192532"), colors.HexColor("#4A5560"), colors.HexColor("#AA3E17")
BORDA, MARFIM = colors.HexColor("#DFDDD6"), colors.HexColor("#F7F5F0")
MARGEM = 16 * mm
LARGURA = A4[0] - 2 * MARGEM
FONTES = {"Texto": "SourceSans3-Regular.ttf", "Texto-Negrito": "SourceSans3-Bold.ttf", "Titulo": "Barlow-SemiBold.ttf"}


def preparar():
    """Registra as fontes. Pode ser chamada várias vezes."""
    if "Titulo" not in pdfmetrics.getRegisteredFontNames():
        for nome, arquivo in FONTES.items():
            pdfmetrics.registerFont(TTFont(nome, str(paths.ASSETS / "fontes" / arquivo)))
        pdfmetrics.registerFontFamily("Texto", normal="Texto", bold="Texto-Negrito", italic="Texto", boldItalic="Texto-Negrito")


def estilo(nome="", **extra) -> ParagraphStyle:
    base = {"": dict(fontName="Texto", fontSize=9.5, leading=12.5, textColor=NOITE), "suave": dict(fontName="Texto", fontSize=8.5, leading=11, textColor=SUAVE),
            "titulo": dict(fontName="Titulo", fontSize=18, leading=21, textColor=NOITE), "secao": dict(fontName="Titulo", fontSize=11, leading=14, textColor=TERRACOTA)}[nome]
    return ParagraphStyle(nome or "texto", **{**base, **extra})


def texto(conteudo, nome="", **extra) -> Paragraph:
    """Texto simples, com as quebras de linha mantidas. O que foi digitado nunca é lido como marcação."""
    return Paragraph(escape(str(conteudo)).replace("\n", "<br/>"), estilo(nome, **extra))


def rotulado(rotulo, conteudo, nome="") -> Paragraph:
    return Paragraph(f"<b>{escape(rotulo)}</b> {escape(str(conteudo))}", estilo(nome))


def cabecalho(titulo: str, detalhes=()) -> Table:
    """Logotipo e emitente à esquerda; título do documento e detalhes à direita."""
    e = emitente.obter()
    nome = e["nome_fantasia"] or e["razao_social"] or "Ativa Soluções Tech"
    linhas = [e["razao_social"] if e["razao_social"] != nome else "", f"CNPJ {formatar_documento(e['cnpj'])}" if e["cnpj"] else "", endereco(e),
              "  ·  ".join(t for t in (formatar_telefone(e["telefone"]), e["email"], e["site"]) if t)]
    dados = [texto(nome, "titulo", fontSize=14, leading=17), *(texto(t, "suave") for t in linhas if t)]
    direita = [texto(titulo, "titulo", alignment=TA_RIGHT), *(texto(t, "suave", alignment=TA_RIGHT) for t in detalhes if t)]
    logo = Image(str(paths.ASSETS / "marca.png"), 14 * mm, 14 * mm, kind="proportional")
    return Table([[logo, dados, direita]], colWidths=[18 * mm, LARGURA - 78 * mm, 60 * mm],
                 style=[("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 9), ("LINEBELOW", (0, 0), (-1, -1), 1.2, TERRACOTA)])


def gravar(destino, partes: list, titulo: str, rodape: str = ""):
    """Monta o arquivo em A4, com o rodapé e o número da página em todas as folhas."""
    def pe(canvas, doc):
        canvas.saveState()
        canvas.setFont("Texto", 8)
        canvas.setFillColor(SUAVE)
        canvas.drawString(MARGEM, 9 * mm, rodape)
        canvas.drawRightString(A4[0] - MARGEM, 9 * mm, f"Página {doc.page}")
        canvas.restoreState()
    doc = BaseDocTemplate(destino if hasattr(destino, "write") else str(destino), pagesize=A4, title=titulo, author=emitente.obter()["nome_fantasia"] or "Ativa Soluções Tech")
    area = Frame(MARGEM, 17 * mm, LARGURA, A4[1] - 31 * mm, 0, 0, 0, 0)
    doc.addPageTemplates(PageTemplate(frames=[area], onPage=pe))
    doc.build(partes)
