"""Janela Sobre: desenvolvedor, apoio ao projeto via Pix e licenças."""
import tkinter as tk
import webbrowser
from tkinter import ttk

import segno

import creditos as C
import estilo as E
import paths
import ui_icons as UI
from componentes import painel, quebrar
from painel_ui import AreaRolavel

AZUL, DESTAQUE = "#102B49", "#19C2AE"


def rotulo(pai, texto, cor=E.TEXTO, fonte=E.F_NORMAL, **kw):
    return tk.Label(pai, text=texto, bg=pai["bg"], fg=cor, font=fonte, anchor="w", justify="left", **kw)


class Link(tk.Label):
    def __init__(self, pai, texto, comando, cor=E.VERDE_PETROLEO, fonte=E.F_NORMAL):
        super().__init__(pai, text=texto, bg=pai["bg"], fg=cor, font=fonte, cursor="hand2", takefocus=1)
        for evento in ("<Button-1>", "<Return>", "<space>"):
            self.bind(evento, lambda e: comando())
        for evento in ("<Enter>", "<FocusIn>"):
            self.bind(evento, lambda e: self.configure(font=(*fonte, "underline")))
        for evento in ("<Leave>", "<FocusOut>"):
            self.bind(evento, lambda e: self.configure(font=fonte))


class JanelaSobre(tk.Toplevel):
    """Abre sobre a tela atual. É criada uma vez; fechar só a esconde."""

    def __init__(self, app):
        super().__init__(app, bg=E.FUNDO)
        self.withdraw()
        self.title("Sobre o AtivaBuscaLEADs")
        self.transient(app)
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", self.fechar)
        self.bind("<Escape>", lambda e: self.fechar())
        self.escala = max(1.0, min(3.0, self.winfo_fpixels("1i") / 96))
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        area = self.area = AreaRolavel(self)            # só rola se a tela for menor que o conteúdo
        area.grid(row=0, column=0, sticky="nsew")
        fora = area.corpo
        fora.columnconfigure((0, 2), weight=1)
        area.canvas.bind("<Configure>", lambda e: self._largura(fora, e.width), add="+")
        folha = tk.Frame(fora, bg=E.FUNDO)
        folha.grid(row=0, column=1, sticky="ew", pady=self.px(16))
        folha.columnconfigure((0, 1), weight=1, uniform="cartao")
        self._marca(folha, app.versao).grid(row=0, column=0, columnspan=2, sticky="ew")
        self.dev, self.apoio = self._desenvolvedor(folha), self._apoio(folha)
        self._detalhes(folha).grid(row=3, column=0, columnspan=2, sticky="ew", pady=(self.px(14), 0))
        self._empilhado = None
        self._dispor(False)

    def abrir(self):
        if self.aberto is not None:
            self.alternar(self.aberto)
        self._dimensionar()
        self.deiconify()
        self._dimensionar()             # com a janela na tela, os textos já quebraram na largura certa
        self.lift()
        self.grab_set()
        self.bt_pix.focus_set()

    def fechar(self):
        self.grab_release()
        self.withdraw()
        self.master.focus_set()

    def _dimensionar(self):
        self.update_idletasks()
        E.centralizar(self, self.master, self.px(912), self.area.corpo.winfo_reqheight())

    def px(self, v):
        return round(v * self.escala)

    def _largura(self, fora, disponivel):
        largura = min(disponivel - self.px(8), self.px(880))
        fora.columnconfigure(1, minsize=largura)
        self._dispor(largura < self.px(850))

    def _dispor(self, empilhado):
        if empilhado == self._empilhado:
            return
        self._empilhado = empilhado
        v = self.px(12)
        if empilhado:
            self.dev.grid(row=1, column=0, columnspan=2, sticky="nsew", padx=0, pady=(v, 0))
            self.apoio.grid(row=2, column=0, columnspan=2, sticky="nsew", padx=0, pady=(v, 0))
        else:
            self.dev.grid(row=1, column=0, columnspan=1, sticky="nsew", padx=(0, v // 2), pady=(v, 0))
            self.apoio.grid(row=1, column=1, columnspan=1, sticky="nsew", padx=(v // 2, 0), pady=(v, 0))

    # ------------------------------------------------------------ partes
    def _marca(self, pai, versao):
        f = tk.Frame(pai, bg=AZUL, padx=self.px(28), pady=self.px(20))
        linha = tk.Frame(f, bg=AZUL)
        linha.pack(fill="x")
        escala = min((100, 150, 200), key=lambda e: abs(e / 100 - self.escala))
        self._logo = tk.PhotoImage(master=self, file=str(paths.ASSETS / f"logo_carregamento_{escala}.png"))
        c = tk.Canvas(linha, bg=AZUL, highlightthickness=0, bd=0, width=self._logo.width() + self.px(220), height=self._logo.height())
        c.create_image(0, 0, image=self._logo, anchor="nw")
        c.create_text(self._logo.width() + self.px(2), self._logo.height() * .74, text="BuscaLEADs", fill=E.BRANCO, anchor="sw",
                      font=("Segoe UI Light", -self.px(30)))
        c.pack(side="left")
        rotulo(linha, f"Versão {versao}", "#B4C1D4", E.F_PEQUENA).pack(side="right", anchor="n")
        tk.Frame(f, bg=DESTAQUE, width=self.px(48), height=self.px(2)).pack(anchor="w", pady=(self.px(8), self.px(10)))
        quebrar(rotulo(f, C.DESCRICAO, "#DCE5F0")).pack(fill="x")
        return f

    def _cartao(self, pai, titulo):
        c = painel(pai)
        dentro = tk.Frame(c, bg=E.BRANCO, padx=self.px(24), pady=self.px(20))
        dentro.pack(fill="both", expand=True)
        rotulo(dentro, titulo, E.TEXTO_SUAVE, E.F_PEQUENA).pack(anchor="w")
        return c, dentro

    def _desenvolvedor(self, pai):
        c, f = self._cartao(pai, "Desenvolvido por")
        rotulo(f, C.DESENVOLVEDOR, AZUL, (E.FONTE, 14, "bold")).pack(anchor="w", pady=(2, 0))
        rotulo(f, C.EMPRESA, E.TEXTO_SUAVE).pack(anchor="w", pady=(0, self.px(14)))
        for icone, nome, texto, url in (("telefone", "WhatsApp", C.WHATSAPP, C.WHATSAPP_URL), ("email", "E-mail", C.EMAIL, C.EMAIL_URL),
                                        ("site", "GitHub", C.GITHUB, C.GITHUB_URL)):
            tk.Frame(f, bg=E.BORDA, height=1).pack(fill="x")
            linha = tk.Frame(f, bg=E.BRANCO)
            linha.pack(fill="x", pady=self.px(10))
            UI.icone(linha, icone, E.VERDE_PETROLEO, E.BRANCO, self.px(16)).pack(side="left", padx=(0, self.px(10)))
            rotulo(linha, nome, E.TEXTO_SUAVE).pack(side="left")
            Link(linha, texto, lambda u=url: webbrowser.open(u), AZUL).pack(side="right")
        return c

    def _apoio(self, pai):
        c, f = self._cartao(pai, "Apoie o projeto")
        quebrar(rotulo(f, C.APOIO)).pack(fill="x", pady=(self.px(4), self.px(14)))
        linha = tk.Frame(f, bg=E.BRANCO)
        linha.pack(fill="x")
        self.qr = self._qr(linha)
        self.qr.pack(side="left", padx=(0, self.px(16)))
        dados = tk.Frame(linha, bg=E.BRANCO)
        dados.pack(side="left", fill="x", expand=True)
        rotulo(dados, "Chave Pix (e-mail)", E.TEXTO_SUAVE, E.F_PEQUENA).pack(anchor="w")
        rotulo(dados, C.PIX, AZUL, E.F_NEGRITO).pack(anchor="w")
        rotulo(dados, C.DESENVOLVEDOR, E.TEXTO_SUAVE, E.F_PEQUENA).pack(anchor="w", pady=(2, self.px(10)))
        self.bt_pix = ttk.Button(dados, text="Copiar chave Pix", style="Accent.TButton", width=18, command=self.copiar_pix)
        self.bt_pix.pack(anchor="w")
        rotulo(f, C.APOIO_RODAPE, E.TEXTO_SUAVE, E.F_PEQUENA).pack(anchor="w", pady=(self.px(12), 0))
        return c

    def _qr(self, pai):
        matriz = [list(linha) for linha in segno.make(C.pix_copia_e_cola(), error="m", micro=False).matrix_iter(border=2)]
        m = self.px(3)
        cv = tk.Canvas(pai, width=len(matriz) * m, height=len(matriz) * m, bg="white", highlightthickness=0, bd=0)
        for y, linha in enumerate(matriz):
            for x, escuro in enumerate(linha):
                if escuro:
                    cv.create_rectangle(x * m, y * m, (x + 1) * m, (y + 1) * m, fill="black", width=0)
        return cv

    def _detalhes(self, pai):
        f = tk.Frame(pai, bg=E.FUNDO)
        linha = tk.Frame(f, bg=E.FUNDO)
        linha.pack(fill="x")
        rotulo(linha, C.COPYRIGHT, E.TEXTO_SUAVE, E.F_PEQUENA).pack(side="left")
        self.texto, self.aberto = tk.Frame(f, bg=E.FUNDO), None
        self.texto.columnconfigure(1, weight=1)
        Link(linha, "Créditos e licenças", lambda: self.alternar(C.LICENCAS), fonte=E.F_PEQUENA).pack(side="right")
        Link(linha, "Uso responsável", lambda: self.alternar(C.USO), fonte=E.F_PEQUENA).pack(side="right", padx=self.px(18))
        return f

    # ------------------------------------------------------------ ações
    def alternar(self, itens):
        """Abre o texto pedido abaixo dos cartões; o segundo clique fecha."""
        for w in self.texto.winfo_children():
            w.destroy()
        self.aberto = None if self.aberto is itens else itens
        if self.aberto is None:
            self.texto.pack_forget()
            return self._dimensionar()
        for i, (nome, texto) in enumerate(itens):
            rotulo(self.texto, nome, E.TEXTO, (E.FONTE, 9, "bold")).grid(row=i, column=0, sticky="nw", padx=(0, self.px(16)), pady=3)
            quebrar(rotulo(self.texto, texto, E.TEXTO_SUAVE, E.F_PEQUENA)).grid(row=i, column=1, sticky="ew", pady=3)
        self.texto.pack(fill="x", pady=(self.px(10), 0))
        self._dimensionar()
        E.agendar(self, 80, lambda: self.area.canvas.yview_moveto(1))      # em tela baixa, leva até o texto aberto

    def copiar_pix(self):
        self.clipboard_clear()
        self.clipboard_append(C.PIX)
        self.bt_pix.configure(text="Chave copiada")
        self.after(2500, lambda: self.bt_pix.winfo_exists() and self.bt_pix.configure(text="Copiar chave Pix"))
