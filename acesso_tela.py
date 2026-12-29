"""Tela de entrada (usuário e senha) e janelas de senha. As regras ficam em acesso.py."""
import tkinter as tk
from tkinter import ttk

import acesso
import creditos
import estilo as E
import ui_icons as UI
from campanhas import Janela
from sobre import Link


class CampoSenha(ttk.Frame):
    """Campo de senha com um olho para conferir o que foi digitado."""

    def __init__(self, pai, variavel, largura=30, fundo=E.BRANCO):
        super().__init__(pai)
        self.columnconfigure(0, weight=1)
        self.campo = ttk.Entry(self, textvariable=variavel, show="•", width=largura)
        self.campo.grid(row=0, column=0, sticky="ew")
        olho = UI.icone(self, "olho", E.TEXTO_SUAVE, fundo, 17)
        olho.configure(cursor="hand2")
        olho.grid(row=0, column=1, padx=(6, 0))
        olho.bind("<Button-1>", lambda e: self.campo.configure(show="" if self.campo.cget("show") else "•"))

    def focus_set(self):
        self.campo.focus_set()


class TelaEntrada(tk.Frame):
    """Ocupa a janela inteira. ao_entrar é chamado com a sessão já aberta e a senha definitiva criada."""

    LARGURA = 380

    def __init__(self, app, ao_entrar):
        super().__init__(app, bg=E.FUNDO, width=400, height=300)       # sem um tamanho pedido, o Tk não refaz as medidas ao trocar de usuário
        self.app, self.ao_entrar, self.s = app, ao_entrar, UI.escala(app)
        meio = tk.Frame(self, bg=E.FUNDO)
        meio.place(relx=.5, rely=.47, anchor="center")
        marca = tk.Frame(meio, bg=E.FUNDO)
        marca.pack(pady=(0, round(18 * self.s)))
        self._img = UI.marca(self, round(40 * self.s))
        tk.Label(marca, image=self._img, bg=E.FUNDO, bd=0).pack(side="left", padx=(0, 10))
        for texto, fonte in (("ativa", E.FONTE_TITULO), ("BuscaLEADs", E.FONTE_LEVE)):
            tk.Label(marca, text=texto, fg=E.MARINHO, bg=E.FUNDO, bd=0, padx=0, font=(fonte, 22)).pack(side="left")
        cartao = E.cartao(meio)
        cartao.pack()
        self.corpo = tk.Frame(cartao, bg=E.BRANCO)
        self.corpo.pack(padx=round(26 * self.s), pady=round(20 * self.s))
        tk.Frame(self.corpo, bg=E.BRANCO, width=round(self.LARGURA * self.s) - 60, height=1).pack()
        self.quadro = None
        pe = tk.Frame(self, bg=E.FUNDO)
        pe.place(relx=.5, rely=1, y=-14, anchor="s")
        tk.Label(pe, text=f"Desenvolvido por {creditos.DESENVOLVEDOR}  ·  Versão {app.versao}", bg=E.FUNDO, fg=E.TEXTO_SUAVE, font=E.F_PEQUENA).pack()
        self.pedir_entrada()

    # ------------------------------------------------------------ montagem
    def _formulario(self, titulo, texto, campos, acao, rotulo, link=None):
        """campos: (chave, rótulo, valor, é senha). Troca o que está no cartão."""
        if self.quadro:
            self.quadro.destroy()
        f = self.quadro = tk.Frame(self.corpo, bg=E.BRANCO)
        f.pack(fill="x")
        tk.Label(f, text=titulo, bg=E.BRANCO, fg=E.TEXTO, font=E.fonte_titulo(16)).pack(anchor="w")
        tk.Label(f, text=texto, bg=E.BRANCO, fg=E.TEXTO_SUAVE, font=E.F_NORMAL, justify="left", wraplength=round((self.LARGURA - 60) * self.s)).pack(
            anchor="w", pady=(2, 10))
        self.v, self.w = {}, {}
        for chave, nome, valor, senha in campos:
            tk.Label(f, text=nome, bg=E.BRANCO, fg=E.TEXTO, font=E.F_NEGRITO).pack(anchor="w", pady=(6, 2))
            v = self.v[chave] = tk.StringVar(self, value=valor)
            w = self.w[chave] = CampoSenha(f, v) if senha else ttk.Entry(f, textvariable=v)
            w.pack(fill="x")
            (w.campo if senha else w).bind("<Return>", lambda e: self._tentar(acao))
        self.lb_erro = tk.Label(f, bg=E.BRANCO, fg=E.NEGATIVO, font=E.F_NORMAL, justify="left", anchor="w", wraplength=round((self.LARGURA - 60) * self.s))
        self.lb_erro.pack(fill="x", pady=(8, 4))
        self.bt = ttk.Button(f, text=rotulo, style="Accent.TButton", command=lambda: self._tentar(acao))
        self.bt.pack(fill="x")
        if link:
            Link(f, *link, fonte=E.F_PEQUENA).pack(pady=(12, 0))
        vazio = next((c for c, _, valor, _ in campos if not valor), campos[0][0])
        E.agendar(self, 50, lambda: self.w[vazio].focus_set() if vazio in self.w else None)

    def _tentar(self, acao):
        try:
            acao()
        except acesso.ErroAcesso as exc:
            self.lb_erro.configure(text=str(exc))

    # ------------------------------------------------------------ passos
    def pedir_entrada(self):
        self._formulario("Entrar", "Informe o seu usuário e a sua senha.", (("login", "Usuário", acesso.ultimo_login(), False), ("senha", "Senha", "", True)),
                         self._entrar, "Entrar", ("Esqueci a senha", self.pedir_codigo))

    def _entrar(self):
        try:
            u = acesso.entrar(self.v["login"].get(), self.v["senha"].get())
        except acesso.ErroAcesso:
            self.v["senha"].set("")
            self.w["senha"].focus_set()
            raise
        if u["trocar_senha"]:
            self.provisoria = self.v["senha"].get()
            return self._formulario("Crie a sua senha", f"Olá, {u['nome'].split()[0]}. A senha que você recebeu é provisória. Crie uma só sua, com "
                                    f"{acesso.SENHA_MINIMA} caracteres ou mais.", (("nova", "Senha nova", "", True), ("de_novo", "Repita a senha nova", "", True)),
                                    self._criar_senha, "Salvar e entrar", ("Voltar", self._voltar))
        self.ao_entrar()

    def _criar_senha(self):
        acesso.trocar_senha(self.provisoria, self.v["nova"].get(), self.v["de_novo"].get())
        self.ao_entrar()

    def _voltar(self):
        acesso.sair()
        self.pedir_entrada()

    def pedir_codigo(self):
        self._formulario("Esqueci a senha", "Peça uma senha nova ao administrador. Se o administrador é você, use o código de recuperação que guardou.",
                         (("login", "Usuário do administrador", "", False), ("codigo", "Código de recuperação", "", False), ("nova", "Senha nova", "", True),
                          ("de_novo", "Repita a senha nova", "", True)), self._recuperar, "Trocar a senha e entrar", ("Voltar", self._voltar))

    def _recuperar(self):
        codigo = acesso.recuperar(*(self.v[c].get() for c in ("login", "codigo", "nova", "de_novo")))
        self.ao_entrar()
        JanelaCodigo(self.app, codigo)


class JanelaSenha(Janela):
    """A pessoa conectada troca a própria senha."""

    def __init__(self, app):
        super().__init__(app, "Trocar senha", "Salvar")
        self.app, self.v = app, [tk.StringVar(self) for _ in range(3)]
        campos = [self.campo(n, rotulo, CampoSenha(self.corpo, v, 28, E.FUNDO)) for n, (rotulo, v) in enumerate(
            zip(("Senha atual", "Senha nova", "Repita a senha nova"), self.v))]
        ttk.Label(self.corpo, text=f"No mínimo {acesso.SENHA_MINIMA} caracteres.", style="Suave.TLabel").grid(row=3, column=1, sticky="w")
        self.abrir(campos[0])

    def confirmar(self):
        try:
            acesso.trocar_senha(*(v.get() for v in self.v))
        except acesso.ErroAcesso as exc:
            return E.erro(self, str(exc), "Trocar senha")
        self.app.avisar("Senha trocada")
        self.destroy()


class JanelaCodigo(Janela):
    """Mostra o código de recuperação, uma única vez."""

    def __init__(self, pai, codigo):
        super().__init__(pai, "Código de recuperação", "Já guardei")
        self.bt.master.winfo_children()[-1].destroy()           # não há o que cancelar
        self.codigo = codigo
        for n, texto in enumerate(("Guarde este código fora do computador, em papel ou no celular. Ele devolve o acesso ao administrador que "
                                   "esquecer a senha.", "", "Ele não aparece de novo. Um código novo substitui este.")):
            if texto:
                ttk.Label(self.corpo, text=texto, wraplength=round(400 * UI.escala(self)), justify="left").grid(row=n, column=0, columnspan=2, sticky="w")
        linha = tk.Frame(self.corpo, bg=E.BRANCO, highlightthickness=1, highlightbackground=E.BORDA)
        linha.grid(row=1, column=0, columnspan=2, sticky="ew", pady=12)
        tk.Label(linha, text=codigo, bg=E.BRANCO, fg=E.MARINHO, font=E.fonte_titulo(18), pady=8).pack(side="left", padx=14)
        self.bt_copiar = ttk.Button(linha, text="Copiar", command=self._copiar)
        self.bt_copiar.pack(side="right", padx=10)
        self.abrir(self.bt)

    def _copiar(self):
        self.clipboard_clear()
        self.clipboard_append(self.codigo)
        self.bt_copiar.configure(text="Copiado")

    def confirmar(self):
        self.destroy()
