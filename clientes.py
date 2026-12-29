"""Tela Clientes: cadastro de pessoas físicas e jurídicas, com conferência de CPF/CNPJ e busca de endereço pelo CEP."""
import re
import tkinter as tk
from tkinter import filedialog, ttk

import acesso
import clientes_dados as C
import dados_empresa
import database
import emitente
import estilo as E
import exportacao
import leads
import paths
import ui_icons as UI
from busca import simplificar
from campanhas import Janela, qtd
from componentes import CampoFiltro, Card, cabecalho, data_br, restringir, secao
from funil_dados import mostrar_data
from tarefa import Tarefa


def digitos(texto) -> str:
    return re.sub(r"[^0-9]", "", texto)


class JanelaCliente(Janela):
    """Cria ou edita um cliente. salvo_id traz o id depois de gravar; abrir_id, o de outro cadastro que a pessoa pediu para ver."""

    def __init__(self, pai, app, cliente=None, sugestao=None, lead_id=None, completar=False):
        super().__init__(pai, "Editar cliente" if cliente else "Novo cliente", "Salvar")
        self.app, self.cliente, self.lead_id, self.salvo_id, self.abrir_id = app, cliente, lead_id, None, None
        self.bind("<Return>", self._enter)
        dados = dict(cliente or sugestao or {})
        if cliente:
            dados.update(documento=cliente["documento_formatado"], nascimento=mostrar_data(cliente["nascimento"]))
        self.v = {c: tk.StringVar(self, dados.get(c) or "") for c in C.CAMPOS if c != "observacao"}
        if not self.v["tipo"].get():
            self.v["tipo"].set(C.FISICA)
        self.w, self._por_tipo = {}, {C.FISICA: [], C.JURIDICA: []}
        self._montar_identificacao()
        self._montar_contato()
        self._montar_endereco()
        self.corpo.columnconfigure((0, 1), weight=1, uniform="lado")
        f = self._quadro(2, 1, "Observação")
        f.rowconfigure(0, weight=1)
        self.tx = E.area_texto(f, width=30, height=2)
        self.tx.insert("1.0", dados.get("observacao") or "")
        self.tx.bind("<Tab>", lambda e: (e.widget.tk_focusNext().focus_set(), "break")[1])
        self.tx.grid(row=0, column=0, columnspan=4, sticky="nsew", pady=3)
        self._cep = digitos(self.v["cep"].get())        # só consulta sozinho quando o CEP muda
        self.v["tipo"].trace_add("write", lambda *_: self._mudou_tipo())
        self.v["documento"].trace_add("write", lambda *_: self._conferir_documento())
        self.v["cep"].trace_add("write", lambda *_: self._mudou_cep())
        self._mudou_tipo()
        self._montar_completar()
        self.abrir(self.w["documento"])
        if sugestao and len(self._cep) == 8:
            self.buscar_cep()
        if completar:
            self.completar()

    # ------------------------------------------------------------ montagem
    def _quadro(self, linha, coluna, titulo):
        c, f = secao(self.corpo, titulo)
        c.grid(row=linha, column=coluna, sticky="nsew", padx=(0 if coluna == 0 else 12, 0), pady=(0, 8))
        f.columnconfigure((1, 3), weight=1)
        return f

    def _entrada(self, f, linha, coluna, rotulo, chave, span=1, so=None, largura=17):
        lb = ttk.Label(f, text=rotulo)
        lb.grid(row=linha, column=coluna, sticky="w", padx=(0 if coluna == 0 else 12, 8), pady=3)
        w = self.w[chave] = ttk.Entry(f, textvariable=self.v[chave], width=largura)
        w.grid(row=linha, column=coluna + 1, columnspan=span, sticky="ew", pady=3)
        if so:
            self._por_tipo[so] += [lb, w]
        return lb

    def _com_busca(self, f, linha, rotulo, chave, texto, acao):
        """Campo com botão de consulta e um aviso na linha de baixo."""
        lb = ttk.Label(f, text=rotulo)
        lb.grid(row=linha, column=0, sticky="w", padx=(0, 8), pady=3)
        q = ttk.Frame(f)
        q.grid(row=linha, column=1, columnspan=3, sticky="ew", pady=3)
        self.w[chave] = ttk.Entry(q, textvariable=self.v[chave], width=22)
        self.w[chave].pack(side="left")
        bt = ttk.Button(q, text=texto, command=acao)
        bt.pack(side="left", padx=6)
        aviso = ttk.Label(f, style="Suave.TLabel", width=1)
        aviso.grid(row=linha + 1, column=1, columnspan=3, sticky="ew")
        return lb, bt, aviso

    def _montar_identificacao(self):
        tipos = ttk.Frame(self.corpo)
        tipos.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 6))
        for tipo, nome in C.TIPOS.items():
            ttk.Radiobutton(tipos, text=nome, value=tipo, variable=self.v["tipo"]).pack(side="left", padx=(0, 18))
        f = self._quadro(1, 0, "Identificação")
        self.lb_doc, self.bt_cnpj, self.av_doc = self._com_busca(f, 0, "CPF", "documento", "Buscar CNPJ", self.buscar_cnpj)
        self.lb_nome = self._entrada(f, 2, 0, "Nome completo", "nome", 3)
        self._entrada(f, 3, 0, "RG", "rg", so=C.FISICA)
        self._entrada(f, 3, 2, "Nascimento", "nascimento", so=C.FISICA)
        self._entrada(f, 3, 0, "Nome fantasia", "nome_fantasia", so=C.JURIDICA)
        self._entrada(f, 3, 2, "Contato", "contato", so=C.JURIDICA)
        self._entrada(f, 4, 0, "Inscrição estadual", "inscricao_estadual", so=C.JURIDICA)
        self._entrada(f, 4, 2, "Inscrição municipal", "inscricao_municipal", so=C.JURIDICA)
        self._entrada(f, 5, 0, "Atividade", "atividade")
        ttk.Label(f, text="Origem").grid(row=5, column=2, sticky="w", padx=(12, 8), pady=3)
        self.w["origem"] = ttk.Combobox(f, textvariable=self.v["origem"], values=C.ORIGENS, width=15)
        self.w["origem"].grid(row=5, column=3, sticky="ew", pady=3)
        self.w["documento"].bind("<FocusOut>", lambda e: self._pontuar("documento", self._documento_pontuado))

    def _montar_completar(self):
        """Busca do que falta na ficha de empresa. O espaço do resultado já fica reservado, porque a janela tem tamanho fixo."""
        self.bt_completar = ttk.Button(self.corpo, text="Completar dados", command=self.completar)
        self.bt_completar.grid(row=0, column=1, sticky="e", pady=(0, 6))
        q = ttk.Frame(self.corpo, height=58)
        q.grid(row=3, column=0, columnspan=2, sticky="ew")
        q.pack_propagate(False)
        self.av_completar = ttk.Label(q, style="Suave.TLabel", justify="left",
                                      text="Completar dados procura o que falta no site da empresa e nos dados públicos do CNPJ.")
        self.av_completar.pack(anchor="nw", fill="x")
        q.bind("<Configure>", lambda e: self.av_completar.configure(wraplength=max(100, e.width - 4)))
        self._por_tipo[C.JURIDICA] += [self.bt_completar, q]

    def _montar_contato(self):
        f = self._quadro(2, 0, "Contato")
        self._entrada(f, 0, 0, "Celular", "celular")
        self._entrada(f, 0, 2, "Telefone fixo", "telefone")
        self._entrada(f, 1, 0, "E-mail", "email")
        self._entrada(f, 1, 2, "Site", "site")
        for c in ("celular", "telefone"):
            self.w[c].bind("<FocusOut>", lambda e, c=c: self._pontuar(c, C.formatar_telefone))

    def _montar_endereco(self):
        f = self._quadro(1, 1, "Endereço")
        _, self.bt_cep, self.av_cep = self._com_busca(f, 0, "CEP", "cep", "Buscar CEP", self.buscar_cep)
        self._entrada(f, 2, 0, "Logradouro", "logradouro", 3)
        self._entrada(f, 3, 0, "Número", "numero")
        self._entrada(f, 3, 2, "Complemento", "complemento")
        self._entrada(f, 4, 0, "Bairro", "bairro")
        self._entrada(f, 4, 2, "Município", "municipio")
        ttk.Label(f, text="UF").grid(row=5, column=0, sticky="w", pady=3)
        self.w["uf"] = ttk.Combobox(f, textvariable=self.v["uf"], values=["", *C.UFS], state="readonly", width=6)
        self.w["uf"].grid(row=5, column=1, sticky="w", pady=3)

    # ------------------------------------------------------------ enquanto a pessoa digita
    def _enter(self, ev):
        """Enter no CEP ou no CNPJ faz a consulta; nos outros campos, salva."""
        if isinstance(ev.widget, tk.Text):
            return
        if ev.widget is self.w["cep"]:
            return self.buscar_cep()
        if ev.widget is self.w["documento"] and self.v["tipo"].get() == C.JURIDICA:
            return self.buscar_cnpj()
        self.bt.invoke()

    def _pontuar(self, chave, funcao):
        novo = funcao(self.v[chave].get())
        if novo != self.v[chave].get():
            self.v[chave].set(novo)

    def _documento_pontuado(self, texto):
        try:
            return C.formatar_documento(C.normalizar_documento(self.v["tipo"].get(), texto))
        except ValueError:
            return texto

    def _mudou_tipo(self):
        tipo = self.v["tipo"].get()
        for t, widgets in self._por_tipo.items():
            for w in widgets:
                (w.grid if t == tipo else w.grid_remove)()
        juridica = tipo == C.JURIDICA
        self.lb_doc.configure(text="CNPJ" if juridica else "CPF")
        self.lb_nome.configure(text="Razão social" if juridica else "Nome completo")
        if juridica:
            self.bt_cnpj.pack(side="left", padx=6)
        else:
            self.bt_cnpj.pack_forget()
        self._conferir_documento()
        self.update_idletasks()
        if self.winfo_viewable():       # os campos mudam conforme o tipo, e a janela tem tamanho fixo
            E.centralizar(self, self.master.winfo_toplevel())

    def _conferir_documento(self):
        """Só reclama depois que o documento está completo."""
        tipo, texto = self.v["tipo"].get(), self.v["documento"].get()
        tamanho = len(re.sub(r"[./\s-]", "", texto))
        completo = 11 if tipo == C.FISICA else 14
        aviso, cor = "" if tamanho else "Pode ficar em branco e ser preenchido depois.", E.TEXTO_SUAVE
        if tamanho >= completo:
            try:
                C.normalizar_documento(tipo, texto)
                aviso, cor = ("CPF válido" if tipo == C.FISICA else "CNPJ válido"), E.POSITIVO
            except ValueError as exc:
                aviso, cor = str(exc), E.NEGATIVO
        self.av_doc.configure(text=aviso, foreground=cor)

    # ------------------------------------------------------------ consultas pela internet
    def _mudou_cep(self):
        cep = digitos(self.v["cep"].get())
        if len(cep) == 8 and cep != self._cep:
            self.buscar_cep()
        elif len(cep) != 8:
            self._cep = cep
            self.av_cep.configure(text="")

    def buscar_cep(self):
        cep = self._cep = digitos(self.v["cep"].get())
        self._consultar(lambda: emitente.consultar_cep(cep), self.bt_cep, self.av_cep, lambda: digitos(self.v["cep"].get()) == cep,
                        lambda d: ("Endereço preenchido." if self.v["numero"].get().strip() else "Endereço preenchido. Informe o número.")
                        if d.get("logradouro") else
                        "Este CEP não traz a rua. Preencha o logradouro e o bairro.")

    def buscar_cnpj(self):
        texto = self.v["documento"].get()
        try:
            cnpj = emitente.normalizar_cnpj(texto)
        except ValueError as exc:
            return self.av_doc.configure(text=str(exc), foreground=E.NEGATIVO)
        self._consultar(lambda: emitente.consultar_cnpj(cnpj), self.bt_cnpj, self.av_doc,
                        lambda: self.v["tipo"].get() == C.JURIDICA and re.sub(r"[./\s-]", "", self.v["documento"].get()).upper() == cnpj,
                        lambda d: "Dados preenchidos. Confira antes de salvar.")

    def _consultar(self, funcao, bt, aviso, ainda_vale, mensagem):
        antes = {c: v.get() for c, v in self.v.items()}
        bt.state(["disabled"])
        aviso.configure(text="Consultando…", foreground=E.TEXTO_SUAVE)

        def ok(dados):
            if not ainda_vale():        # o número mudou durante a consulta
                return bt.state(["!disabled"])
            bt.state(["!disabled"])
            if dados.get("razao_social"):
                dados["nome"] = dados["razao_social"]
            if dados.get("cep"):
                n = digitos(dados["cep"])
                self._cep, dados["cep"] = n, f"{n[:5]}-{n[5:]}"
            if dados.get("telefone"):
                dados["telefone"] = C.formatar_telefone(dados["telefone"])
            for c, novo in dados.items():
                if c in self.v and self.v[c].get() == antes[c]:         # não troca o que foi digitado durante a consulta
                    self.v[c].set(novo)
            aviso.configure(text=mensagem(dados), foreground=E.TEXTO_SUAVE)

        def falha(exc):
            bt.state(["!disabled"])
            if not isinstance(exc, emitente.ErroConsulta):
                self.app.registrar_erro(exc)
            if ainda_vale():
                aviso.configure(text=str(exc), foreground=E.NEGATIVO)

        Tarefa(self, lambda c, p: funcao(), None, ok, falha)

    # nomes dos campos no aviso de onde vieram; o endereço conta como um só
    NOMES = {"documento": "CNPJ", "nome": "razão social", "nome_fantasia": "nome fantasia", "contato": "contato", "email": "e-mail",
             "celular": "celular", "telefone": "telefone fixo", "atividade": "atividade", "inscricao_estadual": "inscrição estadual",
             **dict.fromkeys(C.ENDERECO, "endereço")}

    def completar(self):
        """Procura na internet o que falta. Só preenche o que está em branco e não troca o que for digitado enquanto procura."""
        antes = {c: v.get() for c, v in self.v.items()}
        self.bt_completar.state(["disabled"])

        def andamento(texto):
            self.av_completar.configure(text=texto, foreground=E.TEXTO_SUAVE)

        def ok(r):
            self.bt_completar.state(["!disabled"])
            por_fonte = {}
            for c, novo in r["valores"].items():
                if self.v["tipo"].get() != C.JURIDICA or self.v[c].get() != antes[c]:
                    continue
                if c == "cep":
                    self._cep = digitos(novo)           # o endereço já veio junto
                self.v[c].set(novo)
                por_fonte.setdefault(r["fontes"][c], {})[self.NOMES[c]] = True
            textos = [f"{', '.join(nomes)} ({fonte})" for fonte, nomes in por_fonte.items()]
            inicio = f"Preenchido: {'; '.join(textos)}. Confira antes de salvar." if textos else "Nenhum dado novo encontrado."
            self.av_completar.configure(text=" ".join([inicio, *r["avisos"]]), foreground=E.TEXTO)

        def falha(exc):
            self.bt_completar.state(["!disabled"])
            self.app.registrar_erro(exc)
            self.av_completar.configure(text="Não foi possível procurar os dados. Preencha manualmente.", foreground=E.NEGATIVO)

        andamento("Procurando o que falta…")
        Tarefa(self, lambda c, p: dados_empresa.completar(antes, p), andamento, ok, falha)

    # ------------------------------------------------------------ gravar
    def confirmar(self):
        dados = {**{c: v.get() for c, v in self.v.items()}, "observacao": self.tx.get("1.0", "end")}
        try:
            self.salvo_id = C.salvar(dados, self.cliente and self.cliente["id"], self.lead_id)
        except C.DocumentoRepetido as exc:
            if E.confirmar(self, self.title(), f"{exc}\n\nAbrir esse cadastro? O que foi digitado aqui não será salvo."):
                self.abrir_id = exc.cliente_id
                self.destroy()
            return
        except ValueError as exc:
            return E.erro(self, str(exc), self.title())
        self.destroy()


def cadastrar(pai, app, cliente=None, sugestao=None, lead_id=None, completar=False):
    """Abre a janela e devolve o id do cliente gravado, ou None."""
    while True:
        j = JanelaCliente(pai, app, cliente, sugestao, lead_id, completar)
        pai.wait_window(j)
        if j.abrir_id is None:
            break
        cliente, sugestao, lead_id, completar = C.obter(j.abrir_id), None, None, False
    if j.salvo_id:
        app.avisar("Cliente salvo")
        app.dados_alterados()
    return j.salvo_id


def cadastrar_lead(pai, app, lead):
    """Cadastra uma empresa captada. Se ela já é cliente, abre o cadastro dela. lead precisa ter o id do lead em "id"."""
    existente = C.do_lead(lead["id"])
    if existente:
        cliente = C.obter(existente)
        return cadastrar(pai, app, cliente, completar=cliente["tipo"] == C.JURIDICA and not cliente["documento"])
    return cadastrar(pai, app, None, C.sugerir(lead), lead["id"], completar=True)


def importar(pai, app, registros) -> int:
    """Cadastra as empresas captadas e avisa quantas entraram."""
    n = C.importar(registros)
    app.avisar(qtd(n, "cliente importado", "clientes importados") if n else "Nenhum cliente novo")
    if n:
        app.dados_alterados()
    return n


class JanelaImportar(Janela):
    """Escolhe uma busca e as empresas dela que entram no cadastro. Quem já é cliente não aparece."""

    TODAS = "Todas as empresas captadas"
    COLUNAS = (("nome", "Empresa", 290, "w"), ("telefone", "Telefone", 140, "center"), ("categoria", "Categoria", 170, "w"),
               ("cidade", "Cidade", 130, "w"))

    def __init__(self, pai, app):
        super().__init__(pai, "Importar da busca", "Importar")
        self.app, self.importados, self.registros = app, 0, []
        self.origens = {}
        for b in leads.buscas():
            if b["encontrados"]:
                local = ", ".join(t for t in (b["bairro"], b["cidade"]) if t)
                self.origens[f"{b['tipo']} em {local} - {b['uf']} · {data_br(b['criada_em'])} · nº {b['id']}"] = b["id"]
        self.origens[self.TODAS] = None
        self.cb = self.campo(0, "Busca", ttk.Combobox(self.corpo, values=list(self.origens), state="readonly", width=70))
        self.cb.current(0)
        self.cb.bind("<<ComboboxSelected>>", lambda e: self._carregar())
        self.v_texto = tk.StringVar(self)
        en = self.campo(1, "Filtrar", ttk.Entry(self.corpo, textvariable=self.v_texto))
        self.v_texto.trace_add("write", lambda *_: self._mostrar())
        q, self.tv = E.tabela_com_rolagem(self.corpo, self.COLUNAS, 11, selectmode="extended")
        q.grid(row=2, column=0, columnspan=2, sticky="nsew", pady=(6, 4))
        self.corpo.rowconfigure(2, weight=1)
        self.tv.bind("<<TreeviewSelect>>", lambda e: self._contar())
        self.tv.bind("<Control-a>", lambda e: self._todas())
        linha = ttk.Frame(self.corpo)
        linha.grid(row=3, column=0, columnspan=2, sticky="ew")
        ttk.Button(linha, text="Selecionar todas", command=self._todas).pack(side="left")
        self.lb = ttk.Label(linha, style="Suave.TLabel")
        self.lb.pack(side="left", padx=10)
        # com 600 ou mais, estilo.adaptar_rotulos refaria a quebra com a janela já aberta, e a linha a mais cortaria os botões
        ttk.Label(self.corpo, text="Entram com nome, telefone, e-mail, site e endereço. O CNPJ não vem do Google: abra a ficha e use "
                                   "Completar dados.", style="Suave.TLabel", wraplength=580).grid(row=4, column=0, columnspan=2, sticky="w", pady=(6, 0))
        self._carregar()
        self.abrir(en)

    def _carregar(self):
        todas, clientes = leads.listar(self.origens[self.cb.get()]), C.ja_cadastrados()
        self.registros = [r for r in todas if r["id"] not in clientes]
        self.fora = len(todas) - len(self.registros)
        for r in self.registros:
            r["_busca"] = simplificar(" ".join((r["nome"], r["telefone"], r["categoria"], r["cidade"])))
        self._mostrar()

    def _mostrar(self):
        termos = simplificar(self.v_texto.get()).split()
        self.tv.delete(*self.tv.get_children())
        for r in self.registros:
            if all(t in r["_busca"] for t in termos):
                self.tv.insert("", "end", iid=str(r["id"]), values=[r[c] for c, *_ in self.COLUNAS],
                               tags=("impar" if len(self.tv.get_children()) % 2 else "par",))
        self._contar()

    def _todas(self):
        self.tv.selection_set(self.tv.get_children())
        return "break"

    def _contar(self):
        n, total = len(self.tv.selection()), len(self.tv.get_children())
        frase = f"{n} de {total} selecionadas" if total else "Nenhuma empresa para importar"
        if self.fora:
            frase += f" · {qtd(self.fora, 'já é cliente', 'já são clientes')}"
        self.lb.configure(text=frase)
        self.bt.configure(text=f"Importar {n}" if n else "Importar")
        self.bt.state(["!disabled" if n else "disabled"])

    def confirmar(self):
        ids = set(self.tv.selection())
        self.importados = importar(self, self.app, [r for r in self.registros if str(r["id"]) in ids])
        self.destroy()


class TelaClientes(ttk.Frame):
    COLUNAS = (("nome", "Nome ou razão social", 280, "w"), ("documento_formatado", "CPF/CNPJ", 160, "center"),
               ("nome_fantasia", "Nome fantasia", 200, "w"), ("fone", "Telefone", 130, "center"), ("email", "E-mail", 210, "w"),
               ("cidade_uf", "Cidade", 160, "w"), ("situacao", "Situação", 80, "center"))
    TIPOS = {"Todos os tipos": None, **{nome: t for t, nome in C.TIPOS.items()}}
    SITUACOES = {"Ativos": lambda r: r["ativo"], "Sem CPF/CNPJ": lambda r: r["ativo"] and not r["documento"],
                 "Inativos": lambda r: not r["ativo"], "Ativos e inativos": lambda r: True}

    def __init__(self, pai, app):
        super().__init__(pai)
        self.app, self.itens, self.visiveis = app, [], []
        self.columnconfigure(0, weight=1)
        self.rowconfigure(3, weight=1)
        topo = ttk.Frame(self)
        topo.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        cabecalho(topo, "Clientes", "Cadastro de pessoas físicas e jurídicas.").pack(side="left")
        UI.botao(ttk.Button(topo, text="Novo cliente", style="Accent.TButton", command=self.novo), "novo", E.BRANCO).pack(side="right")
        ttk.Button(topo, text="Importar da busca", command=self.importar).pack(side="right", padx=6)

        cards = ttk.Frame(self)
        cards.grid(row=1, column=0, sticky="ew", pady=(0, 6))
        self.cards = {}
        for i, (k, titulo, icone) in enumerate((("ativos", "Clientes ativos", "clientes"), (C.FISICA, "Pessoa física", "fornecedores"),
                                                (C.JURIDICA, "Pessoa jurídica", "licitacoes"), ("pendentes", "Sem CPF/CNPJ", "alertas"))):
            cards.columnconfigure(i, weight=1, uniform="card")
            self.cards[k] = Card(cards, titulo, icone)
            self.cards[k].grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 3, 0 if i == 3 else 3))

        barra = ttk.Frame(self)
        barra.grid(row=2, column=0, sticky="ew", pady=(0, 5))
        self.v_texto, self.v_tipo, self.v_situacao = tk.StringVar(self), tk.StringVar(self, "Todos os tipos"), tk.StringVar(self, "Ativos")
        CampoFiltro(barra, self.v_texto, "Filtrar por nome, documento ou cidade", 42).pack(side="left")
        for var, valores, largura in ((self.v_tipo, self.TIPOS, 16), (self.v_situacao, self.SITUACOES, 16)):
            ttk.Combobox(barra, textvariable=var, values=list(valores), state="readonly", width=largura).pack(side="left", padx=(6, 0))
        for v in (self.v_texto, self.v_tipo, self.v_situacao):
            v.trace_add("write", lambda *_: self._mostrar())
        self.lb_total = ttk.Label(barra, style="Suave.TLabel")
        self.lb_total.pack(side="left", padx=8)

        q, self.tv = E.tabela_com_rolagem(self, self.COLUNAS, 8, ("nome_fantasia", "email"), selectmode="browse")
        q.grid(row=3, column=0, sticky="nsew")
        self.tv.bind("<<TreeviewSelect>>", lambda e: self._estado())
        self.tv.bind("<Double-1>", lambda e: self.editar() if self.tv.identify_region(e.x, e.y) == "cell" else None)
        self.tv.bind("<Return>", lambda e: self.editar())
        self.tv.bind("<Button-3>", self._menu)
        self.lb_vazio = tk.Label(self.tv, bg=E.BRANCO, fg=E.TEXTO_SUAVE, font=E.F_NORMAL)

        acoes = ttk.Frame(self)
        acoes.grid(row=4, column=0, sticky="ew", pady=6)
        self.bt_editar = ttk.Button(acoes, text="Abrir cadastro", command=self.editar)
        self.bt_fone = ttk.Button(acoes, text="Copiar telefone", command=lambda: self.copiar("fone"))
        self.bt_doc = ttk.Button(acoes, text="Copiar CPF/CNPJ", command=lambda: self.copiar("documento_formatado"))
        self.bt_pedido = ttk.Button(acoes, text="Novo orçamento", command=self.novo_pedido)
        self.bt_situacao = ttk.Button(acoes, text="Inativar", width=10, command=self.mudar_situacao)
        self.bt_excluir = ttk.Button(acoes, text="Excluir", style="Perigo.TButton", command=self.excluir)
        for b in (self.bt_editar, self.bt_pedido, self.bt_fone, self.bt_doc, self.bt_situacao, self.bt_excluir):
            b.pack(side="left", padx=(0, 4))
        self.bt_xlsx = ttk.Button(acoes, text="Exportar Excel", command=lambda: self.exportar("xlsx"))
        self.bt_csv = ttk.Button(acoes, text="Exportar CSV", command=lambda: self.exportar("csv"))
        self.bt_xlsx.pack(side="right")
        self.bt_csv.pack(side="right", padx=4)
        restringir("dados.exportar", self.bt_xlsx, self.bt_csv)
        restringir("registros.excluir", self.bt_excluir)
        restringir("pedidos.criar", self.bt_pedido)
        self._mostrar()

    # ------------------------------------------------------------ dados
    def ao_mostrar(self):
        self.itens = C.listar()
        for r in self.itens:
            r["_busca"] = simplificar(" ".join(r[c] for c in ("nome", "nome_fantasia", "contato", "email", "cidade_uf", "telefone", "celular",
                                                              "documento_formatado")))
            r["_numeros"] = " ".join((r["documento"], digitos(r["telefone"]), digitos(r["celular"]))).lower()
        ativos = [r for r in self.itens if r["ativo"]]
        inativos = len(self.itens) - len(ativos)
        self.cards["ativos"].definir(len(ativos), qtd(inativos, "inativo", "inativos") if inativos else "")
        for t in C.TIPOS:
            self.cards[t].definir(sum(r["tipo"] == t for r in ativos))
        pendentes = sum(not r["documento"] for r in ativos)
        self.cards["pendentes"].definir(pendentes, "para completar" if pendentes else "")
        self._mostrar()

    def _passa(self, r, termos, numero) -> bool:
        tipo = self.TIPOS[self.v_tipo.get()]
        return (tipo in (None, r["tipo"]) and self.SITUACOES[self.v_situacao.get()](r)
                and (all(t in r["_busca"] for t in termos) or bool(numero) and numero in r["_numeros"]))

    def _mostrar(self):
        texto, sel = self.v_texto.get(), self.tv.selection()
        numero = re.sub(r"[./()\s-]", "", texto).lower()        # acha o CPF ou o telefone digitado com ou sem pontuação
        numero = numero if len(digitos(numero)) >= 3 else ""
        self.visiveis = [r for r in self.itens if self._passa(r, simplificar(texto).split(), numero)]
        self.tv.delete(*self.tv.get_children())
        for n, r in enumerate(self.visiveis):
            self.tv.insert("", "end", iid=str(r["id"]), values=[r[c] for c, *_ in self.COLUNAS], tags=("impar" if n % 2 else "par",))
        self.tv.selection_set([i for i in sel if self.tv.exists(i)])
        n, total = len(self.visiveis), len(self.itens)
        self.lb_total.configure(text=f"{n} de {total}" if n != total else "")
        if self.visiveis:
            self.lb_vazio.place_forget()
        else:
            self.lb_vazio.configure(text="Nenhum cliente atende ao filtro." if self.itens else
                                    "Nenhum cliente cadastrado. Clique em Novo cliente ou em Importar da busca.")
            self.lb_vazio.place(relx=0.5, rely=0.5, anchor="center")
        self._estado()

    def atual(self):
        sel = self.tv.selection()
        return next((r for r in self.visiveis if str(r["id"]) == sel[0]), None) if sel else None

    def _estado(self):
        r = self.atual()
        for b, ativo in ((self.bt_editar, r), (self.bt_pedido, r and r["ativo"]), (self.bt_fone, r and r["fone"]), (self.bt_doc, r and r["documento"]), (self.bt_situacao, r), (self.bt_excluir, r),
                         (self.bt_csv, self.visiveis), (self.bt_xlsx, self.visiveis)):
            b.state(["!disabled" if ativo else "disabled"])
        self.bt_situacao.configure(text="Reativar" if r and not r["ativo"] else "Inativar")

    # ------------------------------------------------------------ ações
    def _abrir(self, cliente=None):
        salvo = cadastrar(self, self.app, cliente)
        if salvo and self.winfo_exists():
            self.ao_mostrar()
            if self.tv.exists(str(salvo)):
                self.tv.selection_set(str(salvo))
                self.tv.see(str(salvo))

    def novo(self):
        self._abrir()

    def importar(self):
        if not leads.totais()["leads"]:
            return E.info(self, "Ainda não há empresas captadas. Faça uma busca em Buscar leads.", "Importar da busca")
        j = JanelaImportar(self, self.app)
        self.wait_window(j)
        if j.importados and self.winfo_exists():
            self.ao_mostrar()

    def editar(self):
        if self.atual():
            self._abrir(self.atual())

    def novo_pedido(self):
        r = self.atual()
        if r:
            self.app.mostrar("vendas")
            self.app.tela("vendas").novo(r["id"])

    def copiar(self, campo):
        r = self.atual()
        if r and r[campo]:
            self.clipboard_clear()
            self.clipboard_append(r[campo])
            self.app.avisar("Copiado para a área de transferência")

    def mudar_situacao(self):
        r = self.atual()
        if r:
            C.mudar_situacao(r["id"], not r["ativo"])
            self.app.avisar(f"{r['nome']}: cadastro {'inativado' if r['ativo'] else 'reativado'}")
            self.ao_mostrar()

    def excluir(self):
        acesso.exigir("registros.excluir")
        r = self.atual()
        if r and E.confirmar(self, "Excluir cliente", f"Excluir o cadastro de {r['nome']}?\n\nEsta ação não pode ser desfeita. "
                                                      "Para só tirar da lista, use Inativar."):
            try:
                C.excluir(r["id"])
            except ValueError as exc:
                return E.erro(self, str(exc), "Excluir cliente")
            self.app.avisar("Cliente excluído")
            self.ao_mostrar()

    def _menu(self, ev):
        iid = self.tv.identify_row(ev.y)
        if not iid:
            return
        self.tv.selection_set(iid)
        r = self.atual()
        m = tk.Menu(self, tearoff=0)
        m.add_command(label="Abrir cadastro…", command=self.editar)
        if acesso.pode("pedidos.criar"):
            m.add_command(label="Novo orçamento…", command=self.novo_pedido, state="normal" if r["ativo"] else "disabled")
        for campo, nome in (("documento_formatado", "CPF/CNPJ"), ("fone", "telefone"), ("email", "e-mail")):
            m.add_command(label=f"Copiar {nome}", command=lambda c=campo: self.copiar(c), state="normal" if r[campo] else "disabled")
        m.add_separator()
        m.add_command(label="Inativar" if r["ativo"] else "Reativar", command=self.mudar_situacao)
        if acesso.pode("registros.excluir"):
            m.add_command(label="Excluir…", command=self.excluir)
        m.tk_popup(ev.x_root, ev.y_root)

    def exportar(self, extensao):
        """Leva os clientes do filtro."""
        acesso.exigir("dados.exportar")
        titulo, pasta = "Exportar clientes", database.obter_config("pasta_exportacao")
        if not pasta or not paths.Path(pasta).is_dir():
            pasta = str(paths.subpasta("exports"))
        destino = filedialog.asksaveasfilename(
            parent=self, title=titulo, initialdir=pasta, defaultextension="." + extensao,
            initialfile=exportacao.nome_sugerido("clientes", extensao),
            filetypes=[{"csv": ("CSV", "*.csv"), "xlsx": ("Excel", "*.xlsx")}[extensao]])
        if not destino:
            return
        try:
            n = exportacao.exportar(self.visiveis, destino, C.COLUNAS_EXPORTAR, "Clientes")
        except ImportError:
            return E.erro(self, "Falta uma biblioteca para gerar Excel. Execute instalar.bat e tente de novo.", titulo)
        except OSError as exc:
            return E.erro(self, f"Não foi possível gravar o arquivo. Se ele estiver aberto no Excel, feche-o.\n\n{exc}", titulo)
        frase = f"{n} cliente{'s' if n > 1 else ''} exportado{'s' if n > 1 else ''}"
        self.app.avisar(frase)
        if E.messagebox.askyesno(titulo, f"{frase} para:\n{destino}\n\nAbrir o arquivo agora?", parent=self):
            E.abrir_no_sistema(destino)
