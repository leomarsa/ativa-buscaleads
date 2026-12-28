"""Artes promocionais 1080 x 1080 com a marca da Ativa, desenhadas com o Pillow.

Em cima, uma foto ou uma ilustração; embaixo, serviço, chamada, texto de apoio e contato.
"""
import math
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont, ImageOps

import paths

LADO, ALTO = 1080, 540                  # a arte é quadrada; a figura ocupa a metade de cima
MARGEM, NITIDEZ = 72, 2                 # a figura é desenhada no dobro do tamanho e reduzida, para as bordas ficarem lisas
MAX_CHAMADA, MAX_APOIO = 60, 130
LARANJA, AMBAR, VERMELHO = "#F86B1F", "#F9AF2F", "#C23D28"
CORES = {                               # fundo, fundo da figura, título, texto, destaque, traço da figura
    "Marfim": ("#F7F5F0", "#EEECE7", "#192532", "#4A5560", "#AA3E17", "#192532"),
    "Azul-noite": ("#192532", "#22313F", "#FFFFFF", "#CBD3DA", AMBAR, "#F7F5F0"),
    "Terracota": ("#AA3E17", "#963410", "#FFFFFF", "#FBE9DF", "#FFD58A", "#FFFFFF"),
}


@lru_cache(maxsize=64)
def _fonte(peso: str, tamanho: int):
    return ImageFont.truetype(str(paths.ASSETS / "fontes" / f"Barlow-{peso}.ttf"), tamanho)


# ------------------------------------------------------------ figuras, em uma área de 1080 x 540
class _Traco:
    """Desenha na escala final; as coordenadas são as da arte pronta."""

    def __init__(self, img, traco, fundo):
        self.d, self.traco, self.fundo = ImageDraw.Draw(img, "RGBA"), traco, fundo

    @staticmethod
    def _e(pontos):
        return [v * NITIDEZ for v in pontos]

    def linha(self, *pontos, cor=None, esp=7):
        xy = self._e(pontos)
        self.d.line(xy, fill=cor or self.traco, width=esp * NITIDEZ, joint="curve")
        r = esp * NITIDEZ / 2
        for x, y in (xy[:2], xy[-2:]):
            self.d.ellipse([x - r, y - r, x + r, y + r], fill=cor or self.traco)

    def caixa(self, *xy, cor=None, raio=14, contorno=None, esp=7):
        self.d.rounded_rectangle(self._e(xy), raio * NITIDEZ, fill=cor, outline=contorno, width=esp * NITIDEZ if contorno else 0)

    def circulo(self, x, y, r, cor=None, contorno=None, esp=7):
        self.d.ellipse(self._e((x - r, y - r, x + r, y + r)), fill=cor, outline=contorno, width=esp * NITIDEZ if contorno else 0)

    def arco(self, x, y, r, de, ate, cor=None, esp=9):
        self.d.arc(self._e((x - r, y - r, x + r, y + r)), de, ate, fill=cor or self.traco, width=esp * NITIDEZ)

    def poligono(self, *pontos, cor):
        self.d.polygon(self._e(pontos), fill=cor)


def _led(t):
    colunas, linhas, passo = 19, 7, 46
    x0, y0 = 540 - colunas * passo / 2, 74
    for i in range(colunas):
        crista = 3.2 + 2.1 * math.sin(i * .62) + .9 * math.sin(i * 1.45 + 1)
        for j in range(linhas):
            altura = linhas - j
            cor = t.traco + "26" if altura > crista else VERMELHO if altura <= crista - 3 else LARANJA if altura <= crista - 1 else AMBAR
            t.caixa(x0 + i * passo + 3, y0 + j * passo + 3, x0 + (i + 1) * passo - 3, y0 + (j + 1) * passo - 3, cor=cor, raio=6)
    base = y0 + linhas * passo + 10
    t.linha(x0, base, x0 + colunas * passo, base)
    for x in (300, 780):
        t.linha(x, base, x, 466)
        t.linha(x - 54, 466, x + 54, 466)


def _totem(t):
    for x, l, topo, cor in ((250, 78, 130, AMBAR), (540, 104, 66, LARANJA), (830, 78, 130, AMBAR)):
        t.caixa(x - l, topo, x + l, 420, cor=t.fundo, contorno=t.traco, raio=22)
        t.caixa(x - l + 22, topo + 24, x + l - 22, topo + 24 + (396 - topo) * .52, cor=cor, raio=8)
        for n in range(2):
            y = topo + (396 - topo) * .72 + n * 30
            t.linha(x - l + 34, y, x + (l - 34) * (1 if not n else .2), y, esp=6)
        t.linha(x, 424, x, 462)
        t.linha(x - l * .8, 466, x + l * .8, 466)
    t.circulo(540, 170, 38, contorno="#FFFFFF", esp=6)
    t.circulo(540, 170, 15, cor="#FFFFFF")


def _som(t):
    for lado in (-1, 1):
        for n in range(6):
            x, y = 540 + lado * (330 - n * n * 2.2), 70 + n * 48
            t.caixa(x - 82, y, x + 82, y + 40, cor=LARANJA if n % 2 else VERMELHO, raio=7)
            for k in (-44, 0, 44):
                t.circulo(x + k, y + 20, 10, cor=t.fundo)
        t.caixa(540 + lado * 330 - 92, 376, 540 + lado * 330 + 92, 470, contorno=t.traco, raio=12)
        t.circulo(540 + lado * 330, 423, 31, contorno=t.traco)
    alturas = (34, 70, 118, 66, 150, 190, 150, 66, 118, 70, 34)
    for n, h in enumerate(alturas):
        x = 540 + (n - 5) * 30
        t.linha(x, 270 - h / 2, x, 270 + h / 2, cor=AMBAR, esp=12)


def _luz(t):
    for x, alvo, cor in ((190, 330, AMBAR), (365, 250, LARANJA), (540, 540, AMBAR), (715, 830, LARANJA), (890, 750, AMBAR)):
        t.poligono(x - 16, 136, x + 16, 136, alvo + 104, 462, alvo - 104, 462, cor=cor + "66")
    t.linha(90, 62, 990, 62)
    t.linha(90, 98, 990, 98)
    for n in range(20):
        x = 90 + n * 45
        t.linha(x, 98 if n % 2 else 62, x + 45, 62 if n % 2 else 98, esp=4)
    for x in (190, 365, 540, 715, 890):
        t.caixa(x - 30, 102, x + 30, 146, cor=t.traco, raio=9)
    t.linha(120, 466, 960, 466)


def _estrutura(t):
    def trelica(x1, y1, x2, y2, larg, n):
        dx, dy = (x2 - x1) / n, (y2 - y1) / n
        ox, oy = (larg, 0) if dx == 0 else (0, larg)
        t.linha(x1, y1, x2, y2)
        t.linha(x1 + ox, y1 + oy, x2 + ox, y2 + oy)
        for k in range(n):
            a, b = (0, 1) if k % 2 else (1, 0)
            t.linha(x1 + dx * k + ox * a, y1 + dy * k + oy * a, x1 + dx * (k + 1) + ox * b, y1 + dy * (k + 1) + oy * b, cor=LARANJA, esp=5)

    t.caixa(290, 176, 790, 392, cor=AMBAR, raio=6)
    t.caixa(290, 392, 790, 416, cor=VERMELHO, raio=6)
    trelica(170, 72, 910, 72, 50, 16)
    trelica(170, 122, 170, 460, 50, 8)
    trelica(860, 122, 860, 460, 50, 8)
    t.linha(110, 466, 970, 466)


def _internet(t):
    x, y = 540, 330
    for n, cor in ((3, AMBAR), (2, LARANJA), (1, VERMELHO)):
        t.arco(x, y, 78 * n + 22, 218, 322, cor=cor, esp=26)
    t.circulo(x, y - 8, 30, cor=t.traco)
    t.linha(x, y, x, 466)
    t.linha(x - 90, 466, x + 90, 466)
    for lado in (-1, 1):
        t.linha(x, 400, x + lado * 56, 466, esp=5)
        t.caixa(x + lado * 330 - 96, 316, x + lado * 330 + 96, 428, cor=t.fundo, contorno=t.traco, raio=12)
        t.linha(x + lado * 330 - 122, 464, x + lado * 330 + 122, 464)
        t.linha(x + lado * 330 - 50, 356, x + lado * 330 + 50, 356, cor=LARANJA)
        t.linha(x + lado * 330 - 50, 388, x + lado * 330 + 14, 388, cor=AMBAR)


def _filas(t):
    t.caixa(330, 66, 750, 316, cor=t.fundo, contorno=t.traco, raio=18)
    t.d.text((540 * NITIDEZ, 178 * NITIDEZ), "A 027", font=_fonte("Bold", 128 * NITIDEZ), fill=LARANJA, anchor="mm")
    t.linha(402, 270, 678, 270, cor=AMBAR, esp=10)
    t.linha(540, 320, 540, 344)
    for n in range(5):
        x = 236 + n * 152
        cor = VERMELHO if n == 0 else LARANJA if n < 3 else AMBAR
        t.circulo(x, 398, 26, cor=cor)
        t.d.pieslice(t._e((x - 48, 430, x + 48, 526)), 180, 360, fill=cor)
    t.linha(150, 482, 930, 482)


def _cracha(t):
    t.linha(450, 0, 522, 112, cor=LARANJA, esp=20)
    t.linha(630, 0, 558, 112, cor=VERMELHO, esp=20)
    t.caixa(376, 108, 704, 494, cor=t.fundo, contorno=t.traco, raio=24)
    t.caixa(496, 132, 584, 150, cor=t.traco, raio=9)
    t.circulo(466, 226, 42, cor=AMBAR)
    t.linha(536, 208, 652, 208, esp=9)
    t.linha(536, 246, 612, 246, esp=9)
    bits = ("1110111", "1010101", "1110111", "0001000", "1110110", "1010011", "1110101")
    for j, linha in enumerate(bits):
        for i, b in enumerate(linha):
            if b == "1":
                t.caixa(463 + i * 22, 306 + j * 22, 484 + i * 22, 327 + j * 22, cor=t.traco, raio=2)
    for lado in (-1, 1):
        x = 540 + lado * 318
        t.circulo(x, 300, 74, cor=LARANJA if lado < 0 else AMBAR)
        t.linha(x - 32, 302, x - 8, 328, x + 36, 274, cor="#FFFFFF", esp=13)


def _pedidos(t):
    t.caixa(196, 60, 416, 474, cor=t.fundo, contorno=t.traco, raio=30)
    for n, cor in enumerate((LARANJA, AMBAR, VERMELHO)):
        y = 108 + n * 100
        t.caixa(224, y, 296, y + 72, cor=cor, raio=12)
        t.linha(318, y + 22, 384, y + 22, esp=6)
        t.linha(318, y + 50, 356, y + 50, esp=6)
    t.caixa(224, 412, 388, 446, cor=LARANJA, raio=17)
    t.linha(456, 266, 548, 266, cor=AMBAR, esp=10)
    t.linha(520, 238, 550, 266, 520, 294, cor=AMBAR, esp=10)
    t.caixa(590, 92, 890, 330, cor=t.fundo, contorno=t.traco, raio=16)
    for n in range(3):
        x = 616 + n * 86
        t.caixa(x, 120, x + 72, 302, cor=(VERMELHO, LARANJA, AMBAR)[n], raio=9)
        for k in range(3):
            t.linha(x + 14, 148 + k * 30, x + (58 if k < 2 else 38), 148 + k * 30, cor="#FFFFFF", esp=5)
    t.linha(740, 334, 740, 408)
    t.linha(590, 412, 890, 412)
    t.linha(560, 470, 920, 470)


def _energia(t):
    t.circulo(340, 270, 172, cor=LARANJA)
    t.poligono(368, 134, 252, 294, 330, 294, 306, 408, 430, 240, 350, 240, cor="#FFFFFF")
    t.circulo(740, 270, 172, contorno=t.traco, esp=9)
    for n in range(6):
        a = math.radians(n * 60 + 30)
        cx, sy = math.cos(a), math.sin(a)
        t.linha(740, 270, 740 + 122 * cx, 270 + 122 * sy, cor=AMBAR, esp=11)
        for desvio in (-.7, .7):
            t.linha(740 + 78 * cx, 270 + 78 * sy, 740 + 78 * cx + 36 * math.cos(a + desvio), 270 + 78 * sy + 36 * math.sin(a + desvio),
                    cor=AMBAR, esp=9)


FIGURAS = {"Painel de LED": _led, "Totens": _totem, "Som": _som, "Iluminação": _luz, "Estrutura e palco": _estrutura,
           "Internet": _internet, "Fila de atendimento": _filas, "Crachá": _cracha, "Pedidos": _pedidos,
           "Energia e clima": _energia}


def _figura(nome: str, cor: str) -> Image.Image:
    _, fundo, *_, traco = CORES[cor]
    img = Image.new("RGB", (LADO * NITIDEZ, ALTO * NITIDEZ), fundo)
    FIGURAS[nome](_Traco(img, traco, fundo))
    return img.resize((LADO, ALTO), Image.Resampling.LANCZOS)


# ------------------------------------------------------------ texto
def _quebrar(texto: str, fonte, largura: int) -> list:
    linhas = []
    for palavra in texto.split():
        junto = f"{linhas[-1]} {palavra}" if linhas else palavra
        if linhas and fonte.getlength(junto) <= largura:
            linhas[-1] = junto
        else:
            linhas.append(palavra)
    return linhas


def _caber(texto: str, peso: str, tamanhos, largura: int, max_linhas: int) -> tuple:
    """(fonte, linhas) no maior tamanho em que o texto cabe."""
    for tamanho in tamanhos:
        fonte = _fonte(peso, tamanho)
        linhas = _quebrar(texto, fonte, largura)
        if len(linhas) <= max_linhas and all(fonte.getlength(li) <= largura for li in linhas):
            for menor in range(largura - 20, largura // 2, -20):        # linhas de tamanho parecido, sem palavra solta no fim
                outras = _quebrar(texto, fonte, menor)
                if len(outras) > len(linhas) or any(fonte.getlength(li) > menor for li in outras):
                    break
                linhas = outras
            return fonte, linhas
    raise ValueError("O texto não cabe na arte. Use palavras ou frases mais curtas.")


def gerar(material: dict, empresa: str, contato: str, foto=None) -> Image.Image:
    """material: servico, chamada, apoio, figura e cor. foto: caminho de uma imagem, que entra no lugar da figura."""
    fundo, _, titulo, texto, destaque, _ = CORES[material["cor"]]
    img = Image.new("RGB", (LADO, LADO), fundo)
    if foto:
        with Image.open(foto) as f:
            img.paste(ImageOps.fit(f.convert("RGB"), (LADO, ALTO), Image.Resampling.LANCZOS))
    else:
        img.paste(_figura(material["figura"], material["cor"]))
    d, largura = ImageDraw.Draw(img), LADO - 2 * MARGEM
    d.rectangle([0, ALTO, LADO, ALTO + 7], fill=LARANJA)
    d.text((MARGEM, 588), f"/ {material['servico']}", font=_caber(material["servico"], "SemiBold", (30, 26, 22), largura - 30, 1)[0],
           fill=destaque)
    fonte, linhas = _caber(material["chamada"], "Bold", (82, 74, 66, 58, 50), largura, 2)
    y = 634
    for linha in linhas:
        d.text((MARGEM, y), linha, font=fonte, fill=titulo)
        y += round(fonte.size * 1.08)
    if material["apoio"]:
        fonte, linhas = _caber(material["apoio"], "Regular", (36, 33, 30), largura, 3)
        y += 22
        for linha in linhas:
            d.text((MARGEM, y), linha, font=fonte, fill=texto)
            y += round(fonte.size * 1.3)
    _rodape(img, d, empresa, contato, titulo, texto)
    return img


def _rodape(img, d, empresa, contato, titulo, texto):
    meio, x = LADO - 62, MARGEM
    d.line([MARGEM, LADO - 112, LADO - MARGEM, LADO - 112], fill=texto, width=1)
    with Image.open(paths.ASSETS / "simbolo.png") as s:
        s = s.convert("RGBA")
        s.thumbnail((52, 52), Image.Resampling.LANCZOS)
        img.paste(s, (x, meio - s.height // 2), s)
        x += s.width + 16
    livre = LADO - 2 * MARGEM - (x - MARGEM) - 30
    if contato:
        fonte = _caber(contato, "Medium", (30, 27, 24, 21, 18), round(livre * .6), 1)[0]
        d.text((LADO - MARGEM, meio), contato, font=fonte, fill=texto, anchor="rm")
        livre -= round(fonte.getlength(contato))
    if empresa:
        fonte = _fonte("SemiBold", 30)
        while fonte.getlength(empresa) > livre and fonte.size > 18:
            fonte = _fonte("SemiBold", fonte.size - 2)
        while fonte.getlength(empresa) > livre:
            empresa = empresa[:-2].rstrip() + "…"
        d.text((x, meio), empresa, font=fonte, fill=titulo, anchor="lm")
