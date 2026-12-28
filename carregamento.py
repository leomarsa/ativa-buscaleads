"""Tela de carregamento da abertura. Acompanha as etapas reais da inicialização."""
import tkinter as tk
from tkinter import font as tkfont

import estilo as E
import ui_icons as UI

LARGURA, ALTURA, MARGEM = 640, 340, 48          # a 96 dpi; multiplicados pela escala do Windows


def nome_programa(canvas, x, y, tamanho):
    """Escreve o nome do programa. x: esquerda; y: meio da linha; tamanho: em pixels."""
    t = canvas.create_text(x, y, text="ativa", fill=E.MARINHO, anchor="w", font=(E.FONTE_TITULO, -tamanho))
    canvas.create_text(canvas.bbox(t)[2], y, text="BuscaLEADs", fill=E.MARINHO, anchor="w", font=(E.FONTE_LEVE, -tamanho))


class TelaCarregamento(tk.Toplevel):
    def __init__(self, raiz, versao):
        super().__init__(raiz, bg=E.FUNDO, cursor="watch")
        self.withdraw()
        self.overrideredirect(True)
        s = max(1.0, min(3.0, self.winfo_fpixels("1i") / 96))

        def px(v):
            return round(v * s)

        w, h, x = px(LARGURA), px(ALTURA), px(MARGEM)
        c = self.c = tk.Canvas(self, width=w, height=h, bg=E.FUNDO, highlightthickness=1, highlightbackground=E.BORDA)
        c.pack()
        self._logo = UI.marca(self, px(52))
        c.create_image(x, px(MARGEM), image=self._logo, anchor="nw")
        nome_programa(c, x + px(66), px(MARGEM + 26), px(32))
        c.create_text(x, px(156), text="Carregando o sistema", fill=E.TEXTO, anchor="nw", font=(E.FONTE_TITULO, -px(24)))
        self.texto = c.create_text(x, px(190), fill=E.TEXTO_SUAVE, anchor="nw", font=(E.FONTE, -px(16)))
        fonte = tkfont.Font(self, (E.FONTE, -px(16), "bold"))
        self.pct = c.create_text(w - x, h - px(74), fill=E.TEXTO, anchor="e", font=fonte)
        self.x0, self.x1, self.y, self.grossura = x + px(3), w - x - fonte.measure("100%") - px(20), h - px(74), px(6)
        c.create_line(self.x0, self.y, self.x1, self.y, fill="#E4E1DA", width=self.grossura, capstyle="round")
        self.barra = c.create_line(self.x0, self.y, self.x0, self.y, fill=E.LARANJA_ATIVA, width=self.grossura, capstyle="round")
        c.create_text(w - x, h - px(26), text=f"Versão {versao}", fill=E.TEXTO_SUAVE, anchor="e", font=(E.FONTE, -px(13)))
        self.geometry(f"{w}x{h}+{(self.winfo_screenwidth() - w) // 2}+{(self.winfo_screenheight() - h) // 2}")
        self.deiconify()
        self.lift()

    def etapa(self, texto, percentual):
        self.c.itemconfigure(self.texto, text=texto)
        self.c.itemconfigure(self.pct, text=f"{percentual}%")
        self.c.coords(self.barra, self.x0, self.y, self.x0 + (self.x1 - self.x0) * percentual / 100, self.y)
        self.update()
