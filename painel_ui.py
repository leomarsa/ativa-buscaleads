"""Peças visuais do WhatsApp Connect e do Dashboard, reaproveitadas do AtivaLICITEI e na identidade da Ativa."""
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

import estilo as E
import ui_icons as UI

VERDE, AMARELO, CINZA = E.POSITIVO, "#D98A00", "#8D979F"
SELOS = {  # tipo -> (fundo, texto, ponto)
    "ok": ("#DDEFE5", "#14553A", VERDE),
    "erro": ("#F9DFE2", "#8E1223", E.NEGATIVO),
    "alerta": ("#FBE8C6", "#744500", AMARELO),
    "neutro": (E.MARFIM_ESCURO, E.TEXTO_SUAVE, CINZA),
    "info": (E.ITEM_ATIVO, E.TERRACOTA_ESCURO, E.TERRACOTA),
}


# ------------------------------------------------------------ peças
def rotulo(pai, texto):
    return tk.Label(pai, text=texto, bg=E.BRANCO, fg=E.TEXTO, font=E.F_NEGRITO, anchor="w")


class Selo(tk.Label):
    """Selo arredondado com ponto colorido."""

    def __init__(self, pai, fundo=E.FUNDO):
        super().__init__(pai, bg=fundo, bd=0, font=E.F_NEGRITO_PEQUENA, compound="center")

    def definir(self, texto, tipo):
        from PIL import Image, ImageDraw, ImageTk
        fundo, cor, ponto = SELOS[tipo]
        s = UI.escala(self)
        larg, alt = round(tkfont.Font(self, E.F_NEGRITO_PEQUENA).measure(texto) + 38 * s), round(25 * s)
        img = Image.new("RGBA", (larg * 4, alt * 4))
        d, k = ImageDraw.Draw(img), 4 * s
        d.rounded_rectangle((0, 0, larg * 4 - 1, alt * 4 - 1), alt * 2, fill=fundo)
        d.ellipse((11 * k, alt * 2 - 3.5 * k, 18 * k, alt * 2 + 3.5 * k), fill=ponto)
        self._img = ImageTk.PhotoImage(img.resize((larg, alt), Image.Resampling.LANCZOS), master=self)
        self.configure(image=self._img, text="    " + texto, fg=cor)


class CampoIcone(ttk.Frame):
    """Campo com ícone à esquerda, texto de exemplo e, para senhas, botão de mostrar."""

    def __init__(self, pai, exemplo, tipo_icone=None, senha=False):
        super().__init__(pai, style="Campo.TFrame", padding=E.FOLGA_CARTAO)
        self.exemplo, self.senha, self._mostrando, self._vazio = exemplo, senha, False, False
        if tipo_icone:
            UI.icone(self, tipo_icone, E.TEXTO_SUAVE, E.BRANCO, 16).pack(side="left", padx=(7, 0))
        self.ent = tk.Entry(self, relief="flat", bd=0, bg=E.BRANCO, font=E.F_NORMAL, insertbackground=E.TEXTO, highlightthickness=0)
        self.ent.pack(side="left", fill="x", expand=True, padx=7, ipady=3)
        if senha:
            olho = UI.icone(self, "olho", E.TEXTO_SUAVE, E.BRANCO, 17)
            olho.configure(cursor="hand2")
            olho.pack(side="right", padx=(0, 8))
            olho.bind("<Button-1>", lambda e: self._alternar())
        self.ent.bind("<FocusIn>", self._entrou)
        self.ent.bind("<FocusOut>", self._saiu)
        self.definir("")

    def _entrou(self, _):
        self.state(["focus"])
        if self._vazio:
            self._vazio = False
            self.ent.delete(0, "end")
            self._aparencia()

    def _saiu(self, _):
        self.state(["!focus"])
        if not self.ent.get():
            self.definir("")

    def _aparencia(self):
        self.ent.configure(fg=E.TEXTO_SUAVE if self._vazio else E.TEXTO,
                           show="•" if self.senha and not self._mostrando and not self._vazio else "")

    def _alternar(self):
        self._mostrando = not self._mostrando
        self._aparencia()

    def valor(self) -> str:
        return "" if self._vazio else self.ent.get().strip()

    def definir(self, texto):
        self._vazio = not texto and self.focus_get() is not self.ent
        self.ent.delete(0, "end")
        self.ent.insert(0, texto or (self.exemplo if self._vazio else ""))
        self._aparencia()


class Rodape(ttk.Frame):
    """Faixa informativa com área de botões à direita."""

    def __init__(self, pai):
        super().__init__(pai, style="Cartao.TFrame", padding=E.FOLGA_CARTAO)
        UI.icone(self, "info", E.TERRACOTA, E.BRANCO, 19).pack(side="left", padx=(12, 9), pady=6)
        self.lb = tk.Label(self, bg=E.BRANCO, fg=E.TEXTO, font=E.F_NORMAL, anchor="w")
        self.lb.pack(side="left", fill="x", expand=True)

    def definir(self, texto):
        self.lb.configure(text=texto)


class AreaRolavel(tk.Frame):
    """Conteúdo que ocupa a altura da janela, com rolagem vertical só quando não cabe."""

    def __init__(self, pai, fundo=E.FUNDO):
        super().__init__(pai, bg=fundo)
        self.canvas = tk.Canvas(self, bg=fundo, highlightthickness=0, bd=0)
        self.barra = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.barra.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        self.corpo = tk.Frame(self.canvas, bg=fundo)
        self._janela = self.canvas.create_window(0, 0, window=self.corpo, anchor="nw")
        self._agendado = self._conferencia = None
        self.canvas.bind("<Configure>", self._ajustar)
        self.canvas.bind("<Map>", self._agendar_ajuste, add="+")
        # o corpo tem altura imposta e não avisa quando o conteúdo muda: quem avisa são os widgets de dentro
        self.bind_all("<Configure>", self._mudou, add="+")
        self._roda_id = self.bind_all("<MouseWheel>", self._roda, add="+")

    def _mudou(self, ev):
        if str(ev.widget).startswith(str(self.corpo)):
            self._agendar_ajuste()

    def _agendar_ajuste(self, _=None):
        if self._agendado is None:
            self._agendado = E.agendar(self, 10, self._ajustar)

    def _conferir(self):
        """O Tk não redimensiona o conteúdo de uma tela escondida: ao voltar a ela, a medida nova é imposta de novo."""
        self._conferencia = None
        largura = self.canvas.winfo_width()
        if self.corpo.winfo_ismapped() and self.corpo.winfo_width() != largura and largura > 1:
            self.canvas.itemconfigure(self._janela, width=largura - 1)
            self.canvas.update_idletasks()
            self._ajustar()

    def _ajustar(self, _=None):
        self._agendado = None
        if self._conferencia is None:
            self._conferencia = E.agendar(self, 60, self._conferir)
        largura, altura = self.canvas.winfo_width(), max(self.corpo.winfo_reqheight(), self.winfo_height())
        self.canvas.itemconfigure(self._janela, width=largura, height=altura)
        self.canvas.configure(scrollregion=(0, 0, largura, altura))
        if altura > self.winfo_height():
            self.barra.grid(row=0, column=1, sticky="ns")
        else:
            self.barra.grid_remove()
            self.canvas.yview_moveto(0)

    def _roda(self, ev):
        try:
            if not self.winfo_ismapped() or not self.barra.winfo_ismapped():
                return
            w = ev.widget
            while w is not self:
                if isinstance(w, (ttk.Treeview, tk.Text, tk.Listbox, ttk.Combobox)) or w is None:
                    return
                w = w.master
            self.canvas.yview_scroll(int(-ev.delta / 120), "units")
        except (tk.TclError, AttributeError):       # tela já fechada, ou lista suspensa do Combobox
            pass
