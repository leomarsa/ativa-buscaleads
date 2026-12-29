"""Relatório em PDF, Excel e CSV, com os mesmos números da tela."""
from datetime import datetime

import estilo as E
import exportacao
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
    import pdf_base as B                # sem o reportlab, só o PDF fica indisponível
    from reportlab.lib.enums import TA_RIGHT
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from reportlab.platypus import Flowable, Spacer, Table

    B.preparar()

    def caber(texto, fonte, corpo, largura):
        """O texto, encurtado com reticências se passar da largura."""
        if stringWidth(texto, fonte, corpo) <= largura:
            return texto
        while texto and stringWidth(texto + "…", fonte, corpo) > largura:
            texto = texto[:-1]
        return texto.rstrip() + "…"

    class Cards(Flowable):
        def wrap(self, *_):
            return B.LARGURA, 56

        def draw(self):
            vao, cv = 7, self.canv
            w = (B.LARGURA - vao * (len(res.cards) - 1)) / len(res.cards)
            for i, (titulo, _, valor, tipo, nota) in enumerate(res.cards):
                x = i * (w + vao)
                cv.setStrokeColor(B.BORDA)
                cv.setFillColor(B.MARFIM)
                cv.roundRect(x, 0, w, 56, 5, fill=1)
                for texto, fonte, corpo, cor, y in ((titulo, "Texto", 8.5, B.SUAVE, 42), (R.mostrar(valor, tipo), "Titulo", 14.5, B.NOITE, 23), (nota, "Texto", 7.5, B.SUAVE, 9)):
                    cv.setFillColor(cor)
                    cv.setFont(fonte, corpo)
                    cv.drawString(x + 8, y, caber(texto, fonte, corpo, w - 14))

    class Barras(Flowable):
        LINHA = 17

        def wrap(self, *_):
            return B.LARGURA, self.LINHA * len(res.barras)

        def draw(self):
            cv, maior = self.canv, max(n for _, n, _ in res.barras) or 1
            x0, larg = 142, B.LARGURA - 142 - 82
            for i, (nome, n, texto) in enumerate(res.barras):
                y = self.LINHA * (len(res.barras) - i) - 12
                for fundo, w in ((B.colors.HexColor(E.MARFIM_ESCURO), larg), (B.colors.HexColor(E.LARANJA_ATIVA), max(8, larg * n / maior) if n else 0)):
                    if w:
                        cv.setFillColor(fundo)
                        cv.roundRect(x0, y - 1, w, 8, 4, stroke=0, fill=1)
                cv.setFillColor(B.NOITE)
                cv.setFont("Texto", 9)
                cv.drawString(0, y, caber(nome, "Texto", 9, x0 - 10))
                cv.setFont("Texto-Negrito", 9)
                cv.drawRightString(B.LARGURA, y, texto)

    partes = [B.cabecalho(rel.nome, (periodo, f"Gerado em {datetime.now():%d/%m/%Y às %H:%M}")), Spacer(1, 10), B.texto(rel.descricao, "suave"), Spacer(1, 6), Cards()]
    if res.barras:
        partes += [B.texto(res.grafico, "secao", spaceBefore=14, spaceAfter=6), Barras()]
    if res.linhas:
        def linha(valores, negrito=False):
            fonte = {"fontName": "Texto-Negrito"} if negrito else {}
            return [B.texto(v, fontSize=8.5, leading=11, **fonte, **({} if c.tipo == R.TEXTO else {"alignment": TA_RIGHT})) for v, c in zip(valores, res.colunas)]

        def formatar(l):
            return [R.mostrar(l[c.chave], c.tipo) if c.chave in l else "" for c in res.colunas]
        soma = sum(c.largura for c in res.colunas)
        estilos = [("BACKGROUND", (0, 0), (-1, 0), B.colors.HexColor(E.MARFIM_ESCURO)), ("LINEBELOW", (0, 1), (-1, -1), .5, B.BORDA), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                   ("TOPPADDING", (0, 0), (-1, -1), 3.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5), ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5)]
        if res.total:
            estilos.append(("LINEABOVE", (0, -1), (-1, -1), 1, B.NOITE))
        partes += [B.texto("Detalhes", "secao", spaceBefore=14, spaceAfter=6),
                   Table([linha([c.titulo for c in res.colunas], True), *(linha(formatar(l)) for l in res.linhas), *([linha(formatar(_total(res)), True)] if res.total else [])],
                         [B.LARGURA * c.largura / soma for c in res.colunas], repeatRows=1, style=estilos)]
    else:
        partes.append(B.texto("Nada registrado neste período.", "secao", spaceBefore=14))
    partes += [Spacer(1, 8), B.texto(res.nota, "suave")]
    B.gravar(destino, partes, rel.nome, f"{rel.nome}  ·  {periodo}")
