"""
estilo.py - Identidade visual e pequenos utilitários de interface (Tkinter/TTK).
"""

import os
import subprocess
import sys
import tkinter as tk
from tkinter import messagebox, ttk

# Paleta oficial
AZUL_PETROLEO = "#142D3B"
VERDE_PETROLEO = "#087E83"
VERDE_PETROLEO_ESCURO = "#066A6E"
FUNDO = "#F5F7FA"
BRANCO = "#FFFFFF"
TEXTO = "#243746"
POSITIVO = "#188658"
NEGATIVO = "#DC2626"
# Tons auxiliares discretos
TEXTO_SUAVE = "#6B7C8A"
BORDA = "#DCE3EA"
LINHA_ALTERNADA = "#F2F6F9"
FUNDO_PENDENTE = "#FFF7E6"
FUNDO_NEGATIVO = "#FDECEC"
FUNDO_POSITIVO = "#EAF6EF"
AMARELO = "#C99A06"
LARANJA = "#E46A12"

FONTE = "Segoe UI"
F_NORMAL = (FONTE, 10)
F_NEGRITO = (FONTE, 10, "bold")
F_PEQUENA = (FONTE, 9)
F_TITULO = (FONTE, 12, "bold")


def aplicar_estilo(root: tk.Tk) -> ttk.Style:
    root.configure(bg=FUNDO)
    root.option_add("*Font", F_NORMAL)
    root.option_add("*TCombobox*Listbox.font", F_NORMAL)
    st = ttk.Style(root)
    st.theme_use("clam")

    st.configure(".", font=F_NORMAL, background=FUNDO, foreground=TEXTO, bordercolor=BORDA)
    st.configure("TFrame", background=FUNDO)
    st.configure("Branco.TFrame", background=BRANCO)
    st.configure("Header.TFrame", background=AZUL_PETROLEO)
    st.configure("TLabel", background=FUNDO, foreground=TEXTO)
    st.configure("Branco.TLabel", background=BRANCO)
    st.configure("Suave.TLabel", foreground=TEXTO_SUAVE, font=F_PEQUENA)
    st.configure("SuaveBranco.TLabel", background=BRANCO, foreground=TEXTO_SUAVE, font=F_PEQUENA)
    st.configure("Titulo.TLabel", font=F_TITULO)
    st.configure("Valor.TLabel", background=BRANCO, font=F_NEGRITO)
    st.configure("TLabelframe", background=FUNDO, bordercolor=BORDA)
    st.configure("TLabelframe.Label", background=FUNDO, foreground=AZUL_PETROLEO, font=F_NEGRITO)
    st.configure("Branco.TLabelframe", background=BRANCO)
    st.configure("Branco.TLabelframe.Label", background=BRANCO, foreground=AZUL_PETROLEO, font=F_NEGRITO)
    st.configure("TRadiobutton", background=FUNDO)
    st.configure("Branco.TRadiobutton", background=BRANCO)
    st.configure("TCheckbutton", background=FUNDO)
    st.configure("Branco.TCheckbutton", background=BRANCO)
    st.map("Branco.TCheckbutton", background=[("disabled", BRANCO), ("active", BRANCO)],
           foreground=[("disabled", TEXTO_SUAVE)])
    st.configure("Progresso.Horizontal.TProgressbar", background=VERDE_PETROLEO, troughcolor="#E3EAF0",
                 bordercolor=BORDA, lightcolor=VERDE_PETROLEO, darkcolor=VERDE_PETROLEO)

    # Botões
    st.configure("TButton", padding=(12, 6), relief="solid", borderwidth=1, background=BRANCO,
                 foreground=TEXTO, bordercolor="#C3CED7", lightcolor=BRANCO, darkcolor=BRANCO, focuscolor=BRANCO)
    st.map("TButton", background=[("active", "#E8EEF3"), ("disabled", FUNDO)])
    st.configure("Accent.TButton", background=VERDE_PETROLEO, foreground=BRANCO, bordercolor=VERDE_PETROLEO,
                 lightcolor=VERDE_PETROLEO, darkcolor=VERDE_PETROLEO, font=F_NEGRITO)
    st.map("Accent.TButton", background=[("active", VERDE_PETROLEO_ESCURO), ("disabled", "#9BBFC1")],
           lightcolor=[("active", VERDE_PETROLEO_ESCURO)], darkcolor=[("active", VERDE_PETROLEO_ESCURO)],
           foreground=[("disabled", BRANCO)])
    st.configure("Perigo.TButton", foreground=NEGATIVO)
    st.configure("Contorno.TButton", foreground=VERDE_PETROLEO, bordercolor=VERDE_PETROLEO, font=F_NEGRITO)
    st.configure("Mini.TButton", padding=(6, 2), font=F_PEQUENA)
    st.configure("Header.TButton", background=VERDE_PETROLEO, foreground=BRANCO,
                 bordercolor=VERDE_PETROLEO, padding=(10, 4))
    st.map("Header.TButton", background=[("active", VERDE_PETROLEO_ESCURO)])

    # Campos
    st.configure("TEntry", fieldbackground=BRANCO, bordercolor=BORDA, padding=4)
    st.map("TEntry", bordercolor=[("focus", VERDE_PETROLEO)], lightcolor=[("focus", VERDE_PETROLEO)])
    st.configure("Erro.TEntry", fieldbackground="#FFF1F1", bordercolor=NEGATIVO)
    st.configure("TCombobox", fieldbackground=BRANCO, background=BRANCO, bordercolor=BORDA, padding=4,
                 arrowcolor=AZUL_PETROLEO)
    st.map("TCombobox", fieldbackground=[("readonly", BRANCO)], foreground=[("disabled", TEXTO_SUAVE), ("readonly", TEXTO)],
           bordercolor=[("focus", VERDE_PETROLEO)])

    # Abas
    st.configure("TNotebook", background=FUNDO, bordercolor=BORDA)
    st.configure("TNotebook.Tab", padding=(14, 6), background="#E6ECF1", foreground=TEXTO)
    st.map("TNotebook.Tab", background=[("selected", BRANCO)], foreground=[("selected", AZUL_PETROLEO)])

    # Tabela
    st.configure("Treeview", background=BRANCO, fieldbackground=BRANCO, foreground=TEXTO,
                 rowheight=28, bordercolor=BORDA, font=F_NORMAL)
    st.map("Treeview", background=[("selected", VERDE_PETROLEO)], foreground=[("selected", BRANCO)])
    st.configure("Treeview.Heading", background=AZUL_PETROLEO, foreground=BRANCO,
                 font=(FONTE, 9, "bold"), relief="flat", padding=(6, 6))
    st.map("Treeview.Heading", background=[("active", "#1E4054")])
    return st


def centralizar(janela: tk.Toplevel, pai=None, largura=None, altura=None):
    janela.update_idletasks()
    w = largura or janela.winfo_reqwidth()
    h = altura or janela.winfo_reqheight()
    from responsive_layout import area_util
    ox, oy, sw, sh = area_util(pai or janela)
    w, h = max(200, min(w, sw - 32)), max(160, min(h, sh - 68))
    if pai is not None and pai.winfo_viewable():
        x = pai.winfo_rootx() + (pai.winfo_width() - w) // 2
        y = pai.winfo_rooty() + (pai.winfo_height() - h) // 2
    else:
        x, y = ox + (sw - w) // 2, oy + (sh - h) // 2
    janela.geometry(f"{w}x{h}+{max(ox, min(x, ox+sw-w))}+{max(oy, min(y, oy+sh-h))}")
    agendar(janela, 0, lambda: adaptar_rotulos(janela))


def adaptar_rotulos(widget):
    """Ajusta textos largos à largura real do seu contêiner, sem truncar conteúdo."""
    for filho in widget.winfo_children():
        if isinstance(filho, (tk.Label, ttk.Label)):
            try:
                base = int(filho.cget("wraplength") or 0)
                if base >= 600 and not getattr(filho, "_ativa_wrap", False):
                    filho._ativa_wrap = True
                    def ajustar(ev=None, w=filho, limite=base, pai=widget):
                        if w.winfo_exists() and pai.winfo_width() > 100:
                            w.configure(wraplength=min(limite, max(100, pai.winfo_width()-36)))
                    widget.bind("<Configure>", ajustar, add="+")
                    ajustar()
            except (ValueError, tk.TclError):
                pass
        elif not isinstance(filho, tk.Toplevel):
            adaptar_rotulos(filho)


def agendar(widget, atraso, callback):
    """Agenda no Tk e cancela automaticamente ao destruir o widget."""
    if not hasattr(widget, "_ativa_agendamentos"):
        widget._ativa_agendamentos = set()
        def ao_destruir(evento):
            if evento.widget is widget:
                for ident in tuple(widget._ativa_agendamentos):
                    try:
                        widget.after_cancel(ident)
                    except tk.TclError:
                        pass
                widget._ativa_agendamentos.clear()
        widget.bind("<Destroy>", ao_destruir, add="+")
    def executar():
        widget._ativa_agendamentos.discard(ident)
        if widget.winfo_exists():
            callback()
    ident = widget.after(atraso, executar)
    widget._ativa_agendamentos.add(ident)
    return ident


def cancelar_agendamentos(widget):
    """Cancela callbacks Tcl registrados pelo widget e seus descendentes."""
    try:
        comandos = {}
        pendentes = [widget]
        while pendentes:
            atual = pendentes.pop()
            comandos.update({nome: atual for nome in (getattr(atual, "_tclCommands", None) or ())})
            pendentes.extend(atual.winfo_children())
        for ident in widget.tk.splitlist(widget.tk.call("after", "info")):
            try:
                info = widget.tk.splitlist(widget.tk.call("after", "info", ident))
                if info and info[0] in comandos:
                    comandos[info[0]].after_cancel(ident)
            except tk.TclError:
                pass
    except tk.TclError:
        pass


def confirmar(pai, titulo, mensagem) -> bool:
    return messagebox.askyesno(titulo, mensagem, parent=pai, icon="warning")


def erro(pai, mensagem, titulo="Verifique os dados"):
    messagebox.showerror(titulo, mensagem, parent=pai)


def info(pai, mensagem, titulo="AtivaBuscaLEADs"):
    messagebox.showinfo(titulo, mensagem, parent=pai)


def tabela_com_rolagem(parent, colunas, alturas=12, ocultaveis=(), **kw):
    """Treeview que ajusta as colunas à largura da janela e só mostra barra de rolagem quando falta espaço."""
    quadro = ttk.Frame(parent)
    tv = ttk.Treeview(quadro, columns=[c[0] for c in colunas], show="headings", height=alturas, **kw)
    vs = ttk.Scrollbar(quadro, orient="vertical", command=tv.yview)
    hs = ttk.Scrollbar(quadro, orient="horizontal", command=tv.xview)

    def ao_rolar(barra):
        def mudou(inicio, fim):
            barra.set(inicio, fim)
            (barra.grid_remove if float(inicio) <= 0 and float(fim) >= 1 else barra.grid)()
        return mudou
    tv.configure(yscrollcommand=ao_rolar(vs), xscrollcommand=ao_rolar(hs))
    for chave, titulo, largura, alinh in colunas:
        tv.heading(chave, text=titulo, anchor="center")
        tv.column(chave, width=largura, minwidth=40, anchor=alinh, stretch=False)
    tv.grid(row=0, column=0, sticky="nsew")
    vs.grid(row=0, column=1, sticky="ns")
    hs.grid(row=1, column=0, sticky="ew")
    quadro.rowconfigure(0, weight=1)
    quadro.columnconfigure(0, weight=1)
    tv.tag_configure("par", background=BRANCO)
    tv.tag_configure("impar", background=LINHA_ALTERNADA)
    AjusteColunas(tv, colunas, ocultaveis)
    return quadro, tv


class AjusteColunas:
    """Distribui a largura entre as colunas de texto. Quem muda uma coluna com o mouse fica com as larguras que escolheu.

    Se nem assim couber, somem as colunas ocultáveis, na ordem dada, e só depois aparece a barra.
    """
    MINIMO = 0.6                # abaixo de 60% da largura normal o texto fica ilegível
    FIXAS = ("telefone", "numero", "data")

    def __init__(self, tv, colunas, ocultaveis):
        self.tv, self.aplicadas, self.ocultaveis = tv, {}, ocultaveis
        s = max(1.0, tv.winfo_fpixels("1i") / 96)
        self.base = {c: round(largura * s) for c, _, largura, _ in colunas}
        self.flexiveis = [c for c, _, _, alinhamento in colunas if alinhamento == "w" and c not in self.FIXAS]
        tv.bind("<Configure>", self._ajustar, add="+")

    def _ajustar(self, ev):
        atuais = {c: self.tv.column(c, "width") for c in self.base}
        if ev.width < 50 or self.aplicadas and atuais != self.aplicadas:
            return
        fixo = sum(v for c, v in self.base.items() if c not in self.flexiveis)
        visiveis = list(self.base)
        for c in ("", *self.ocultaveis):
            if c:
                visiveis.remove(c)
            normal = sum(self.base[c] for c in visiveis if c in self.flexiveis)
            if fixo + normal * self.MINIMO <= ev.width - 4:
                break
        if tuple(self.tv.cget("displaycolumns")) != tuple(visiveis):
            self.tv.configure(displaycolumns=visiveis)
        fator = max(self.MINIMO, (ev.width - 4 - fixo) / normal) if normal else 1
        self.aplicadas = {c: int(v * fator) if c in self.flexiveis else v for c, v in self.base.items()}
        for c, v in self.aplicadas.items():
            self.tv.column(c, width=v)


def abrir_no_sistema(caminho):
    """Abre arquivo/pasta com o programa padrão do sistema operacional."""
    if sys.platform.startswith("win"):
        os.startfile(caminho)  # noqa: S606
    elif sys.platform == "darwin":
        subprocess.Popen(["open", caminho])
    else:
        subprocess.Popen(["xdg-open", caminho])
