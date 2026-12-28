"""Tela de carregamento da abertura, no layout do AtivaLICITEI. Acompanha as etapas reais da inicialização."""
import tkinter as tk
from tkinter import font as tkfont

import paths

FUNDO, BORDA, DESTAQUE, TRILHA = "#0B1B36", "#1E355A", "#19C2AE", "#26385A"
LARGURA, ALTURA, MARGEM = 600, 320, 44          # a 96 dpi; multiplicados pela escala do Windows


class TelaCarregamento(tk.Toplevel):
    def __init__(self, raiz, versao):
        super().__init__(raiz, bg=FUNDO, cursor="watch")
        self.withdraw()
        self.overrideredirect(True)
        s = max(1.0, min(3.0, self.winfo_fpixels("1i") / 96))

        def px(v):
            return round(v * s)

        w, h, x = px(LARGURA), px(ALTURA), px(MARGEM)
        c = self.c = tk.Canvas(self, width=w, height=h, bg=FUNDO, highlightthickness=1, highlightbackground=BORDA)
        c.pack()
        for dx, cor in ((0, "#14706F"), (px(46), "#10524F")):
            c.create_line(w - px(70) + dx, 0, w - px(150) + dx, px(150), w - px(110) + dx, px(214), fill=cor)
        escala = min((100, 150, 200), key=lambda e: abs(e / 100 - s))
        self._logo = tk.PhotoImage(master=self, file=str(paths.ASSETS / f"logo_carregamento_{escala}.png"))
        c.create_image(x, px(36), image=self._logo, anchor="nw")
        c.create_text(x + self._logo.width() + px(2), px(36) + self._logo.height() * .74, text="BuscaLEADs", fill="#FFFFFF",
                      anchor="sw", font=("Segoe UI Light", -px(30)))
        y = px(48) + self._logo.height()
        c.create_rectangle(x, y, x + px(72), y + px(3), fill=DESTAQUE, outline="")
        c.create_text(x, y + px(30), text="Carregando o sistema", fill="#FFFFFF", anchor="nw", font=("Segoe UI", 20, "bold"))
        self.texto = c.create_text(x, y + px(72), fill="#B4C1D4", anchor="nw", font=("Segoe UI", 11))
        fonte = tkfont.Font(self, ("Segoe UI", 13, "bold"))
        self.pct = c.create_text(w - x, h - px(46), fill="#FFFFFF", anchor="e", font=fonte)
        self.x0, self.x1, self.y0, self.y1 = x, w - x - fonte.measure("100%") - px(18), h - px(50), h - px(43)
        c.create_rectangle(self.x0, self.y0, self.x1, self.y1, fill=TRILHA, outline="")
        self.barra = c.create_rectangle(self.x0, self.y0, self.x0, self.y1, fill=DESTAQUE, outline="")
        c.create_text(w - px(10), h - px(8), text=f"v{versao}", fill="#5D7091", anchor="se", font=("Segoe UI", 8))
        self.geometry(f"{w}x{h}+{(self.winfo_screenwidth() - w) // 2}+{(self.winfo_screenheight() - h) // 2}")
        self.deiconify()
        self.lift()

    def etapa(self, texto, percentual):
        self.c.itemconfigure(self.texto, text=texto)
        self.c.itemconfigure(self.pct, text=f"{percentual}%")
        self.c.coords(self.barra, self.x0, self.y0, self.x0 + (self.x1 - self.x0) * percentual / 100, self.y1)
        self.update()
