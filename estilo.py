"""
estilo.py - Identidade visual e pequenos utilitários de interface (Tkinter/TTK).
"""

import os
import subprocess
import sys
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

import fontes

# Paleta do portal da Ativa Soluções Tech
FUNDO = "#F7F5F0"               # marfim: telas e menu
BRANCO = "#FFFFFF"              # cartões, campos e tabelas
MARFIM_ESCURO = "#EEECE7"       # cabeçalho de tabela e colunas do funil
NOITE = TEXTO = "#192532"
TEXTO_SUAVE = "#4A5560"
TERRACOTA = "#AA3E17"           # ação principal, ícones e item ativo
TERRACOTA_ESCURO = "#8C3212"
LARANJA_ATIVA = "#F36B27"       # só barras: não tem contraste para texto
MARINHO = "#13284A"             # só o nome do programa
POSITIVO = "#1C6E47"
NEGATIVO = "#B4182D"
AMBAR = "#8A5200"               # texto de aviso
# Tons auxiliares
BORDA = "#DFDDD6"
BORDA_CAMPO = "#BFC6CD"
LINHA_ALTERNADA = "#FBFAF7"
SELECAO = "#FBE9DF"
SELECAO_TEXTO = "#F6CDB8"
ITEM_ATIVO = "#F3E2D8"
FUNDO_PENDENTE = "#FDF1DC"
FUNDO_NEGATIVO = "#FBEAEC"
FUNDO_POSITIVO = "#E8F3ED"

# Source Sans 3 é menor que a Segoe UI no mesmo corpo, por isso um ponto a mais.
_PROPRIAS = fontes.carregar()
FONTE, FONTE_TITULO, FONTE_LEVE, _MAIS = (("Source Sans 3", "Barlow SemiBold", "Barlow", 1) if _PROPRIAS else
                                         ("Segoe UI", "Segoe UI Semibold", "Segoe UI Light", 0))


def fonte(tamanho: int, *estilo) -> tuple:
    """Fonte de texto. tamanho: em pontos da Segoe UI."""
    return (FONTE, tamanho + _MAIS, *estilo)


def fonte_titulo(tamanho: int) -> tuple:
    return FONTE_TITULO, tamanho


F_NORMAL = fonte(10)
F_NEGRITO = fonte(10, "bold")
F_PEQUENA = fonte(9)
F_NEGRITO_PEQUENA = fonte(9, "bold")
F_TITULO = fonte_titulo(13)
F_PAGINA = fonte_titulo(20)
F_NUMERO = fonte_titulo(18)
FOLGA_CARTAO = 3                # os cantos arredondados do cartão ficam nesta margem
RECUO_CELULA = 8                # espaço entre a borda da célula e o texto, nas tabelas


def aplicar_estilo(root: tk.Tk) -> ttk.Style:
    import visual               # usa as cores deste módulo
    root.configure(bg=FUNDO)
    for classe in ("Label", "Text", "Entry", "Listbox", "Menu"):
        root.option_add(f"*{classe}.font", F_NORMAL)            # os do ttk seguem a densidade, em responsive_layout.py
    # Os campos do ttk não aceitam a fonte do estilo: usam esta, que também muda com a densidade.
    root._fonte_campos = tkfont.Font(root, F_NORMAL, name="AtivaCampos")
    for classe in ("TEntry", "TCombobox", "TSpinbox"):
        root.option_add(f"*{classe}.font", "AtivaCampos")
    for opcao, valor in (("*TCombobox*Listbox.font", "AtivaCampos"), ("*TCombobox*Listbox.background", BRANCO), ("*TCombobox*Listbox.foreground", TEXTO),
                         ("*TCombobox*Listbox.selectBackground", SELECAO), ("*TCombobox*Listbox.selectForeground", TEXTO),
                         ("*Menu.background", BRANCO), ("*Menu.foreground", TEXTO), ("*Menu.activeBackground", SELECAO),
                         ("*Menu.activeForeground", TEXTO), ("*Menu.disabledForeground", "#7C858D"), ("*Menu.relief", "flat"),
                         ("*Menu.borderWidth", 1), ("*Menu.activeBorderWidth", 0), ("*Text.selectBackground", SELECAO_TEXTO),
                         ("*Text.selectForeground", TEXTO), ("*Entry.selectBackground", SELECAO_TEXTO), ("*Entry.selectForeground", TEXTO)):
        root.option_add(opcao, valor)
    return visual.aplicar(root)


def area_texto(pai, **kw) -> tk.Text:
    """Campo de texto com várias linhas, com a mesma borda dos outros campos."""
    return tk.Text(pai, **{**dict(wrap="word", font=F_NORMAL, bg=BRANCO, fg=TEXTO, insertbackground=TEXTO, relief="flat", bd=0, padx=8, pady=6,
                                  highlightthickness=1, highlightbackground=BORDA_CAMPO, highlightcolor=TERRACOTA), **kw})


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
    return messagebox.askyesno(titulo, mensagem, parent=pai)


def erro(pai, mensagem, titulo="Verifique os dados"):
    messagebox.showerror(titulo, mensagem, parent=pai)


def info(pai, mensagem, titulo="AtivaBuscaLEADs"):
    messagebox.showinfo(titulo, mensagem, parent=pai)


def pedir_texto(titulo, rotulo, valor="", parent=None, oculto=False):
    return messagebox.pedir_texto(titulo, rotulo, valor, parent, oculto)


def cartao(pai) -> ttk.Frame:
    """Cartão branco com borda e cantos arredondados."""
    return ttk.Frame(pai, style="Cartao.TFrame", padding=FOLGA_CARTAO)


def tabela_com_rolagem(parent, colunas, alturas=12, ocultaveis=(), moldura=True, **kw):
    """Treeview que ajusta as colunas à largura da janela e só mostra barra de rolagem quando falta espaço.

    moldura: cartão com borda em volta. Dentro de outro cartão, use False.
    """
    quadro = cartao(parent) if moldura else ttk.Frame(parent, style="Branco.TFrame")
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
        tv.heading(chave, text=titulo, anchor=alinh)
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
        visiveis = list(self.base)
        for c in ("", *self.ocultaveis):
            if c:
                visiveis.remove(c)
            fixo = sum(self.base[c] for c in visiveis if c not in self.flexiveis)
            normal = sum(self.base[c] for c in visiveis if c in self.flexiveis)
            if fixo + normal * self.MINIMO <= ev.width:
                break
        if tuple(self.tv.cget("displaycolumns")) != tuple(visiveis):
            self.tv.configure(displaycolumns=visiveis)
        fator = max(self.MINIMO, (ev.width - fixo) / normal) if normal else 1
        self.aplicadas = {c: int(v * fator) if c in self.flexiveis else v for c, v in self.base.items()}
        largas = [c for c in visiveis if c in self.flexiveis]
        if largas:                      # os pixels que sobram do arredondamento
            self.aplicadas[largas[-1]] += max(0, ev.width - sum(self.aplicadas[c] for c in visiveis))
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


import dialogos as messagebox  # noqa: E402 - usa as cores e fontes acima
