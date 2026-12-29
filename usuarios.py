"""Tela Usuários e perfis, só do administrador. As regras ficam em acesso.py."""
import tkinter as tk
from tkinter import ttk

import acesso
import acesso_tela
import estilo as E
import ui_icons as UI
from busca import simplificar
from campanhas import Janela, qtd
from componentes import CampoFiltro, Card, cabecalho, data_br, secao
from painel_ui import AreaRolavel

NUNCA = "Nunca entrou"


class JanelaAdministrador(Janela):
    """Primeiro usuário. codigo fica com o código de recuperação quando o cadastro é feito."""

    def __init__(self, pai):
        super().__init__(pai, "Cadastrar administrador", "Cadastrar")
        self.codigo = None
        self.v = {c: tk.StringVar(self) for c in ("nome", "login", "senha", "confirmacao")}
        ttk.Label(self.corpo, text="Depois deste cadastro, o programa passa a pedir usuário e senha ao abrir.", style="Suave.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
        foco = self.campo(1, "Nome completo", ttk.Entry(self.corpo, textvariable=self.v["nome"], width=34))
        self.campo(2, "Usuário para entrar", ttk.Entry(self.corpo, textvariable=self.v["login"]))
        self.campo(3, "Senha", acesso_tela.CampoSenha(self.corpo, self.v["senha"], fundo=E.FUNDO))
        self.campo(4, "Repita a senha", acesso_tela.CampoSenha(self.corpo, self.v["confirmacao"], fundo=E.FUNDO))
        ttk.Label(self.corpo, text=f"No mínimo {acesso.SENHA_MINIMA} caracteres. Exemplo de usuário: maria.silva", style="Suave.TLabel").grid(row=5, column=1, sticky="w")
        self.abrir(foco)

    def confirmar(self):
        try:
            self.codigo = acesso.criar_administrador({c: v.get() for c, v in self.v.items()}, self.v["senha"].get(), self.v["confirmacao"].get())
        except acesso.ErroAcesso as exc:
            return E.erro(self, str(exc), self.title())
        self.destroy()


class FichaUsuario(Janela):
    """salvo_id traz o id depois de gravar."""

    def __init__(self, pai, u=None):
        super().__init__(pai, "Editar usuário" if u else "Novo usuário", "Salvar")
        self.u, self.salvo_id = u, None
        self.perfis = {p["nome"]: p for p in acesso.perfis()}
        self.v = {c: tk.StringVar(self, (u or {}).get(c) or "") for c in ("nome", "login", "email", "telefone", "perfil", "senha", "confirmacao")}
        eu = u and u["id"] == (acesso.usuario() or {}).get("id")
        foco = self.campo(0, "Nome completo", ttk.Entry(self.corpo, textvariable=self.v["nome"], width=40))
        self.campo(1, "Usuário para entrar", ttk.Entry(self.corpo, textvariable=self.v["login"]))
        self.campo(2, "Perfil de acesso", ttk.Combobox(self.corpo, textvariable=self.v["perfil"], values=list(self.perfis), state="disabled" if eu else "readonly"))
        self.lb_perfil = ttk.Label(self.corpo, style="Suave.TLabel", wraplength=round(330 * UI.escala(self)), justify="left")
        self.lb_perfil.grid(row=3, column=1, sticky="w")
        self.v["perfil"].trace_add("write", lambda *_: self._descrever())
        self.campo(4, "E-mail", ttk.Entry(self.corpo, textvariable=self.v["email"]))
        self.campo(5, "Telefone", ttk.Entry(self.corpo, textvariable=self.v["telefone"]))
        if not eu:
            self.campo(6, "Senha provisória", acesso_tela.CampoSenha(self.corpo, self.v["senha"], fundo=E.FUNDO))
            self.campo(7, "Repita a senha", acesso_tela.CampoSenha(self.corpo, self.v["confirmacao"], fundo=E.FUNDO))
            texto = "Preencha só para dar uma senha nova. " if u else f"No mínimo {acesso.SENHA_MINIMA} caracteres. "
            ttk.Label(self.corpo, text=texto + "A pessoa cria a dela ao entrar.", style="Suave.TLabel").grid(row=8, column=1, sticky="w")
        self._descrever()
        self.abrir(foco)

    def _descrever(self):
        self.lb_perfil.configure(text=self.perfis.get(self.v["perfil"].get(), {}).get("descricao", ""))

    def confirmar(self):
        dados = {c: v.get() for c, v in self.v.items()}
        dados["perfil_id"] = self.perfis.get(dados["perfil"], {}).get("id")
        try:
            self.salvo_id = acesso.salvar(dados, self.u and self.u["id"], dados["senha"], dados["confirmacao"])
        except acesso.ErroAcesso as exc:
            return E.erro(self, str(exc), self.title())
        self.destroy()


class AbaUsuarios(ttk.Frame):
    COLUNAS = (("nome", "Nome", 260, "w"), ("login", "Usuário", 150, "w"), ("perfil", "Perfil", 150, "w"), ("email", "E-mail", 220, "w"),
               ("telefone", "Telefone", 140, "center"), ("acesso", "Último acesso", 150, "center"), ("situacao", "Situação", 150, "center"))
    SITUACOES = {"Ativos": lambda u: u["ativo"], "Inativos": lambda u: not u["ativo"], "Ativos e inativos": lambda u: True}

    def __init__(self, pai, app, ao_mudar):
        super().__init__(pai, padding=(0, 9, 0, 0))
        self.app, self.ao_mudar, self.itens = app, ao_mudar, {}
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)
        cards = ttk.Frame(self)
        cards.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        self.cards = {}
        for i, (k, titulo, icone) in enumerate((("ativos", "Usuários ativos", "usuarios"), ("admins", "Administradores", "cadeado"),
                                                ("provisoria", "Com senha provisória", "alertas"), ("perfis", "Perfis de acesso", "camadas"))):
            cards.columnconfigure(i, weight=1, uniform="card")
            self.cards[k] = Card(cards, titulo, icone)
            self.cards[k].grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 3, 0 if i == 3 else 3))
        barra = ttk.Frame(self)
        barra.grid(row=1, column=0, sticky="ew", pady=(0, 5))
        self.v_texto, self.v_situacao = tk.StringVar(self), tk.StringVar(self, "Ativos")
        CampoFiltro(barra, self.v_texto, "Filtrar por nome, usuário ou perfil", 38).pack(side="left")
        ttk.Combobox(barra, textvariable=self.v_situacao, values=list(self.SITUACOES), state="readonly", width=16).pack(side="left", padx=6)
        UI.botao(ttk.Button(barra, text="Novo usuário", style="Accent.TButton", command=self.novo), "novo", E.BRANCO).pack(side="right")
        q, self.tv = E.tabela_com_rolagem(self, self.COLUNAS, 6, ("telefone", "email"), selectmode="browse")
        q.grid(row=2, column=0, sticky="nsew")
        self.tv.tag_configure("inativo", foreground=E.TEXTO_SUAVE)
        self.tv.bind("<<TreeviewSelect>>", lambda e: self._estado())
        self.tv.bind("<Double-1>", lambda e: self.editar() if self.tv.identify_region(e.x, e.y) == "cell" else None)
        self.tv.bind("<Return>", lambda e: self.editar())
        acoes = ttk.Frame(self)
        acoes.grid(row=3, column=0, sticky="ew", pady=6)
        self.bt_editar = ttk.Button(acoes, text="Abrir cadastro", command=self.editar)
        self.bt_situacao = ttk.Button(acoes, text="Inativar", width=10, command=self.mudar_situacao)
        for b in (self.bt_editar, self.bt_situacao):
            b.pack(side="left", padx=(0, 4))
        ttk.Button(acoes, text="Gerar código de recuperação", command=self.gerar_codigo).pack(side="right")
        for v in (self.v_texto, self.v_situacao):
            v.trace_add("write", lambda *_: self._mostrar())

    def atualizar(self):
        self.itens = {str(u["id"]): u for u in acesso.listar()}
        ativos = [u for u in self.itens.values() if u["ativo"]]
        inativos = len(self.itens) - len(ativos)
        self.cards["ativos"].definir(len(ativos), qtd(inativos, "inativo", "inativos") if inativos else "")
        self.cards["admins"].definir(sum(u["perfil_id"] == acesso.ADMIN for u in ativos))
        self.cards["provisoria"].definir(sum(u["trocar_senha"] for u in ativos))
        self.cards["perfis"].definir(len(acesso.perfis()))
        self._mostrar()

    def _mostrar(self):
        termos, passa, sel = simplificar(self.v_texto.get()).split(), self.SITUACOES[self.v_situacao.get()], self.tv.selection()
        self.tv.delete(*self.tv.get_children())
        for iid, u in self.itens.items():
            if passa(u) and all(t in simplificar(f"{u['nome']} {u['login']} {u['perfil']}") for t in termos):
                situacao = "Inativo" if not u["ativo"] else "Senha provisória" if u["trocar_senha"] else "Ativo"
                self.tv.insert("", "end", iid=iid, tags=("impar" if len(self.tv.get_children()) % 2 else "par", *(() if u["ativo"] else ("inativo",))), values=(
                    u["nome"], u["login"], u["perfil"], u["email"], u["telefone"], data_br(u["ultimo_acesso"]) if u["ultimo_acesso"] else NUNCA, situacao))
        self.tv.selection_set([i for i in sel if self.tv.exists(i)])
        self._estado()

    def atual(self):
        sel = self.tv.selection()
        return self.itens.get(sel[0]) if sel else None

    def _estado(self):
        u = self.atual()
        self.bt_editar.state(["!disabled" if u else "disabled"])
        self.bt_situacao.state(["!disabled" if u and u["id"] != (acesso.usuario() or {}).get("id") else "disabled"])
        self.bt_situacao.configure(text="Reativar" if u and not u["ativo"] else "Inativar")

    def _abrir(self, u=None):
        j = FichaUsuario(self, u)
        self.wait_window(j)
        if j.salvo_id and self.winfo_exists():
            self.app.avisar("Usuário salvo")
            self.app.conta_mudou()
            self.ao_mudar()
            if self.tv.exists(str(j.salvo_id)):
                self.tv.selection_set(str(j.salvo_id))

    def novo(self):
        self._abrir()

    def editar(self):
        if self.atual():
            self._abrir(self.atual())

    def mudar_situacao(self):
        u = self.atual()
        if not u or u["ativo"] and not E.confirmar(self, "Inativar usuário", f"Inativar {u['nome']}?\n\nA pessoa não entra mais no programa. O que ela "
                                                   "registrou continua, e dá para reativar depois."):
            return
        acesso.mudar_situacao(u["id"], not u["ativo"])
        self.app.avisar(f"{u['nome']}: usuário {'inativado' if u['ativo'] else 'reativado'}")
        self.ao_mudar()

    def gerar_codigo(self):
        if E.confirmar(self, "Código de recuperação", "Gerar um código novo? O anterior deixa de valer."):
            acesso_tela.JanelaCodigo(self, acesso.novo_codigo())


class AbaPerfis(ttk.Frame):
    """Perfis à esquerda; à direita, o que o perfil escolhido pode fazer."""

    def __init__(self, pai, app, ao_mudar):
        super().__init__(pai, padding=(0, 9, 0, 0))
        self.app, self.ao_mudar, self.itens, self._id, self._gravado = app, ao_mudar, {}, acesso.ADMIN, None
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)
        lado = ttk.Frame(self)
        lado.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        lado.rowconfigure(0, weight=1)
        q, self.tv = E.tabela_com_rolagem(lado, (("nome", "Perfil", 190, "w"), ("usuarios", "Usuários", 90, "center")), 6, selectmode="browse")
        q.grid(row=0, column=0, columnspan=3, sticky="nsew")
        self.tv.bind("<<TreeviewSelect>>", lambda e: self._escolheu())
        self.bt_novo = UI.botao(ttk.Button(lado, text="Novo perfil", command=self.novo), "novo", E.TEXTO)
        self.bt_duplicar = ttk.Button(lado, text="Duplicar", command=self.duplicar)
        self.bt_excluir = ttk.Button(lado, text="Excluir", style="Perigo.TButton", command=self.excluir)
        for n, b in enumerate((self.bt_novo, self.bt_duplicar, self.bt_excluir)):
            b.grid(row=1, column=n, sticky="w", padx=(0, 4), pady=6)

        c, f = secao(self, "O que o perfil pode fazer")
        c.grid(row=0, column=1, sticky="nsew")
        f.columnconfigure(1, weight=1)
        self.v_nome, self.v_descricao = tk.StringVar(self), tk.StringVar(self)
        self.campos = []
        for n, (rotulo, v) in enumerate((("Nome", self.v_nome), ("Descrição", self.v_descricao))):
            tk.Label(f, text=rotulo, bg=E.BRANCO, fg=E.TEXTO, font=E.F_NORMAL).grid(row=n, column=0, sticky="w", padx=(0, 12), pady=2)
            w = ttk.Entry(f, textvariable=v)
            w.grid(row=n, column=1, sticky="ew", pady=2)
            self.campos.append(w)
        rolavel = AreaRolavel(f, E.BRANCO)              # na janela mínima as permissões não cabem, e Salvar fica sempre à vista
        rolavel.canvas.configure(width=370, height=100)
        rolavel.grid(row=2, column=0, columnspan=2, sticky="nsew", pady=(6, 0))
        q = rolavel.corpo
        q.columnconfigure((0, 1), weight=1, uniform="lado")
        self.v = {}
        colunas, alturas = [tk.Frame(q, bg=E.BRANCO) for _ in range(2)], [0, 0]
        for i, col in enumerate(colunas):
            col.grid(row=0, column=i, sticky="new", padx=(0, 10))
        for grupo, itens in acesso.PERMISSOES:
            i = alturas.index(min(alturas))             # o grupo entra na coluna mais curta
            alturas[i] += len(itens) + 1.5
            tk.Label(colunas[i], text=grupo, bg=E.BRANCO, fg=E.TERRACOTA, font=E.F_NEGRITO).pack(anchor="w", pady=(6, 1))
            for chave, rotulo in itens:
                self.v[chave] = tk.BooleanVar(self)
                ck = ttk.Checkbutton(colunas[i], text=rotulo, variable=self.v[chave])
                ck.pack(anchor="w", pady=1)
                self.campos.append(ck)
        pe = tk.Frame(f, bg=E.BRANCO)
        pe.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        f.rowconfigure(2, weight=1)
        self.bt_salvar = ttk.Button(pe, text="Salvar perfil", style="Accent.TButton", command=self.salvar)
        self.bt_salvar.pack(side="right", anchor="s")
        self.lb = tk.Label(pe, bg=E.BRANCO, fg=E.TEXTO_SUAVE, font=E.F_PEQUENA, anchor="w")
        self.lb.pack(side="left", anchor="s")

    # ------------------------------------------------------------ dados
    def atualizar(self):
        self.itens = {p["id"]: p for p in acesso.perfis()}
        if self._id not in self.itens:
            self._id = acesso.ADMIN
        self.tv.delete(*self.tv.get_children())
        for n, p in enumerate(self.itens.values()):
            self.tv.insert("", "end", iid=str(p["id"]), tags=("impar" if n % 2 else "par",), values=(p["nome"], p["usuarios"] or ""))
        self._gravado = None
        self._carregar(self.itens[self._id])

    def _carregar(self, p):
        """p sem id: perfil novo, ainda não gravado."""
        self._id = p.get("id")
        self.tv.selection_set([str(self._id)] if self._id else [])
        self.v_nome.set(p["nome"])
        self.v_descricao.set(p["descricao"])
        admin = self._id == acesso.ADMIN
        for chave, v in self.v.items():
            v.set(admin or chave in p["permissoes"])
        for w in self.campos:
            w.state(["disabled" if admin else "!disabled"])
        for b, vale in ((self.bt_salvar, not admin), (self.bt_duplicar, self._id), (self.bt_excluir, self._id and not admin)):
            b.state(["!disabled" if vale else "disabled"])
        self.lb.configure(text="O Administrador pode tudo e não é alterado." if admin else
                          "Usuários, perfis e backup são sempre só do Administrador.")
        self._gravado = self._digitado()

    def _digitado(self):
        return self.v_nome.get(), self.v_descricao.get(), frozenset(c for c, v in self.v.items() if v.get())

    def _pode_sair(self) -> bool:
        """Antes de trocar de perfil: salva ou descarta o que mudou. False se a pessoa desistir."""
        if self._gravado is None or self._digitado() == self._gravado:
            return True
        r = E.messagebox.askyesnocancel("Perfis de acesso", f"Salvar as alterações do perfil {self.v_nome.get() or 'novo'}?", parent=self)
        return r is False or bool(r) and self.salvar()

    def _escolheu(self):
        sel = self.tv.selection()
        novo = int(sel[0]) if sel else None
        if novo is None or novo == self._id:
            return
        if self._pode_sair():
            self._gravado = None
            self._carregar(self.itens[novo])
        else:
            self.tv.selection_set([str(self._id)] if self._id else [])

    # ------------------------------------------------------------ ações
    def _comecar(self, p):
        if self._pode_sair():
            self._carregar(p)
            self.campos[0].focus_set()
            self.campos[0].select_range(0, "end")

    def novo(self):
        self._comecar({"nome": "", "descricao": "", "permissoes": set()})

    def duplicar(self):
        p = self.itens[self._id]
        self._comecar({**p, "id": None, "nome": f"{p['nome'][:32]} (cópia)", "permissoes": set(self.v) if p["id"] == acesso.ADMIN else p["permissoes"]})

    def salvar(self) -> bool:
        nome, descricao, permissoes = self._digitado()
        try:
            self._id = acesso.salvar_perfil(nome, descricao, permissoes, self._id)
        except acesso.ErroAcesso as exc:
            E.erro(self, str(exc), "Perfis de acesso")
            return False
        self._gravado = None
        self.app.avisar("Perfil salvo. Vale a partir da próxima entrada de cada pessoa")
        self.ao_mudar()
        return True

    def excluir(self):
        p = self.itens[self._id]
        if E.confirmar(self, "Excluir perfil", f"Excluir o perfil {p['nome']}?"):
            try:
                acesso.excluir_perfil(p["id"])
            except acesso.ErroAcesso as exc:
                return E.erro(self, str(exc), "Excluir perfil")
            self._gravado = None
            self.ao_mudar()


class TelaUsuarios(ttk.Frame):
    def __init__(self, pai, app):
        super().__init__(pai)
        self.app = app
        cabecalho(self, "Usuários e perfis", "Quem entra no programa e o que cada pessoa pode ver e fazer.").pack(fill="x", pady=(0, 6))
        self.nb = ttk.Notebook(self)
        self.usuarios, self.perfis = AbaUsuarios(self.nb, app, self.ao_mostrar), AbaPerfis(self.nb, app, self.ao_mostrar)
        self.nb.add(self.usuarios, text="Usuários")
        self.nb.add(self.perfis, text="Perfis de acesso")
        self.inicio = self._montar_inicio()

    def _montar_inicio(self):
        """Enquanto o programa abre sem senha."""
        c = E.cartao(self)
        f = tk.Frame(c, bg=E.BRANCO)
        f.pack(padx=34, pady=26)
        UI.icone(f, "cadeado", E.TERRACOTA, E.BRANCO, 34).pack()
        tk.Label(f, text="O programa ainda abre sem senha", bg=E.BRANCO, fg=E.TEXTO, font=E.fonte_titulo(16)).pack(pady=(10, 4))
        tk.Label(f, text="Cadastre o administrador para começar. Depois, crie os usuários da equipe e escolha o perfil de cada um: "
                         "Gerente, Vendedor, Operador ou um perfil seu.", bg=E.BRANCO, fg=E.TEXTO_SUAVE, font=E.F_NORMAL, wraplength=round(430 * UI.escala(self)),
                 justify="center").pack(pady=(0, 16))
        UI.botao(ttk.Button(f, text="Cadastrar administrador", style="Accent.TButton", command=self.comecar), "conta", E.BRANCO).pack()
        return c

    def ao_mostrar(self):
        if acesso.ativo():
            self.inicio.place_forget()
            self.nb.pack(fill="both", expand=True)
            if self.perfis._gravado is None or self.perfis._digitado() == self.perfis._gravado:
                self.perfis.atualizar()                 # não descarta o que está sendo alterado
            self.usuarios.atualizar()
        else:
            self.nb.pack_forget()
            self.inicio.place(relx=.5, rely=.46, anchor="center")

    def comecar(self):
        j = JanelaAdministrador(self)
        self.wait_window(j)
        if j.codigo:
            self.app.conta_mudou()
            self.ao_mostrar()
            acesso_tela.JanelaCodigo(self, j.codigo)
