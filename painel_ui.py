"""Peças visuais do WhatsApp Connect e do Dashboard, reaproveitadas do AtivaLICITEI e desenhadas em Canvas."""
import tkinter as tk
from tkinter import ttk

import estilo as E
from componentes import painel

VERDE, VERDE_CLARO, AMARELO = "#16A34A", "#DCFCE7", "#F59E0B"
CINZA, FAIXA = "#94A3B8", "#EEF2F6"
SELOS = {  # tipo -> (fundo, texto, ponto)
    "ok": (VERDE_CLARO, "#166534", VERDE),
    "erro": ("#FEE2E2", "#991B1B", E.NEGATIVO),
    "alerta": ("#FEF3C7", "#92400E", AMARELO),
    "neutro": ("#E2E8F0", "#334155", "#64748B"),
    "info": ("#DBEAFE", "#1E40AF", "#2563EB"),
}


# ------------------------------------------------------------ ícones
def icone_whatsapp(cv, x, y, r, cor=VERDE, fundo=E.BRANCO):
    """Balão de conversa com telefone, sem reproduzir a marca."""
    esp = max(2, r // 6)
    cv.create_oval(x - r, y - r, x + r, y + r, outline=cor, width=esp)
    cv.create_polygon(x - r * .75, y + r * .55, x - r * 1.05, y + r * 1.05, x - r * .25, y + r * .9, fill=fundo, outline="")
    cv.create_line(x - r * .72, y + r * .6, x - r, y + r, x - r * .3, y + r * .88, fill=cor, width=esp)
    k = r * .42                                                 # fone na diagonal: cabo curvo e duas pontas grossas
    cv.create_line(x - k, y - k * .7, x - k * .75, y + k * .75, x + k * .7, y + k, fill=cor, width=max(2, r // 5), smooth=True)
    grossa = max(3, round(r * .34))
    cv.create_line(x - k, y - k, x - k * .72, y - k * .3, fill=cor, width=grossa)
    cv.create_line(x + k * .3, y + k * .72, x + k, y + k, fill=cor, width=grossa)


def icone(pai, tipo, tam=22, cor="#334155", fundo=E.BRANCO) -> tk.Canvas:
    cv = tk.Canvas(pai, width=tam, height=tam, bg=fundo, highlightthickness=0, bd=0)
    m, w, t = tam / 2, max(1.6, tam / 14), tam
    if tipo == "servidor":
        for y in (t * .16, t * .52):
            cv.create_rectangle(t * .14, y, t * .86, y + t * .3, outline=cor, width=w)
            cv.create_oval(t * .24, y + t * .12, t * .3, y + t * .18, fill=cor, outline=cor)
    elif tipo == "camadas":
        for y in (t * .22, t * .4, t * .58):
            cv.create_polygon(m, y, t * .88, y + t * .16, m, y + t * .32, t * .12, y + t * .16, outline=cor, fill=fundo, width=w)
    elif tipo == "whatsapp":
        icone_whatsapp(cv, m, m - t * .04, t * .36, cor, fundo)
    elif tipo == "link":
        cv.create_oval(t * .12, t * .38, t * .56, t * .7, outline=cor, width=w)
        cv.create_oval(t * .44, t * .3, t * .88, t * .62, outline=cor, width=w)
    elif tipo == "cadeado":
        cv.create_arc(t * .3, t * .12, t * .7, t * .6, start=0, extent=180, style="arc", outline=cor, width=w)
        for x in (t * .3, t * .7):
            cv.create_line(x, t * .36, x, t * .46, fill=cor, width=w)
        cv.create_rectangle(t * .2, t * .46, t * .8, t * .88, outline=cor, width=w)
    elif tipo == "info":
        cv.create_oval(t * .12, t * .12, t * .88, t * .88, outline=cor, width=w)
        cv.create_line(m, t * .44, m, t * .72, fill=cor, width=w)
        cv.create_oval(m - 1.5, t * .28, m + 1.5, t * .34, fill=cor, outline=cor)
    else:
        raise ValueError(tipo)
    return cv


def desenhar_celular(cv, x, y, alt=110, cor="#334155"):
    lar = alt * .58
    cv.create_rectangle(x - lar / 2, y - alt / 2, x + lar / 2, y + alt / 2, outline=cor, width=4)
    cv.create_line(x - 8, y - alt / 2 + 9, x + 8, y - alt / 2 + 9, fill=cor, width=3)
    icone_whatsapp(cv, x, y - 2, alt * .17, cor, FAIXA)


# ------------------------------------------------------------ peças
def cartao(pai, titulo, tipo_icone) -> tuple:
    """(cartão, corpo) com ícone e título."""
    c = painel(pai)
    cab = tk.Frame(c, bg=E.BRANCO)
    cab.pack(fill="x", padx=12, pady=(10, 6))
    icone(cab, tipo_icone, 22, "#102B49").pack(side="left", padx=(0, 10))
    tk.Label(cab, text=titulo, bg=E.BRANCO, fg=E.TEXTO, font=E.F_TITULO).pack(side="left")
    corpo = tk.Frame(c, bg=E.BRANCO)
    corpo.pack(fill="both", expand=True, padx=12, pady=(0, 12))
    return c, corpo


def rotulo(pai, texto):
    return tk.Label(pai, text=texto, bg=E.BRANCO, fg=E.TEXTO, font=E.F_NEGRITO, anchor="w")


class Selo(tk.Canvas):
    """Selo arredondado com ponto colorido."""

    def __init__(self, pai, fundo=E.FUNDO):
        super().__init__(pai, height=28, bg=fundo, highlightthickness=0, bd=0)

    def definir(self, texto, tipo):
        fundo, cor, ponto = SELOS[tipo]
        self.delete("all")
        t = self.create_text(26, 14, text=texto, font=E.F_NORMAL, fill=cor, anchor="w")
        larg = self.bbox(t)[2] + 12
        self.configure(width=larg + 2)
        for x in (1, larg - 24):
            self.create_oval(x, 2, x + 24, 26, fill=fundo, outline=fundo)
        self.create_rectangle(13, 2, larg - 12, 26, fill=fundo, outline=fundo)
        self.create_oval(12, 10, 20, 18, fill=ponto, outline=ponto)
        self.tag_raise(t)


class CampoIcone(tk.Frame):
    """Campo com ícone à esquerda, texto de exemplo e, para senhas, botão de mostrar."""

    def __init__(self, pai, exemplo, tipo_icone=None, senha=False):
        super().__init__(pai, bg=E.BRANCO, highlightbackground="#CBD5E1", highlightthickness=1)
        self.exemplo, self.senha, self._mostrando, self._vazio = exemplo, senha, False, False
        if tipo_icone:
            icone(self, tipo_icone, 20, "#64748B").pack(side="left", padx=(10, 2))
        self.ent = tk.Entry(self, relief="flat", bd=0, bg=E.BRANCO, font=(E.FONTE, 11), insertbackground=E.TEXTO,
                            highlightthickness=0)
        self.ent.pack(side="left", fill="x", expand=True, padx=8, ipady=6)
        if senha:
            olho = tk.Label(self, text="👁", bg=E.BRANCO, fg="#475569", font=(E.FONTE, 12), cursor="hand2")
            olho.pack(side="right", padx=(0, 10))
            olho.bind("<Button-1>", lambda e: self._alternar())
        self.ent.bind("<FocusIn>", self._entrou)
        self.ent.bind("<FocusOut>", self._saiu)
        self.definir("")

    def _entrou(self, _):
        self.configure(highlightbackground=E.VERDE_PETROLEO)
        if self._vazio:
            self._vazio = False
            self.ent.delete(0, "end")
            self._aparencia()

    def _saiu(self, _):
        self.configure(highlightbackground="#CBD5E1")
        if not self.ent.get():
            self.definir("")

    def _aparencia(self):
        self.ent.configure(fg=CINZA if self._vazio else E.TEXTO,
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


class Rodape(tk.Frame):
    """Faixa informativa com área de botões à direita."""

    def __init__(self, pai):
        super().__init__(pai, bg=FAIXA, highlightbackground=E.BORDA, highlightthickness=1)
        icone(self, "info", 22, fundo=FAIXA).pack(side="left", padx=(14, 10), pady=10)
        self.lb = tk.Label(self, bg=FAIXA, fg="#334155", font=E.F_NORMAL, anchor="w")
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
