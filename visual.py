"""Desenho dos controles do ttk: botões, campos, abas, barras e cartões com cantos arredondados.

O Tk não arredonda cantos. Cada controle usa uma imagem pequena, desenhada aqui na escala da tela, que o ttk estica pelo meio.
"""
import tkinter as tk
from tkinter import ttk

import estilo as E
import ui_icons

RAIO = 6
DESATIVADO, FUNDO_DESATIVADO, TRILHA = "#626B74", "#F1EFE9", "#E4E1DA"
# Cor de fundo -> prefixo do estilo. Um controle sobre branco usa "Branco.TButton", e assim por diante: sem isso, os cantos
# arredondados mostrariam a cor da tela.
PREFIXOS = {E.BRANCO: "Branco", E.MARFIM_ESCURO: "Escuro", E.FUNDO_NEGATIVO: "Negativo", E.FUNDO_POSITIVO: "Positivo"}
BASES = ("TButton", "Accent.TButton", "Perigo.TButton", "Contorno.TButton", "Mini.TButton", "TEntry", "Filtro.TEntry", "TCombobox", "TSpinbox",
         "TCheckbutton", "TRadiobutton", "TLabel", "Suave.TLabel", "Titulo.TLabel", "Forte.TLabel", "TFrame",
         "Vertical.TScrollbar", "Horizontal.TScrollbar", "Progresso.Horizontal.TProgressbar")
CLASSES = ("TButton", "TEntry", "TCombobox", "TSpinbox", "TCheckbutton", "TRadiobutton", "TLabel", "TFrame", "TScrollbar", "TProgressbar")


def escala(widget) -> float:
    return max(1.0, widget.winfo_fpixels("1i") / 96)


class Desenhista:
    """Cria as imagens e registra os elementos no ttk. As referências ficam na janela, porque o Tk apaga imagem sem dono."""

    def __init__(self, raiz, st):
        self.raiz, self.st, self.s = raiz, st, escala(raiz)
        raiz._imagens_visual = self.imagens = []

    def px(self, v):
        return max(1, round(v * self.s))

    def foto(self, imagem):
        from PIL import ImageTk
        self.imagens.append(ImageTk.PhotoImage(imagem, master=self.raiz))
        return self.imagens[-1]

    def desenho(self, largura, altura, pintar):
        """Tela transparente quatro vezes maior, reduzida no fim para suavizar as bordas."""
        from PIL import Image, ImageDraw
        img = Image.new("RGBA", (largura * 4, altura * 4))
        pintar(ImageDraw.Draw(img), 4 * self.s)
        return img.resize((largura, altura), Image.Resampling.LANCZOS)

    def caixa(self, fundo, borda, grossura=1):
        larg, alt = self.px(32), self.px(18)            # a altura da imagem é a menor altura que o controle pode ter

        def pintar(d, k):
            x, y, g = larg * 4 - 1, alt * 4 - 1, self.px(grossura) * 4
            d.rounded_rectangle((0, 0, x, y), RAIO * k, fill=borda)
            d.rounded_rectangle((g, g, x - g, y - g), max(0, RAIO * k - g), fill=fundo)
        return self.foto(self.desenho(larg, alt, pintar))

    def elemento(self, nome, normal, *estados, **kw):
        self.st.element_create(nome, "image", normal, *estados, **kw)

    # ------------------------------------------------------------ controles
    def botoes(self):
        borda = self.px(RAIO + 1)
        for nome, normal, sobre, apertado, foco in (
                ("Botao", (E.BRANCO, E.BORDA_CAMPO), ("#F3F0EA", E.BORDA_CAMPO), (E.MARFIM_ESCURO, E.BORDA_CAMPO), (E.BRANCO, E.TERRACOTA)),
                ("Accent.Botao", (E.TERRACOTA, E.TERRACOTA), (E.TERRACOTA_ESCURO,) * 2, ("#74290D",) * 2, (E.TERRACOTA, E.NOITE)),
                ("Contorno.Botao", (E.BRANCO, E.TERRACOTA), (E.SELECAO, E.TERRACOTA), (E.ITEM_ATIVO, E.TERRACOTA), (E.BRANCO, E.TERRACOTA))):
            self.elemento(nome + ".fundo", self.caixa(*normal), ("disabled", self.caixa(FUNDO_DESATIVADO, E.BORDA)),
                          ("pressed", self.caixa(*apertado)), ("active", self.caixa(*sobre)), ("focus", self.caixa(*foco, 2)),
                          border=borda, padding=self.px(2), sticky="nswe")
            self.st.layout(("" if nome == "Botao" else nome.split(".")[0] + ".") + "TButton", [
                (nome + ".fundo", {"sticky": "nswe", "children": [("Button.padding", {"sticky": "nswe", "children": [
                    ("Button.label", {"sticky": "nswe"})]})]})])
        st = self.st
        st.configure("TButton", foreground=E.TEXTO, background=E.FUNDO, anchor="center", padding=(12, 5))
        st.map("TButton", foreground=[("disabled", DESATIVADO)], background=[])
        st.configure("Accent.TButton", foreground=E.BRANCO, font=E.F_NEGRITO)
        st.map("Accent.TButton", foreground=[("disabled", DESATIVADO)], background=[])
        st.configure("Perigo.TButton", foreground=E.NEGATIVO)
        st.configure("Contorno.TButton", foreground=E.TERRACOTA, font=E.F_NEGRITO)
        st.configure("Mini.TButton", padding=(6, 0), font=E.F_PEQUENA, width=0)

    def menu(self):
        """Itens do menu lateral: o estado selected marca a tela aberta."""
        vazio, st = self.foto(self.desenho(self.px(32), self.px(20), lambda d, k: None)), self.st
        larg, alt = self.px(32), self.px(18)

        def aberta(d, k):
            """Fundo do item com uma marca vertical à esquerda."""
            d.rounded_rectangle((0, 0, larg * 4 - 1, alt * 4 - 1), RAIO * k, fill=E.ITEM_ATIVO)
            d.rounded_rectangle((0, 4 * k, 3 * k, alt * 4 - 1 - 4 * k), 1.5 * k, fill=E.TERRACOTA)
        self.elemento("Nav.fundo", vazio, ("selected", self.foto(self.desenho(larg, alt, aberta))), ("active", self.caixa(*[E.MARFIM_ESCURO] * 2)),
                      ("focus", self.caixa(E.FUNDO, E.TERRACOTA)), border=self.px(RAIO + 1), padding=0, sticky="nswe")
        st.layout("Nav.TButton", [("Nav.fundo", {"sticky": "nswe", "children": [("Button.padding", {"sticky": "nswe", "children": [
            ("Button.label", {"sticky": "nswe"})]})]})])
        st.configure("Nav.TButton", foreground=E.TEXTO_SUAVE)          # fonte e folga: main.App._atualizar_lateral
        st.map("Nav.TButton", foreground=[("selected", E.TEXTO), ("active", E.TEXTO)])

    def seta(self, cor, para_cima=False, largura=20, altura=12):
        def pintar(d, k):
            x, y, a, h = largura * k / 2, altura * k / 2, 4 * k, 2.2 * k * (-1 if para_cima else 1)
            pontos = [(x - a, y - h), (x, y + h), (x + a, y - h)]
            d.line(pontos, fill=cor, width=round(1.6 * k), joint="curve")
            for px, py in (pontos[0], pontos[-1]):
                d.ellipse((px - .8 * k, py - .8 * k, px + .8 * k, py + .8 * k), fill=cor)
        return self.foto(self.desenho(self.px(largura), self.px(altura), pintar))

    def campos(self):
        st = self.st
        self.elemento("Campo.fundo", self.caixa(E.BRANCO, E.BORDA_CAMPO), ("disabled", self.caixa(FUNDO_DESATIVADO, E.BORDA)),
                      ("focus", self.caixa(E.BRANCO, E.TERRACOTA)), border=self.px(RAIO + 1), padding=self.px(2), sticky="nswe")
        self.elemento("Seta.baixo", self.seta(E.TEXTO_SUAVE), ("disabled", self.seta(E.BORDA_CAMPO)), sticky="")
        for nome, cima in (("uparrow", True), ("downarrow", False)):
            self.elemento("Giro." + nome, self.seta(E.TEXTO_SUAVE, cima, 18, 9), ("disabled", self.seta(E.BORDA_CAMPO, cima, 18, 9)), sticky="")
        st.layout("TEntry", [("Campo.fundo", {"sticky": "nswe", "children": [("Entry.padding", {"sticky": "nswe", "children": [
            ("Entry.textarea", {"sticky": "nswe"})]})]})])
        st.layout("TCombobox", [("Campo.fundo", {"sticky": "nswe", "children": [
            ("Seta.baixo", {"side": "right", "sticky": ""}),
            ("Combobox.padding", {"sticky": "nswe", "children": [("Combobox.textarea", {"sticky": "nswe"})]})]})])
        st.layout("TSpinbox", [("Campo.fundo", {"sticky": "nswe", "children": [
            ("null", {"side": "right", "sticky": "", "children": [("Giro.uparrow", {"side": "top", "sticky": "e"}),
                                                                  ("Giro.downarrow", {"side": "bottom", "sticky": "e"})]}),
            ("Spinbox.padding", {"sticky": "nswe", "children": [("Spinbox.textarea", {"sticky": "nswe"})]})]})])
        lupa = ui_icons.imagem(self.raiz, "buscar", E.TEXTO_SUAVE, self.px(15))
        self.elemento("Lupa.icone", lupa, border=0, padding=0, width=self.px(24), sticky="e")
        st.layout("Filtro.TEntry", [("Campo.fundo", {"sticky": "nswe", "children": [
            ("Lupa.icone", {"side": "left", "sticky": ""}),
            ("Entry.padding", {"sticky": "nswe", "children": [("Entry.textarea", {"sticky": "nswe"})]})]})])
        st.layout("Campo.TFrame", [("Campo.fundo", {"sticky": "nswe"})])         # campo com ícone, montado em painel_ui.py
        st.configure("Campo.TFrame", background=E.BRANCO)
        for nome in ("TEntry", "TCombobox", "TSpinbox"):
            st.configure(nome, background=E.FUNDO, foreground=E.TEXTO, insertcolor=E.TEXTO, padding=(5, 2),
                         selectbackground=E.SELECAO_TEXTO, selectforeground=E.TEXTO, insertwidth=1)
            st.map(nome, background=[], foreground=[("disabled", DESATIVADO), ("readonly", E.TEXTO)],
                   selectbackground=[("readonly", E.BRANCO)] if nome == "TCombobox" else [],
                   selectforeground=[("disabled", DESATIVADO), ("readonly", E.TEXTO)])

    def marcadores(self):
        """Caixas de marcar e opções."""
        lado, folga = 16, 6

        def caixa(marcada, borda, fundo, redonda, grossura=1.0, sinal="white"):
            def pintar(d, k):
                x1, y1, g = lado * k - 1, lado * k - 1, grossura * k
                forma = d.ellipse if redonda else lambda c, fill: d.rounded_rectangle(c, 4 * k, fill=fill)
                forma((0, 0, x1, y1), fill=borda)
                if not marcada:
                    forma((g, g, x1 - g, y1 - g), fill=fundo)
                elif redonda:
                    d.ellipse((g * 1.6, g * 1.6, x1 - g * 1.6, y1 - g * 1.6), fill=fundo)
                    d.ellipse((4.4 * k, 4.4 * k, x1 - 4.4 * k, y1 - 4.4 * k), fill=borda)
                else:
                    d.line([(3.9 * k, 8.3 * k), (6.8 * k, 11.1 * k), (12.1 * k, 5.2 * k)], fill=sinal, width=round(1.9 * k), joint="curve")
            return self.foto(self.desenho(self.px(lado + folga), self.px(lado), pintar))

        for nome, redonda in (("Caixa.indicador", False), ("Opcao.indicador", True)):
            self.elemento(nome, caixa(False, "#8D979F", E.BRANCO, redonda),
                          (("disabled", "selected"), caixa(True, "#9AA2A9", FUNDO_DESATIVADO, redonda)),
                          ("disabled", caixa(False, E.BORDA_CAMPO, FUNDO_DESATIVADO, redonda)),
                          (("focus", "selected"), caixa(True, E.TERRACOTA_ESCURO, E.BRANCO, redonda, 1.3)),
                          ("selected", caixa(True, E.TERRACOTA, E.BRANCO, redonda)),
                          ("focus", caixa(False, E.TERRACOTA, E.BRANCO, redonda, 2)),
                          ("active", caixa(False, E.TERRACOTA, E.BRANCO, redonda)), sticky="")
        for nome, indicador in (("TCheckbutton", "Caixa.indicador"), ("TRadiobutton", "Opcao.indicador")):
            base = nome[1:]
            self.st.layout(nome, [(base + ".padding", {"sticky": "nswe", "children": [
                (indicador, {"side": "left", "sticky": ""}), (base + ".label", {"side": "left", "sticky": "nswe"})]})])
            self.st.configure(nome, background=E.FUNDO, foreground=E.TEXTO, padding=(0, 1))
            self.st.map(nome, background=[], foreground=[("disabled", DESATIVADO)])

    def barras(self):
        """Barras de rolagem finas, sem setas, e barra de progresso."""
        def pilula(cor, larg, alt, sobra_x, sobra_y):
            def pintar(d, k):
                caixa = (sobra_x * k, sobra_y * k, (larg - sobra_x) * k - 1, (alt - sobra_y) * k - 1)
                d.rounded_rectangle(caixa, min(larg - 2 * sobra_x, alt - 2 * sobra_y) * k / 2, fill=cor)
            return self.foto(self.desenho(self.px(larg), self.px(alt), pintar))

        for eixo, larg, alt, fixo in (("Vertical", 11, 32, (0, 6)), ("Horizontal", 32, 11, (6, 0))):
            sx, sy = (3, 1) if eixo == "Vertical" else (1, 3)
            vazio = self.foto(self.desenho(self.px(11), self.px(11), lambda d, k: None))
            self.elemento(eixo + ".Rolagem.trough", vazio, sticky="nswe")
            self.elemento(eixo + ".Rolagem.thumb", pilula(E.BORDA_CAMPO, larg, alt, sx, sy), ("pressed", pilula(E.TEXTO_SUAVE, larg, alt, sx, sy)),
                          ("active", pilula("#8D979F", larg, alt, sx, sy)), border=tuple(self.px(v) if v else 0 for v in fixo), sticky="nswe")
            self.st.layout(eixo + ".TScrollbar", [(eixo + ".Rolagem.trough", {"sticky": "ns" if eixo == "Vertical" else "we", "children": [
                (eixo + ".Rolagem.thumb", {"expand": "1", "sticky": "nswe"})]})])
            self.st.configure(eixo + ".TScrollbar", background=E.FUNDO)
            self.st.map(eixo + ".TScrollbar", background=[])
        for nome, cor in (("Progresso.trough", TRILHA), ("Progresso.pbar", E.LARANJA_ATIVA)):       # o ttk só preenche o elemento chamado pbar
            self.elemento(nome, pilula(cor, 12, 6, 0, 0), border=(self.px(3), 0), sticky="we")
        self.st.layout("Progresso.Horizontal.TProgressbar", [("Progresso.trough", {"sticky": "we", "children": [
            ("Progresso.pbar", {"side": "left", "sticky": "w"})]})])
        self.st.configure("Progresso.Horizontal.TProgressbar", background=E.FUNDO, borderwidth=0, thickness=self.px(6))

    def abas(self):
        def aba(cor):
            def pintar(d, k):
                if cor:
                    d.rectangle((0, 14 * k, 16 * k, 16 * k), fill=cor)
            return self.foto(self.desenho(self.px(16), self.px(16), pintar))

        def corpo(d, k):
            d.rectangle((0, 0, 32 * k, k), fill=E.BORDA)
        self.elemento("Aba.fundo", aba(""), ("selected", aba(E.TERRACOTA)), ("active", aba(E.BORDA_CAMPO)),
                      border=(0, 0, 0, self.px(3)), sticky="nswe")
        self.elemento("Aba.client", self.foto(self.desenho(self.px(32), self.px(32), corpo)), border=(0, self.px(2), 0, 0), sticky="nswe")
        st = self.st
        st.layout("TNotebook", [("Aba.client", {"sticky": "nswe"})])
        st.layout("TNotebook.Tab", [("Aba.fundo", {"sticky": "nswe", "children": [("Notebook.padding", {"sticky": "nswe", "children": [
            ("Notebook.label", {"sticky": ""})]})]})])
        st.configure("TNotebook", background=E.FUNDO, borderwidth=0, tabmargins=(0, 0, 0, 0), padding=(0, self.px(1), 0, 0))
        st.configure("TNotebook.Tab", background=E.FUNDO, foreground=E.TEXTO_SUAVE, padding=(14, 6), borderwidth=0)
        st.map("TNotebook.Tab", background=[], padding=[], expand=[], lightcolor=[], bordercolor=[],
               foreground=[("disabled", DESATIVADO), ("selected", E.TEXTO), ("active", E.TEXTO)])

    def cartoes(self):
        """Cartão branco, avisos coloridos e coluna do funil. Sem transparência, porque desenham mais rápido em tamanho grande."""
        from PIL import Image
        n = self.px(64)
        for nome, fundo, borda in (("Cartao", E.BRANCO, E.BORDA), ("CartaoNegativo", E.FUNDO_NEGATIVO, "#EFC3C9"),
                                   ("CartaoPositivo", E.FUNDO_POSITIVO, "#BFDDCC"), ("Coluna", E.MARFIM_ESCURO, E.MARFIM_ESCURO)):
            def pintar(d, k, fundo=fundo, borda=borda):
                fim, g = n * 4 - 1, self.px(1) * 4
                d.rounded_rectangle((0, 0, fim, fim), (RAIO + 1) * k, fill=borda)
                d.rounded_rectangle((g, g, fim - g, fim - g), (RAIO + 1) * k - g, fill=fundo)
            img, desenho = Image.new("RGB", (n, n), E.FUNDO), self.desenho(n, n, pintar)
            img.paste(desenho, mask=desenho)
            self.elemento(nome + ".fundo", self.foto(img), border=self.px(RAIO + 2), sticky="nswe")
            self.st.layout(nome + ".TFrame", [(nome + ".fundo", {"sticky": "nswe"})])
            self.st.configure(nome + ".TFrame", background=fundo, borderwidth=0)
        for nome, fundo, cor in (("Atual", E.TERRACOTA, E.BRANCO), ("Feita", E.ITEM_ATIVO, E.TEXTO), ("Futura", E.MARFIM_ESCURO, E.TEXTO_SUAVE)):
            self.elemento(nome + ".Etapa.fundo", self.caixa(fundo, fundo), border=self.px(RAIO + 1), padding=(8, 5), sticky="nswe")
            self.st.layout(f"Etapa{nome}.TLabel", [(nome + ".Etapa.fundo", {"sticky": "nswe", "children": [("Label.label", {"sticky": "nswe"})]})])
            self.st.configure(f"Etapa{nome}.TLabel", background=E.FUNDO, foreground=cor, anchor="center",
                              font=E.F_NEGRITO if nome == "Atual" else E.F_NORMAL)

    def tabela(self):
        st = self.st
        st.layout("Treeview", [("Treeview.padding", {"sticky": "nswe", "children": [("Treeview.treearea", {"sticky": "nswe"})]})])
        st.layout("Treeview.Heading", [("Treeheading.cell", {"sticky": "nswe"}), ("Treeheading.padding", {"sticky": "nswe", "children": [
            ("Treeheading.image", {"side": "right", "sticky": ""}), ("Treeheading.text", {"sticky": "we"})]})])
        st.configure("Treeview", background=E.BRANCO, fieldbackground=E.BRANCO, foreground=E.TEXTO, borderwidth=0, padding=0, rowheight=28,
                     font=E.F_NORMAL)
        st.map("Treeview", background=[("selected", E.SELECAO)], foreground=[("selected", E.TEXTO)])
        st.configure("Treeview.Heading", background=E.MARFIM_ESCURO, foreground=E.TEXTO, font=E.F_NEGRITO_PEQUENA, relief="flat",
                     borderwidth=0, padding=(E.RECUO_CELULA, 5))
        st.map("Treeview.Heading", background=[("active", TRILHA)], relief=[], foreground=[])
        st.configure("Treeview.Cell", padding=(E.RECUO_CELULA - 4, 0))       # o Tk já deixa 4 pixels


# ------------------------------------------------------------ fundo de cada controle
def fundo_de(widget) -> str:
    """Cor que está atrás do widget."""
    w = widget.master
    while w is not None:
        if isinstance(w, ttk.Notebook):
            return E.FUNDO
        if isinstance(w, ttk.Widget):
            estilo = w.cget("style")
            if estilo and estilo != "TFrame":
                return str(ttk.Style(w).lookup(estilo, "background"))
        else:
            return str(w.cget("background"))
        w = w.master
    return E.FUNDO


def estilo_no_fundo(widget, estilo) -> str:
    """O estilo com o prefixo da cor que está atrás do widget."""
    prefixo = PREFIXOS.get(fundo_de(widget).upper())
    return f"{prefixo}.{estilo}" if prefixo else estilo


def _ao_aparecer(ev):
    w = ev.widget
    if not isinstance(w, tk.Widget) or getattr(w, "_fundo_visto", False):
        return
    w._fundo_visto = True
    try:
        estilo = w.cget("style") or w.winfo_class()
        if w.winfo_class() == "TScrollbar" and estilo == "TScrollbar":
            estilo = ("Vertical" if str(w.cget("orient")) == "vertical" else "Horizontal") + ".TScrollbar"
        if estilo in BASES:
            novo = estilo_no_fundo(w, estilo)
            if novo != estilo:
                w.configure(style=novo)
    except tk.TclError:
        pass


def aplicar(raiz) -> ttk.Style:
    st = ttk.Style(raiz)
    st.theme_use("clam")
    st.configure(".", font=E.F_NORMAL, background=E.FUNDO, foreground=E.TEXTO, bordercolor=E.BORDA, troughcolor=TRILHA,
                 selectbackground=E.SELECAO_TEXTO, selectforeground=E.TEXTO, focuscolor=E.TERRACOTA)
    st.map(".", background=[], foreground=[("disabled", DESATIVADO)], selectbackground=[], selectforeground=[])
    d = Desenhista(raiz, st)
    for parte in (d.botoes, d.menu, d.campos, d.marcadores, d.barras, d.abas, d.cartoes, d.tabela):
        parte()
    st.configure("TFrame", background=E.FUNDO)
    st.configure("TLabel", background=E.FUNDO, foreground=E.TEXTO)
    st.map("TLabel", background=[], foreground=[("disabled", DESATIVADO)])
    st.configure("Suave.TLabel", foreground=E.TEXTO_SUAVE, font=E.F_PEQUENA)
    st.configure("Titulo.TLabel", font=E.F_TITULO)
    st.configure("Forte.TLabel", font=E.F_NEGRITO)
    for cor, prefixo in PREFIXOS.items():
        for base in BASES:
            st.configure(f"{prefixo}.{base}", background=cor)
    for classe in CLASSES:
        raiz.bind_class(classe, "<Map>", _ao_aparecer, add="+")
    return st
