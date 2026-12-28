"""Avisos e perguntas no visual do programa. Mesmas funções do tkinter.messagebox, mais pedir_texto."""
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

import estilo as E

CORES = {"info": E.TERRACOTA, "pergunta": E.TERRACOTA, "warning": E.AMBAR, "error": E.NEGATIVO}
LINHAS_MAX = 16


class Dialogo(tk.Toplevel):
    """Janela modal. botoes: (texto, valor, estilo), da esquerda para a direita; o último é o principal. O valor fica em resposta."""

    def __init__(self, titulo, mensagem, parent, icone, botoes, ao_fechar):
        pai = (parent or tk._get_default_root()).winfo_toplevel()
        super().__init__(pai, bg=E.FUNDO)
        self.withdraw()
        self.pai, self.resposta, self.campo = pai, ao_fechar, None
        self.title(titulo)
        self.resizable(False, False)
        if pai.winfo_viewable():
            self.transient(pai)
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.bind("<Escape>", lambda e: self.destroy())
        self.miolo = tk.Frame(self, bg=E.BRANCO, padx=22, pady=18)
        self.miolo.pack(fill="both", expand=True)
        self.miolo.columnconfigure(1, weight=1)
        if icone:
            import ui_icons as UI
            UI.icone(self.miolo, {"error": "erro", "warning": "alerta", "pergunta": "pergunta"}.get(icone, "info"), CORES[icone], E.BRANCO,
                     28).grid(row=0, column=0, rowspan=2, sticky="n", padx=(0, 16))
        tk.Label(self.miolo, text=titulo, bg=E.BRANCO, fg=E.TEXTO, font=E.F_TITULO, anchor="w").grid(row=0, column=1, sticky="w")
        self._mensagem(mensagem)
        tk.Frame(self, bg=E.BORDA, height=1).pack(fill="x")
        pe = ttk.Frame(self, padding=(16, 10))
        pe.pack(fill="x")
        self.botoes = {}
        for texto, valor, estilo in reversed(botoes):
            b = ttk.Button(pe, text=texto, style=estilo, command=lambda v=valor: self.responder(v), width=max(9, len(texto) + 1))
            b.pack(side="right", padx=(8, 0))
            b.bind("<Return>", lambda e, v=valor: self.responder(v))
            self.botoes[valor] = b
        self.foco = self.botoes[botoes[-1][1]]

    def _mensagem(self, texto):
        largura = round(430 * max(1.0, self.winfo_fpixels("1i") / 96))
        lb = tk.Label(self.miolo, text=texto, bg=E.BRANCO, fg=E.TEXTO, font=E.F_NORMAL, justify="left", anchor="nw", wraplength=largura)
        lb.grid(row=1, column=1, sticky="nw", pady=(6, 0))
        self.update_idletasks()
        linha = tkfont.Font(self, E.F_NORMAL).metrics("linespace")
        if lb.winfo_reqheight() <= linha * LINHAS_MAX:
            return
        lb.destroy()                    # texto longo, como o de uma mensagem: rola em vez de sair da tela
        q = tk.Frame(self.miolo, bg=E.BRANCO)
        q.grid(row=1, column=1, sticky="nsew", pady=(6, 0))
        tx = E.area_texto(q, width=60, height=LINHAS_MAX)
        tx.insert("1.0", texto)
        tx.configure(state="disabled")
        barra = ttk.Scrollbar(q, orient="vertical", command=tx.yview)
        tx.configure(yscrollcommand=barra.set)
        tx.pack(side="left")
        barra.pack(side="left", fill="y")

    def responder(self, valor):
        self.resposta = valor
        self.destroy()
        return "break"

    def perguntar(self):
        """Mostra e espera. A janela que estava em primeiro plano volta a ter o controle no fim."""
        anterior = self.grab_current()
        pai = self.pai if self.pai.winfo_viewable() else None
        E.centralizar(self, pai)
        self.deiconify()
        self.lift()
        self.wait_visibility()
        self.grab_set()
        self.foco.focus_force()
        self.wait_window()
        try:
            if anterior is not None and anterior.winfo_exists():
                anterior.grab_set()
                anterior.focus_set()
        except tk.TclError:             # a janela de trás também fechou
            pass
        return self.resposta


def _aviso(titulo, mensagem, parent, icone):
    if icone in ("error", "warning"):
        (parent or tk._get_default_root()).bell()
    Dialogo(titulo, mensagem, parent, icone, (("OK", "ok", "Accent.TButton"),), "ok").perguntar()
    return "ok"


def showinfo(title=None, message=None, parent=None, **_):
    return _aviso(title, message, parent, "info")


def showwarning(title=None, message=None, parent=None, **_):
    return _aviso(title, message, parent, "warning")


def showerror(title=None, message=None, parent=None, **_):
    return _aviso(title, message, parent, "error")


def askyesno(title=None, message=None, parent=None, icon="pergunta", **_) -> bool:
    """Fechar a janela ou apertar Esc vale como Não."""
    return Dialogo(title, message, parent, icon, (("Não", False, "TButton"), ("Sim", True, "Accent.TButton")), False).perguntar()


def askyesnocancel(title=None, message=None, parent=None, icon="pergunta", **_):
    """True, False, ou None ao cancelar, fechar ou apertar Esc."""
    return Dialogo(title, message, parent, icon, (("Cancelar", None, "TButton"), ("Não", False, "TButton"),
                                                  ("Sim", True, "Accent.TButton")), None).perguntar()


def pedir_texto(titulo, rotulo, valor="", parent=None, oculto=False):
    """O texto digitado, ou None se a janela foi fechada sem confirmar."""
    d = Dialogo(titulo, rotulo, parent, "", (("Cancelar", None, "TButton"), ("Continuar", "sim", "Accent.TButton")), None)
    texto = tk.StringVar(d, value=valor)
    d.campo = ttk.Entry(d.miolo, textvariable=texto, width=46, show="•" if oculto else "")
    d.campo.select_range(0, "end")
    d.campo.grid(row=2, column=1, sticky="ew", pady=(6, 0))
    d.campo.bind("<Return>", lambda e: d.responder("sim"))
    d.foco = d.campo
    return texto.get() if d.perguntar() else None
