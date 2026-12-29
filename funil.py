"""Tela Funil: quadro com as negociações abertas, por etapa, e lista das encerradas."""
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

import acesso
import estilo as E
import funil_dados as F
import ui_icons as UI
from busca import simplificar
from componentes import CampoFiltro, Card, cabecalho, restringir
from funil_janelas import AcoesFunil, Ficha

FUNDO_COLUNA = E.MARFIM_ESCURO
MAX_CARTOES = 60


def encurtar(texto, fonte, largura) -> str:
    texto = " ".join(texto.split())
    if fonte.measure(texto) <= largura:
        return texto
    ini, fim = 0, len(texto)
    while ini < fim:
        meio = (ini + fim + 1) // 2
        ini, fim = (meio, fim) if fonte.measure(texto[:meio] + "…") <= largura else (ini, meio - 1)
    return texto[:ini].rstrip() + "…"


def resumo(o: dict) -> str:
    """Segunda linha do cartão: o valor, a última anotação ou o que se sabe da empresa."""
    return F.mostrar_valor(o["valor"]) or o["ultima_nota"] or ("Sem site publicado" if not o["site"] else o["categoria"] or o["cidade"])


class Coluna(ttk.Frame):
    """Cartões de uma etapa, desenhados em um Canvas. A barra só aparece quando falta altura."""

    def __init__(self, pai, titulo, ao_escolher, ao_abrir, ao_menu):
        super().__init__(pai, style="Coluna.TFrame", padding=E.FOLGA_CARTAO)
        self.ao_escolher, self.ao_abrir, self.ao_menu = ao_escolher, ao_abrir, ao_menu
        self.itens, self.atual, self._largura, self._agendado = [], None, 0, None
        topo = tk.Frame(self, bg=FUNDO_COLUNA, padx=10, pady=5)
        topo.grid(row=0, column=0, columnspan=2, sticky="ew")
        tk.Label(topo, text=titulo, bg=FUNDO_COLUNA, fg=E.TEXTO, font=E.fonte_titulo(12)).pack(side="left")
        self.lb = tk.Label(topo, bg=FUNDO_COLUNA, fg=E.TEXTO_SUAVE, font=E.F_PEQUENA)
        self.lb.pack(side="right")
        self.cv = tk.Canvas(self, bg=FUNDO_COLUNA, highlightthickness=0, bd=0, width=60, height=60)
        self.cv.grid(row=1, column=0, sticky="nsew")
        self.barra = ttk.Scrollbar(self, orient="vertical", command=self.cv.yview)
        self.cv.configure(yscrollcommand=self.barra.set)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self.cv.bind("<Configure>", self._agendar)
        self.cv.bind("<Button-1>", lambda e: self._clicou(e, self.ao_escolher))
        self.cv.bind("<Double-1>", lambda e: self._clicou(e, self.ao_abrir))
        self.cv.bind("<Button-3>", lambda e: self._clicou(e, lambda oid: self.ao_menu(oid, e)))
        self.cv.bind("<MouseWheel>", lambda e: self.cv.yview_scroll(int(-e.delta / 120), "units") if self.barra.winfo_ismapped() else None)

    def definir(self, itens, atual):
        self.itens, self.atual = itens, atual
        soma = sum(o["valor"] or 0 for o in itens)
        self.lb.configure(text=str(len(itens)) + (f" · {F.mostrar_valor(soma)}" if soma else ""))
        self.desenhar()

    def _agendar(self, _=None):
        if self._agendado is None:
            self._agendado = E.agendar(self, 30, self.desenhar)

    def _clicou(self, ev, acao):
        y = self.cv.canvasy(ev.y)
        for tag in self.cv.gettags("current") or [t for i in self.cv.find_overlapping(ev.x, y, ev.x, y) for t in self.cv.gettags(i)]:
            if tag.startswith("o"):
                return acao(int(tag[1:]))

    def _cartao(self, largura, altura, selecionado):
        from PIL import Image, ImageDraw, ImageTk
        img = Image.new("RGB", (largura * 3, altura * 3), FUNDO_COLUNA)
        d, g = ImageDraw.Draw(img), 6 if selecionado else 3
        d.rounded_rectangle((0, 0, largura * 3 - 1, altura * 3 - 1), 18, fill=E.TERRACOTA if selecionado else "#D5D2C9")
        d.rounded_rectangle((g, g, largura * 3 - 1 - g, altura * 3 - 1 - g), 18 - g, fill=E.BRANCO)
        return ImageTk.PhotoImage(img.resize((largura, altura), Image.Resampling.LANCZOS), master=self)

    def desenhar(self):
        self._agendado = None
        cv, L = self.cv, self.cv.winfo_width()
        if L < 40:
            return
        normal = tkfont.Font(cv, ttk.Style(cv).lookup(".", "font"))
        negrito, pequena = normal.copy(), normal.copy()
        negrito.configure(weight="bold")
        pequena.configure(size=max(8, abs(normal.cget("size")) - 1))
        a1, a2, m = normal.metrics("linespace"), pequena.metrics("linespace"), 6
        alt = 2 * a1 + 2 * a2 + 27
        cv.delete("all")
        self._fundos = {sel: self._cartao(L - 2 * m, alt, sel) for sel in (False, True)}
        y = 2
        for o in self.itens[:MAX_CARTOES]:
            tag, sel = f"o{o['id']}", o["id"] == self.atual
            cv.create_image(m, y, image=self._fundos[sel], anchor="nw", tags=tag)
            x, largura, tarde = m + 9, L - 2 * m - 18, F.atraso(o) > 0
            for texto, fonte, cor, dy in ((o["nome"], negrito, E.TEXTO, 7), (resumo(o), pequena, E.TEXTO_SUAVE, 8 + a1),
                                          (o["acao"], normal, E.TEXTO, 18 + a1 + a2),
                                          (F.quando(o), pequena, E.NEGATIVO if tarde else E.TEXTO_SUAVE, 19 + 2 * a1 + a2)):
                cv.create_text(x, y + dy, text=encurtar(texto, fonte, largura), font=fonte, fill=cor, anchor="nw", tags=tag)
            cv.create_line(x, y + 13 + a1 + a2, L - m - 9, y + 13 + a1 + a2, fill=E.BORDA, tags=tag)
            y += alt + m
        if len(self.itens) > MAX_CARTOES:
            cv.create_text(L / 2, y + 4, text=f"Mais {len(self.itens) - MAX_CARTOES}. Use o filtro.", font=pequena, fill=E.TEXTO_SUAVE, anchor="n")
            y += a2 + 2 * m
        self._fontes = normal, negrito, pequena         # o Tk apaga a fonte sem referência
        cv.configure(scrollregion=(0, 0, L, max(y, cv.winfo_height())), yscrollincrement=30)
        if y > cv.winfo_height():
            self.barra.grid(row=1, column=1, sticky="ns")
        else:
            self.barra.grid_remove()
            cv.yview_moveto(0)


class AbaQuadro(ttk.Frame, AcoesFunil):
    TODOS = "Todos os serviços"
    ACOES = {"Todas": lambda o: True, "Atrasadas": lambda o: F.atraso(o) > 0, "Para hoje": lambda o: F.atraso(o) == 0,
             "Atrasadas e de hoje": lambda o: F.atraso(o) >= 0}

    def __init__(self, pai, app):
        super().__init__(pai, padding=(0, 9, 0, 0))
        self.app, self.ativando, self.itens, self.sel = app, False, [], None
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        barra = ttk.Frame(self)
        barra.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        self.v_texto, self.v_servico, self.v_acao = tk.StringVar(self), tk.StringVar(self, self.TODOS), tk.StringVar(self, "Todas")
        CampoFiltro(barra, self.v_texto, "Filtrar empresas", 26).pack(side="left")
        self.cb = ttk.Combobox(barra, textvariable=self.v_servico, state="readonly", width=20)
        self.cb.pack(side="left", padx=6)
        ttk.Label(barra, text="Próxima ação:").pack(side="left", padx=(4, 6))
        ttk.Combobox(barra, textvariable=self.v_acao, values=list(self.ACOES), state="readonly", width=18).pack(side="left")
        if acesso.pode_tela("servicos"):
            ttk.Button(barra, text="Serviços", command=lambda: app.mostrar("servicos")).pack(side="right")
        self.lb_total = ttk.Label(barra, style="Suave.TLabel")
        self.lb_total.pack(side="right", padx=8)
        for v in (self.v_texto, self.v_servico, self.v_acao):
            v.trace_add("write", lambda *_: self._mostrar())
        q = ttk.Frame(self)
        q.grid(row=1, column=0, sticky="nsew")
        q.rowconfigure(0, weight=1)
        self.colunas = {}
        for i, (e, nome) in enumerate(F.ETAPAS.items()):
            q.columnconfigure(i, weight=1, uniform="etapa")
            self.colunas[e] = Coluna(q, nome, self.escolher, self.abrir, self._menu)
            self.colunas[e].grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 9, 0))
        self.lb_vazio = tk.Label(q, text="O funil está vazio. Em Meus leads, selecione as empresas e clique em Adicionar ao funil.",
                                 bg=E.BRANCO, fg=E.TEXTO_SUAVE, font=E.F_NORMAL, padx=18, pady=12,
                                 highlightbackground=E.BORDA, highlightthickness=1)
        acoes = ttk.Frame(self)
        acoes.grid(row=2, column=0, sticky="ew", pady=6)
        self.botoes = {}
        for chave, texto, estilo, acao in (("contato", "Registrar contato", "Accent.TButton", self.registrar_contato),
                                           ("ficha", "Abrir ficha", "TButton", self.abrir), ("zap", "Enviar WhatsApp", "TButton", self.enviar_whatsapp),
                                           ("avancar", "Avançar etapa", "TButton", lambda: self.mover(1)),
                                           ("ganho", "Marcar como ganho", "TButton", self.ganhar),
                                           ("perdido", "Marcar como perdido", "Perigo.TButton", self.perder)):
            self.botoes[chave] = ttk.Button(acoes, text=texto, style=estilo, command=acao)
            self.botoes[chave].pack(side="left", padx=(0, 4))
        restringir("whatsapp.enviar", self.botoes["zap"])
        self.lb_sel = ttk.Label(acoes, style="Suave.TLabel")
        self.lb_sel.pack(side="right")
        app.bind("<<ResponsiveLayout>>", lambda e: self._redesenhar(), add="+")

    def _redesenhar(self):
        if self.winfo_exists():
            for c in self.colunas.values():
                c.desenhar()

    def recarregar(self):
        self.itens = F.abertas()
        servicos = sorted({o["servico"] for o in self.itens} - {""}, key=str.casefold)
        self.cb.configure(values=[self.TODOS, *servicos])
        if self.v_servico.get() not in (self.TODOS, *servicos):
            self.v_servico.set(self.TODOS)              # isto já mostra
        self._mostrar()

    def _mostrar(self):
        termos, servico, passa = simplificar(self.v_texto.get()).split(), self.v_servico.get(), self.ACOES[self.v_acao.get()]
        self.visiveis = [o for o in self.itens if passa(o) and servico in (self.TODOS, o["servico"])
                         and all(t in simplificar(f"{o['nome']} {o['cidade']} {o['contato']} {o['telefone']}") for t in termos)]
        if self.sel not in {o["id"] for o in self.visiveis}:
            self.sel = None
        n, total = len(self.visiveis), len(self.itens)
        self.lb_total.configure(text=f"{n} de {total}" if n != total else "")
        if self.itens:
            self.lb_vazio.place_forget()
        else:
            self.lb_vazio.place(relx=0.5, rely=0.45, anchor="center")
        self._pintar()

    def _pintar(self):
        for e, coluna in self.colunas.items():
            coluna.definir([o for o in self.visiveis if o["etapa"] == e], self.sel)
        o = self.atual()
        self.lb_sel.configure(text="" if o or not self.itens else "Sem seleção")
        for chave, b in self.botoes.items():
            ativo = o and (chave != "avancar" or o["etapa"] != "proposta") and (chave != "zap" or o["telefone"])
            b.state(["!disabled" if ativo else "disabled"])

    def atual(self):
        return next((o for o in self.itens if o["id"] == self.sel), None)

    def escolher(self, oid):
        if oid != self.sel:
            self.sel = oid
            self._pintar()

    def abrir(self, oid=None):
        if oid:
            self.escolher(oid)
        if self.atual():
            Ficha(self, self.app, self.atual())

    def _menu(self, oid, ev):
        self.escolher(oid)
        o = self.atual()
        etapas = list(F.ETAPAS)
        m = tk.Menu(self, tearoff=0)
        for texto, acao, ativo in (("Abrir ficha", self.abrir, True), ("Registrar contato…", self.registrar_contato, True),
                                   ("Mudar próxima ação…", self.mudar_acao, True), ("Enviar WhatsApp…", self.enviar_whatsapp, o["telefone"]),
                                   ("Anotar…", self.anotar, True), (None, None, None),
                                   ("Avançar etapa…", lambda: self.mover(1), o["etapa"] != etapas[-1]),
                                   ("Voltar etapa…", lambda: self.mover(-1), o["etapa"] != etapas[0]), (None, None, None),
                                   ("Criar orçamento…", self.criar_pedido, True), ("Marcar como ganho…", self.ganhar, True), ("Marcar como perdido…", self.perder, True),
                                   ("Retirar do funil…", self.retirar, True)):
            if texto is None:
                m.add_separator()
            elif acesso.pode({"Enviar WhatsApp…": "whatsapp.enviar", "Criar orçamento…": "pedidos.criar", "Retirar do funil…": "registros.excluir"}.get(texto, "funil.usar")):
                m.add_command(label=texto, command=acao, state="normal" if ativo else "disabled")
        m.tk_popup(ev.x_root, ev.y_root)


class AbaEncerradas(ttk.Frame, AcoesFunil):
    COLUNAS = (("nome", "Empresa", 215, "w"), ("desfecho", "Resultado", 85, "center"), ("motivo", "Motivo", 235, "w"),
               ("etapa", "Parou em", 110, "center"), ("servico", "Serviço", 130, "w"), ("valor", "Valor", 95, "e"),
               ("encerrada", "Encerrada em", 110, "center"), ("retorno", "Retorno", 110, "center"))
    FILTROS = {"Todas": lambda o: True, "Ganhas": lambda o: o["desfecho"] == F.GANHO, "Perdidas": lambda o: o["desfecho"] == F.PERDIDO,
               "Retorno até hoje": lambda o: o["acao_data"] and F.atraso(o) >= 0}

    def __init__(self, pai, app):
        super().__init__(pai, padding=(0, 9, 0, 0))
        self.app, self.ativando, self.itens = app, False, {}
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)
        cards = ttk.Frame(self)
        cards.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        self.cards = {}
        for i, (k, titulo, icone) in enumerate((("ganhas", "Ganhas", "lucro"), ("perdidas", "Perdidas", "etapas"),
                                                ("retorno", "Perdidas com retorno", "prazos"), ("clientes", "Clientes para rever", "fornecedores"))):
            cards.columnconfigure(i, weight=1, uniform="card")
            self.cards[k] = Card(cards, titulo, icone)
            self.cards[k].grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 3, 0 if i == 3 else 3))
        barra = ttk.Frame(self)
        barra.grid(row=1, column=0, sticky="ew", pady=(0, 5))
        self.v_texto, self.v_filtro, self.v_motivo = tk.StringVar(self), tk.StringVar(self, "Todas"), tk.StringVar(self, "Todos os motivos")
        CampoFiltro(barra, self.v_texto, "Filtrar por empresa, cidade ou serviço", 36).pack(side="left")
        ttk.Combobox(barra, textvariable=self.v_filtro, values=list(self.FILTROS), state="readonly", width=16).pack(side="left", padx=6)
        ttk.Combobox(barra, textvariable=self.v_motivo, values=["Todos os motivos", *F.MOTIVOS], state="readonly", width=22).pack(side="left")
        for v in (self.v_texto, self.v_filtro, self.v_motivo):
            v.trace_add("write", lambda *_: self._mostrar())
        q, self.tv = E.tabela_com_rolagem(self, self.COLUNAS, 8, ("servico",), selectmode="browse")
        q.grid(row=2, column=0, sticky="nsew")
        self.tv.tag_configure(F.GANHO, foreground=E.POSITIVO)
        self.tv.bind("<<TreeviewSelect>>", lambda e: self._estado())
        self.tv.bind("<Double-1>", lambda e: self.abrir() if self.tv.identify_region(e.x, e.y) == "cell" else None)
        self.lb_vazio = tk.Label(self.tv, text="Nenhuma negociação encerrada.", bg=E.BRANCO, fg=E.TEXTO_SUAVE, font=E.F_NORMAL)
        acoes = ttk.Frame(self)
        acoes.grid(row=3, column=0, sticky="ew", pady=6)
        self.bt_ficha = ttk.Button(acoes, text="Abrir ficha", command=self.abrir)
        self.bt_volta = ttk.Button(acoes, text="Trazer de volta ao funil", command=self.trazer_de_volta)
        self.bt_data = ttk.Button(acoes, text="Mudar data de retorno", command=self.mudar_acao)
        self.bt_cliente = ttk.Button(acoes, text="Cadastrar cliente", command=self.cadastrar_cliente)
        self.bt_pedido = ttk.Button(acoes, text="Criar orçamento", command=self.criar_pedido)
        self.bt_retirar = ttk.Button(acoes, text="Retirar do funil", style="Perigo.TButton", command=self.retirar)
        for b in (self.bt_ficha, self.bt_cliente, self.bt_pedido, self.bt_volta, self.bt_data, self.bt_retirar):
            b.pack(side="left", padx=(0, 4))
        restringir("clientes.usar", self.bt_cliente)
        restringir("registros.excluir", self.bt_retirar)
        restringir("pedidos.criar", self.bt_pedido)

    def recarregar(self):
        self.itens = {str(o["id"]): o for o in F.encerradas()}
        ganhas = [o for o in self.itens.values() if o["desfecho"] == F.GANHO]
        perdidas = [o for o in self.itens.values() if o["desfecho"] == F.PERDIDO]
        self.cards["ganhas"].definir(len(ganhas), f"{F.mostrar_valor(sum(o['valor'] for o in ganhas))} em vendas" if ganhas else "")
        sem = sum(o["motivo"] == "Sem resposta" for o in perdidas)
        self.cards["perdidas"].definir(len(perdidas), f"{sem} por falta de resposta" if sem else "")
        for chave, lista in (("retorno", perdidas), ("clientes", ganhas)):
            datas = sorted(o["acao_data"] for o in lista if o["acao_data"])
            self.cards[chave].definir(len(datas), f"próximo em {F.mostrar_data(datas[0])}" if datas else "")
        self._mostrar()

    def _mostrar(self):
        termos, passa, motivo = simplificar(self.v_texto.get()).split(), self.FILTROS[self.v_filtro.get()], self.v_motivo.get()
        sel = self.tv.selection()
        self.tv.delete(*self.tv.get_children())
        for iid, o in self.itens.items():
            if passa(o) and motivo in ("Todos os motivos", o["motivo"]) and all(t in simplificar(f"{o['nome']} {o['cidade']} {o['servico']}") for t in termos):
                retorno = F.mostrar_data(o["acao_data"]) or ("Não volta" if o["motivo"] == F.NAO_RECEBER else "")
                self.tv.insert("", "end", iid=iid, tags=("impar" if len(self.tv.get_children()) % 2 else "par", o["desfecho"]), values=(
                    o["nome"], F.DESFECHOS[o["desfecho"]], o["motivo"], F.ETAPAS[o["etapa"]], o["servico"], F.mostrar_valor(o["valor"]),
                    F.mostrar_data(o["encerrada_em"]), retorno))
        self.tv.selection_set([i for i in sel if self.tv.exists(i)])
        if self.tv.get_children():
            self.lb_vazio.place_forget()
        else:
            self.lb_vazio.configure(text="Nenhuma negociação atende ao filtro." if self.itens else "Nenhuma negociação encerrada.")
            self.lb_vazio.place(relx=0.5, rely=0.5, anchor="center")
        self._estado()

    def atual(self):
        sel = self.tv.selection()
        return self.itens.get(sel[0]) if sel else None

    def _estado(self):
        o = self.atual()
        volta = o and o["motivo"] != F.NAO_RECEBER
        for b, ativo in ((self.bt_ficha, o), (self.bt_cliente, o and o["desfecho"] == F.GANHO), (self.bt_pedido, o and o["desfecho"] == F.GANHO), (self.bt_volta, volta), (self.bt_data, volta), (self.bt_retirar, o)):
            b.state(["!disabled" if ativo else "disabled"])

    def abrir(self):
        if self.atual():
            Ficha(self, self.app, self.atual())


class TelaFunil(ttk.Frame):
    def __init__(self, pai, app):
        super().__init__(pai)
        self.app = app
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        topo = ttk.Frame(self)
        topo.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        cabecalho(topo, "Funil de vendas", "Do primeiro contato à venda, com uma próxima ação para cada empresa.").pack(side="left")
        if acesso.pode_tela("fornecedores"):
            UI.botao(ttk.Button(topo, text="Adicionar empresas", style="Accent.TButton", command=self.adicionar), "novo", E.BRANCO).pack(side="right")
        self.nb = ttk.Notebook(self)
        self.nb.grid(row=1, column=0, sticky="nsew")
        self.quadro, self.encerradas = AbaQuadro(self.nb, app), AbaEncerradas(self.nb, app)
        self.nb.add(self.quadro, text="Quadro")
        self.nb.add(self.encerradas, text="Encerradas")

    def ao_mostrar(self):
        self.quadro.recarregar()
        self.encerradas.recarregar()

    def adicionar(self):
        self.app.mostrar("fornecedores")
        self.app.avisar("Selecione as empresas e clique em Adicionar ao funil")
