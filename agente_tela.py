"""Tela Copiloto IA: tarefas programadas, histórico e a janela de cada tarefa. Regras em agente_dados.py; relógio em agente.py."""
import time
import tkinter as tk
from datetime import date, datetime, timedelta
from tkinter import ttk

import agendador
import agente_dados as A
import boas_vindas
import busca
import campanhas_dados
import database
import disparos
import estilo as E
import funil_dados
import leads
import marketing_dados
import mascote
import ui_icons as UI
from boas_vindas_tela import AbaAprovar
from campanhas import Janela, qtd
from componentes import Card, cabecalho, data_br, dia_hora, quebrar, secao
from disparos_tela import AbaRespostas
from telas import CaixaSugestoes, duracao

TITULO = "Copiloto IA"
SAUDACAO_PADRAO = "Apresentação da empresa"
CORES = {A.EXECUTANDO: E.TERRACOTA, "Pausada": E.TEXTO_SUAVE, "Sem lista": E.NEGATIVO, "Sem saudação": E.NEGATIVO, "Nova tentativa": E.AMBAR,
         A.FALHOU: E.NEGATIVO, A.INTERROMPIDA: E.AMBAR, A.INCOMPLETA: E.AMBAR}


def nome_do_dia(texto: str) -> str:
    d = date.fromisoformat(texto[:10])
    dias = (d - date.today()).days
    return {0: "hoje", 1: "amanhã"}.get(dias, f"{A.DIAS_LONGOS[d.weekday()]}, {d:%d/%m}")


# ------------------------------------------------------------ janela da tarefa
class JanelaTarefa(Janela):
    """Cria ou altera uma tarefa. salvo_id traz o id depois de gravar; executar, se é para começar agora."""

    def __init__(self, pai, tarefa=None, copia=False):
        super().__init__(pai, "Tarefa do Copiloto" if tarefa and not copia else "Nova tarefa", "Salvar tarefa")
        self.tarefa, self.salvo_id, self.executar = None if copia else tarefa, None, False
        t = tarefa or {"nome": "", "repetir": A.SEMANAL, "dias": "0", "hora": "08:00", "data": "", "montar_lista": 1, "lista": "",
                       "boas_vindas": bool(disparos.nome_empresa()), "saudacao_id": None,
                       "parametros": {"uf": "MT", "cidade": "Cuiabá"}}
        p = t["parametros"]
        self.ufs = {f"{e['nome']} ({uf})": uf for uf, e in busca.municipios().items()}
        amanha = (date.today() + timedelta(days=1)).isoformat()
        self.v = {c: tk.StringVar(self, valor) for c, valor in (
            ("nome", "" if copia else t["nome"]), ("repetir", A.REPETIR[t["repetir"]]), ("hora", t["hora"]),
            ("data", funil_dados.mostrar_data(t["data"] if t["data"] >= amanha else amanha) if copia or not t["data"] else funil_dados.mostrar_data(t["data"])),
            ("tipo", p.get("tipo", "")), ("uf", next((r for r, s in self.ufs.items() if s == p["uf"]), "")), ("cidade", p["cidade"]),
            ("bairro", p.get("bairro", "")), ("abrangencia", p.get("abrangencia", list(busca.ABRANGENCIAS)[1])), ("lista", t["lista"]))}
        self.v_dias = [tk.BooleanVar(self, str(n) in t["dias"]) for n in range(7)]
        self.v_op = {c: tk.BooleanVar(self, p.get(c, padrao)) for c, padrao in (("emails", True), ("redes", True), ("so_telefone", False), ("so_sem_site", False))}
        self.v_montar = tk.BooleanVar(self, bool(t["montar_lista"]))
        self.saudacoes = {m["nome"]: m["id"] for m in marketing_dados.listar(marketing_dados.SAUDACAO)}
        nomes = list(self.saudacoes)
        padrao = next((n for n in nomes if n == SAUDACAO_PADRAO), nomes[0] if nomes else "") if not tarefa else ""
        self.v["saudacao"] = tk.StringVar(self, next((n for n, i in self.saudacoes.items() if i == t["saudacao_id"]), padrao))
        self.v_boas = tk.BooleanVar(self, bool(t["boas_vindas"]) and bool(nomes))
        self._sugestao = ""
        self.corpo.columnconfigure(0, weight=1)
        self.corpo.columnconfigure(1, weight=0)
        for n, montar in enumerate((self._montar_quando, self._montar_busca, self._montar_lista, self._montar_resumo)):
            montar().grid(row=n, column=0, sticky="ew", pady=(0, 6))
        cancelar = self.bt.master.winfo_children()[1]
        ttk.Button(self.bt.master, text="Salvar e executar agora", command=self._salvar_e_executar).pack(side="right", padx=6, before=cancelar)
        for v in (*self.v.values(), *self.v_dias, *self.v_op.values(), self.v_montar, self.v_boas):
            v.trace_add("write", lambda *_: self._mudou())
        self._mudou()
        self.abrir(self.cb_tipo)

    # ------------------------------------------------------------ partes
    @staticmethod
    def _campo(f, linha, coluna, rotulo, widget, span=1):
        ttk.Label(f, text=rotulo).grid(row=linha, column=coluna, columnspan=span, sticky="w", padx=(0, 10))
        widget.grid(row=linha + 1, column=coluna, columnspan=span, sticky="ew", padx=(0, 10), pady=(1, 6))
        return widget

    def _montar_quando(self):
        c, f = secao(self.corpo, "Quando", "prazos")
        f.columnconfigure(0, weight=1)
        self._campo(f, 0, 0, "Nome da tarefa (opcional)", ttk.Entry(f, textvariable=self.v["nome"], width=34))
        self._campo(f, 0, 1, "Repetir", ttk.Combobox(f, textvariable=self.v["repetir"], values=list(A.REPETIR.values()), state="readonly", width=13))
        self._campo(f, 0, 2, "Hora", ttk.Entry(f, textvariable=self.v["hora"], width=8))
        self.q_dias = tk.Frame(f, bg=E.BRANCO)
        for nome, v in zip(A.DIAS, self.v_dias):
            ttk.Checkbutton(self.q_dias, text=nome, variable=v).pack(side="left", padx=(0, 12))
        self.q_data = tk.Frame(f, bg=E.BRANCO)
        ttk.Label(self.q_data, text="Data").pack(side="left", padx=(0, 8))
        ttk.Entry(self.q_data, textvariable=self.v["data"], width=12).pack(side="left")
        self.lb_todo_dia = ttk.Label(f, text="Inclui sábado e domingo.", style="Suave.TLabel")
        altura = max(w.winfo_reqheight() for w in (*self.q_dias.winfo_children(), *self.q_data.winfo_children()))
        f.rowconfigure(2, minsize=altura + 4)           # a janela não muda de tamanho ao trocar a repetição
        return c

    def _montar_busca(self):
        c, f = secao(self.corpo, "1. Buscar empresas", "buscar")
        f.columnconfigure((0, 2), weight=1)
        self.cb_tipo = self._campo(f, 0, 0, "Tipo de negócio", CaixaSugestoes(f, self.v["tipo"], busca.TIPOS, width=28))
        cb = self._campo(f, 0, 1, "Estado", ttk.Combobox(f, textvariable=self.v["uf"], values=list(self.ufs), state="readonly", width=20))
        self.cb_cidade = self._campo(f, 0, 2, "Cidade", CaixaSugestoes(f, self.v["cidade"], busca.cidades(self.ufs.get(self.v["uf"].get(), "")), width=24))
        cb.bind("<<ComboboxSelected>>", lambda e: self._mudou_uf())
        self._campo(f, 2, 0, "Bairro (opcional)", ttk.Entry(f, textvariable=self.v["bairro"]))
        self._campo(f, 2, 1, "Abrangência", ttk.Combobox(f, textvariable=self.v["abrangencia"], values=list(busca.ABRANGENCIAS), state="readonly", width=26), 2)
        op = tk.Frame(f, bg=E.BRANCO)
        op.grid(row=4, column=0, columnspan=3, sticky="w")
        for chave, texto in (("emails", "Procurar e-mails nos sites"), ("redes", "Procurar redes sociais"), ("so_telefone", "Somente com telefone"),
                             ("so_sem_site", "Somente sem site")):
            ttk.Checkbutton(op, text=texto, variable=self.v_op[chave]).pack(side="left", padx=(0, 14))
        return c

    def _montar_lista(self):
        c, f = secao(self.corpo, "2. Montar a lista e preparar o contato", "lista")
        f.columnconfigure(1, weight=1)
        ttk.Checkbutton(f, text="Pôr as empresas na lista", variable=self.v_montar).grid(row=0, column=0, sticky="w", padx=(0, 12))
        self.cb_lista = ttk.Combobox(f, textvariable=self.v["lista"], values=[l["nome"] for l in campanhas_dados.listas()])
        self.cb_lista.grid(row=0, column=1, sticky="ew")
        ttk.Checkbutton(f, text="Preparar as boas-vindas", variable=self.v_boas).grid(row=1, column=0, sticky="w", padx=(0, 12), pady=(6, 0))
        self.cb_saudacao = ttk.Combobox(f, textvariable=self.v["saudacao"], values=list(self.saudacoes), state="readonly")
        self.cb_saudacao.grid(row=1, column=1, sticky="ew", pady=(6, 0))
        if self.winfo_screenheight() >= 700:
            ttk.Label(f, style="Suave.TLabel", justify="left", text="A lista pode ser nova. Ficam de fora: sem telefone, quem não quer receber e quem você já retirou.\n"
                      f"As boas-vindas são só para empresas novas e saem depois que você aprovar, até {boas_vindas.LIMITE_DIA} por dia.").grid(
                row=2, column=0, columnspan=2, sticky="w", pady=(6, 0))
        return c

    def _montar_resumo(self):
        q = tk.Frame(self.corpo, bg=E.SELECAO, padx=12, pady=8)
        self.lb_resumo = tk.Label(q, bg=E.SELECAO, fg=E.TEXTO, font=E.F_NORMAL, justify="left", anchor="nw", height=2)
        quebrar(self.lb_resumo).pack(fill="x")
        return q

    # ------------------------------------------------------------ enquanto se digita
    def _mudou_uf(self):
        self.cb_cidade.definir(busca.cidades(self.ufs.get(self.v["uf"].get(), "")))
        self.v["cidade"].set("")

    def _repetir(self) -> str:
        return next(k for k, nome in A.REPETIR.items() if nome == self.v["repetir"].get())

    def digitado(self) -> dict:
        v = {c: x.get().strip() for c, x in self.v.items()}
        p = busca.Parametros(tipo=v["tipo"], uf=self.ufs.get(v["uf"], ""), cidade=self.cb_cidade.exata(), bairro=v["bairro"],
                             abrangencia=v["abrangencia"], **{c: x.get() for c, x in self.v_op.items()})
        repetir = self._repetir()
        return {"nome": v["nome"], "parametros": p, "montar_lista": self.v_montar.get(), "lista": v["lista"],
                "boas_vindas": self.v_boas.get(), "saudacao_id": self.saudacoes.get(v["saudacao"]), "repetir": repetir,
                "dias": "".join(str(n) for n, x in enumerate(self.v_dias) if x.get()), "hora": v["hora"],
                "data": funil_dados.ler_data(v["data"]) if repetir == A.UMA else ""}

    def _mudou(self):
        repetir, tipo, cidade = self._repetir(), self.v["tipo"].get().strip(), self.v["cidade"].get().strip()
        for w, vale in ((self.q_dias, A.SEMANAL), (self.q_data, A.UMA), (self.lb_todo_dia, A.DIARIA)):
            if vale == repetir:
                w.grid(row=2, column=0, columnspan=3, sticky="w")
            else:
                w.grid_remove()
        self.cb_lista.state(["!disabled" if self.v_montar.get() else "disabled"])
        self.cb_saudacao.state(["!disabled" if self.v_boas.get() else "disabled"])
        # sugere o nome da lista até a pessoa escolher outro
        sugestao = f"{tipo[:1].upper()}{tipo[1:]} em {cidade}"[:80] if tipo and cidade else ""
        if self.v["lista"].get() == self._sugestao and sugestao != self._sugestao:
            self._sugestao = sugestao
            return self.v["lista"].set(sugestao)        # isto chama _mudou de novo
        try:
            d = self.digitado()
            r = A.validar(d)
            p, lista = d["parametros"], " ".join(d["lista"].split())
            local = f"{p.bairro}, {p.cidade}" if p.bairro else p.cidade
            texto = f"{A.quando(r)}: buscar {p.tipo[:1].lower()}{p.tipo[1:]} em {local}/{p.uf}"
            texto += f' e pôr as empresas novas na lista "{lista}".' if r["montar_lista"] else "."
            texto += " As boas-vindas ficam prontas e nada sai sem a sua aprovação." if r["boas_vindas"] else " Nenhuma mensagem é enviada."
        except ValueError as exc:
            texto = str(exc)
        self.lb_resumo.configure(text=texto)

    def confirmar(self):
        try:
            self.salvo_id = A.salvar(self.digitado(), self.tarefa and self.tarefa["id"])
        except ValueError as exc:
            self.executar = False
            return E.erro(self, str(exc), self.title())
        self.destroy()

    def _salvar_e_executar(self):
        self.executar = True
        self.confirmar()


# ------------------------------------------------------------ tela
class TelaAgente(ttk.Frame):
    TAREFAS = (("nome", "Tarefa", 270, "w"), ("busca", "O que busca", 260, "w"), ("quando", "Quando", 200, "w"),
               ("ultima", "Última execução", 185, "w"), ("proxima", "Próxima", 145, "center"), ("situacao", "Situação", 120, "center"))
    HISTORICO = (("inicio", "Início", 135, "center"), ("nome", "Tarefa", 230, "w"), ("situacao", "Situação", 105, "center"),
                 ("encontrados", "Encontradas", 100, "center"), ("novos", "Novas", 70, "center"), ("na_lista", "Na lista", 80, "center"), ("boas_vindas", "Para aprovar", 105, "center"),
                 ("duracao", "Duração", 100, "center"), ("mensagem", "Observação", 330, "w"))

    def __init__(self, pai, app):
        super().__init__(pai)
        self.app, self.tarefas, self.execucoes = app, {}, {}
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        topo = ttk.Frame(self)
        topo.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        cabecalho(topo, TITULO, "Busca e prepara sozinho no dia e na hora marcados. Nada sai para empresa nova sem a sua aprovação.").pack(side="left")
        self.bt_nova = UI.botao(ttk.Button(topo, text="Nova tarefa", style="Accent.TButton", command=self.nova), "novo", E.BRANCO)
        self.nb = ttk.Notebook(self)
        self.nb.grid(row=1, column=0, sticky="nsew")
        for titulo, montar in (("Tarefas", self._montar_tarefas), ("Para aprovar", self._montar_aprovar), ("Respostas", self._montar_respostas),
                               ("Histórico", self._montar_historico)):
            f = ttk.Frame(self.nb, padding=(0, 9, 0, 0))
            f.columnconfigure(0, weight=1)
            self.nb.add(f, text=titulo)
            montar(f)
        self.nb.bind("<<NotebookTabChanged>>", lambda e: self._mudou_aba())
        app.agente.ouvintes.append(self._mudou_agente)
        self._relogio()

    def _montar_tarefas(self, f):
        f.rowconfigure(2, weight=1)
        cards = ttk.Frame(f)
        cards.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        self.cards = {}
        for i, (k, titulo, icone) in enumerate((("proxima", "Próxima tarefa", "relogio"), ("ativas", "Tarefas ativas", "agente"),
                                                ("novas", "Empresas novas", "fornecedores"), ("listas", "Postas em listas", "lista"))):
            cards.columnconfigure(i, weight=1, uniform="card")
            self.cards[k] = Card(cards, titulo, icone)
            self.cards[k].grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 3, 0 if i == 3 else 3))
        self.q_andamento = ttk.Frame(f)
        self.q_andamento.grid(row=1, column=0, sticky="ew", pady=(0, 6))
        self.q_andamento.columnconfigure(0, weight=1)
        self.lb_andamento = ttk.Label(self.q_andamento, style="Suave.TLabel")
        self.lb_andamento.grid(row=0, column=0, sticky="w")
        self.barra = ttk.Progressbar(self.q_andamento, style="Progresso.Horizontal.TProgressbar", maximum=100)
        self.barra.grid(row=1, column=0, sticky="ew", pady=(3, 0))
        self.bt_cancelar = ttk.Button(self.q_andamento, text="Cancelar", command=self._cancelar)
        self.bt_cancelar.grid(row=0, column=1, rowspan=2, padx=(8, 0))

        q, self.tv = E.tabela_com_rolagem(f, self.TAREFAS, 6, ("busca",), selectmode="browse")
        q.grid(row=2, column=0, sticky="nsew")
        for nome, cor in CORES.items():
            self.tv.tag_configure(nome, foreground=cor)
        self.tv.bind("<<TreeviewSelect>>", lambda e: self._estado())
        self.tv.bind("<Double-1>", lambda e: self.editar() if self.tv.identify_region(e.x, e.y) == "cell" else None)
        self.tv.bind("<Return>", lambda e: self.editar())
        self.tv.bind("<Button-3>", self._menu)
        self._robo = mascote.imagem(self, 110)
        self.lb_vazio = tk.Label(self.tv, bg=E.BRANCO, fg=E.TEXTO_SUAVE, font=E.F_NORMAL, image=self._robo, compound="top", pady=8,
                                 text="Nenhuma tarefa programada. Clique em Nova tarefa para começar.")
        acoes = ttk.Frame(f)
        acoes.grid(row=3, column=0, sticky="ew", pady=6)
        self.bt_abrir = ttk.Button(acoes, text="Abrir", command=self.editar)
        self.bt_agora = ttk.Button(acoes, text="Executar agora", command=self.executar)
        self.bt_pausar = ttk.Button(acoes, text="Pausar", width=9, command=self.pausar)
        self.bt_duplicar = ttk.Button(acoes, text="Duplicar", command=self.duplicar)
        self.bt_lista = ttk.Button(acoes, text="Ver lista", command=lambda: self._ver_lista(self.atual()))
        self.bt_excluir = ttk.Button(acoes, text="Excluir", style="Perigo.TButton", command=self.excluir)
        for b in (self.bt_abrir, self.bt_agora, self.bt_pausar, self.bt_duplicar, self.bt_lista, self.bt_excluir):
            b.pack(side="left", padx=(0, 4))
        self._montar_opcoes(f)

    def _montar_aprovar(self, f):
        f.rowconfigure(0, weight=1)
        self.aprovar = AbaAprovar(f, self.app, self._titulos)
        self.aprovar.grid(row=0, column=0, sticky="nsew")

    def _montar_respostas(self, f):
        f.rowconfigure(0, weight=1)
        self.respostas = AbaRespostas(f, self.app, self._titulos, boas_vindas=True)
        self.respostas.grid(row=0, column=0, sticky="nsew")

    def _mudou_aba(self):
        """Um botão principal por vez: Nova tarefa não disputa com Aprovar nem com Ler respostas."""
        aba = self.nb.index("current")
        if aba in (0, 3):
            self.bt_nova.pack(side="right")
        else:
            self.bt_nova.pack_forget()
        if aba == 1:
            self.aprovar.atualizar()

    def _titulos(self):
        for n, nome, total in ((1, "Para aprovar", boas_vindas.contagem()["Para aprovar"]), (2, "Respostas", boas_vindas.respostas_abertas())):
            self.nb.tab(n, text=f"{nome} ({total})" if total else nome)

    def _montar_opcoes(self, f):
        c = E.cartao(f)
        c.grid(row=4, column=0, sticky="ew")
        linha = tk.Frame(c, bg=E.BRANCO)
        linha.pack(fill="x", padx=12, pady=(5, 0))
        self.v_ligado = tk.BooleanVar(self)
        self.v_abrir, self.v_acordar = tk.BooleanVar(self), tk.BooleanVar(self)
        ttk.Checkbutton(linha, text="Copiloto ligado", variable=self.v_ligado, command=self._ligar).pack(side="left", padx=(0, 18))
        self.ck_abrir = ttk.Checkbutton(linha, text="Abrir o programa sozinho no horário", variable=self.v_abrir, command=self._opcoes)
        self.ck_abrir.pack(side="left", padx=(0, 18))
        self.ck_acordar = ttk.Checkbutton(linha, text="Ativar o computador se estiver suspenso", variable=self.v_acordar, command=self._opcoes)
        self.ck_acordar.pack(side="left")
        self.lb_opcoes = tk.Label(c, bg=E.BRANCO, fg=E.TEXTO_SUAVE, font=E.F_PEQUENA, justify="left", anchor="w")
        quebrar(self.lb_opcoes).pack(fill="x", padx=12, pady=(1, 5))

    def _montar_historico(self, f):
        f.rowconfigure(0, weight=1)
        q, self.tvh = E.tabela_com_rolagem(f, self.HISTORICO, 8, ("duracao", "na_lista"), selectmode="browse")
        q.grid(row=0, column=0, sticky="nsew")
        for nome, cor in CORES.items():
            self.tvh.tag_configure(nome, foreground=cor)
        self.tvh.bind("<<TreeviewSelect>>", lambda e: self._estado())
        self.tvh.bind("<Double-1>", lambda e: self.ver_empresas() if self.tvh.identify_region(e.x, e.y) == "cell" else None)
        self.lb_vazio_h = tk.Label(self.tvh, bg=E.BRANCO, fg=E.TEXTO_SUAVE, font=E.F_NORMAL, text="O Copiloto ainda não executou nenhuma tarefa.")
        acoes = ttk.Frame(f)
        acoes.grid(row=1, column=0, sticky="ew", pady=6)
        self.bt_empresas = ttk.Button(acoes, text="Ver empresas", command=self.ver_empresas)
        self.bt_lista_h = ttk.Button(acoes, text="Ver lista", command=lambda: self._ver_lista(self._execucao()))
        self.bt_mensagem = ttk.Button(acoes, text="Ver observação", command=lambda: E.info(self, self._execucao()["mensagem"], self._execucao()["nome"]))
        for b in (self.bt_empresas, self.bt_lista_h, self.bt_mensagem):
            b.pack(side="left", padx=(0, 4))

    # ------------------------------------------------------------ dados
    def _mudou_agente(self):
        if self.winfo_ismapped():
            self.ao_mostrar()

    def ao_mostrar(self):
        lista = A.listar()
        self.tarefas = {str(t["id"]): t for t in lista}
        linhas = []
        for t in lista:
            p, u, sit = t["parametros"], t["ultima"], A.situacao(t)
            ultima = "Ainda não rodou" if not u else dia_hora(u["iniciada_em"]) + (
                "" if u["situacao"] == A.EXECUTANDO else f" · {qtd(u['novos'], 'nova', 'novas')}" if u["busca_id"] else f" · {u['situacao'].lower()}")
            linhas.append((t["id"], sit, (t["nome"], f"{p['tipo']} · {p['cidade']}/{p['uf']}", A.quando(t), ultima,
                                          dia_hora(t["proxima"]) if t["ativa"] and A.ligado() else "", sit)))
        self._preencher(self.tv, linhas, self.lb_vazio)
        execucoes = A.execucoes()
        self.execucoes = {str(e["id"]): e for e in execucoes}
        self._preencher(self.tvh, [(e["id"], e["situacao"], (
            data_br(e["iniciada_em"]), e["nome"] + (" (manual)" if e["manual"] else ""), e["situacao"], e["encontrados"], e["novos"], e["na_lista"], e["boas_vindas"],
            self._durou(e), " ".join(e["mensagem"].split()))) for e in execucoes], self.lb_vazio_h)
        self._cards(lista, execucoes)
        self.aprovar.atualizar()
        self.respostas.atualizar()
        self._titulos()
        self._mostrar_opcoes()
        self._estado()
        self._andamento()

    @staticmethod
    def _durou(e) -> str:
        if not e["terminada_em"] or e["situacao"] == A.INTERROMPIDA:
            return ""
        return duracao(int((datetime.fromisoformat(e["terminada_em"]) - datetime.fromisoformat(e["iniciada_em"])).total_seconds()))

    @staticmethod
    def _preencher(tv, linhas, vazio):
        sel = tv.selection()
        tv.delete(*tv.get_children())
        for n, (iid, sit, valores) in enumerate(linhas):
            tv.insert("", "end", iid=str(iid), values=valores, tags=("impar" if n % 2 else "par", sit))
        tv.selection_set([i for i in sel if tv.exists(i)])
        if linhas:
            vazio.place_forget()
        else:
            vazio.place(relx=0.5, rely=0.5, anchor="center")

    def _cards(self, lista, execucoes):
        prox = A.primeira() if A.ligado() else None
        self.cards["proxima"].definir(prox["proxima"][11:] if prox else "Nenhuma", nome_do_dia(prox["proxima"]) if prox else "")
        ativas = sum(1 for t in lista if t["ativa"] and t["proxima"])
        pausadas = sum(1 for t in lista if not t["ativa"])
        self.cards["ativas"].definir(ativas, qtd(pausadas, "pausada", "pausadas") if pausadas else "")
        novas, na_lista = A.totais_desde(date.today() - timedelta(days=30))
        self.cards["novas"].definir(novas, "em 30 dias")
        self.cards["listas"].definir(na_lista, "em 30 dias")

    def _mostrar_opcoes(self):
        ligado = A.ligado()
        abrir = database.obter_config("agente_abrir_sozinho") == "1"
        self.v_ligado.set(ligado)
        self.v_abrir.set(abrir)
        self.v_acordar.set(database.obter_config("agente_acordar") == "1")
        self.ck_abrir.state(["!disabled" if agendador.DISPONIVEL and ligado else "disabled"])
        self.ck_acordar.state(["!disabled" if agendador.DISPONIVEL and ligado and abrir else "disabled"])
        cor = E.TEXTO_SUAVE
        if self.app.agente.erro_windows:
            texto, cor = self.app.agente.erro_windows, E.NEGATIVO
        elif not self.app.agente.dono:
            texto, cor = "O programa está aberto em outra janela, e é nela que o Copiloto trabalha.", E.AMBAR
        elif not ligado:
            texto = "Desligado: nenhuma tarefa começa sozinha e nenhuma boas-vinda sai. Ao ligar, valem os próximos horários."
        elif abrir:
            texto = "O Windows abre o programa minimizado. É preciso estar com a sessão do Windows iniciada; o computador desligado não liga sozinho."
        else:
            texto = "O programa precisa estar aberto. Se estiver fechado no horário, a tarefa é feita uma vez quando ele abrir."
        self.lb_opcoes.configure(text=texto, fg=cor)

    # ------------------------------------------------------------ andamento
    def _relogio(self):
        if self.winfo_ismapped():
            self._andamento()
        E.agendar(self, 1000, self._relogio)

    def _andamento(self):
        x = self.app.agente.executando
        if not x:
            return self.q_andamento.grid_remove()
        self.lb_andamento.configure(text=f"{x['nome']}: {x['texto']} · {duracao(int(time.monotonic() - x['inicio']))}")
        self.barra["value"] = x["pct"]
        self.bt_cancelar.state(["disabled" if x["texto"] == "Cancelando" else "!disabled"])
        self.q_andamento.grid()

    def _cancelar(self):
        self.app.agente.cancelar()
        self._andamento()

    # ------------------------------------------------------------ ações
    def atual(self):
        sel = self.tv.selection()
        return self.tarefas.get(sel[0]) if sel else None

    def _execucao(self):
        sel = self.tvh.selection()
        return self.execucoes.get(sel[0]) if sel else None

    def _rodando(self, t) -> bool:
        return bool(t and self.app.agente.executando and self.app.agente.executando["tarefa_id"] == t["id"])

    def _estado(self):
        t, e = self.atual(), self._execucao()
        livre = t and not self._rodando(t)
        for b, vale in ((self.bt_abrir, livre), (self.bt_agora, t and not self.app.agente.executando), (self.bt_pausar, livre and (t["proxima"] or not t["ativa"])),
                        (self.bt_duplicar, t), (self.bt_lista, t and t["lista_id"]), (self.bt_excluir, livre),
                        (self.bt_empresas, e and e["busca_id"] and e["encontrados"]), (self.bt_lista_h, e and e["lista_id"]), (self.bt_mensagem, e and e["mensagem"])):
            b.state(["!disabled" if vale else "disabled"])
        self.bt_pausar.configure(text="Ativar" if t and not t["ativa"] else "Pausar")

    def _abrir(self, tarefa=None, copia=False):
        j = JanelaTarefa(self, tarefa, copia)
        self.wait_window(j)
        if not j.salvo_id or not self.winfo_exists():
            return
        self.app.agente.mudou()
        self.nb.select(0)
        self.ao_mostrar()
        self.tv.selection_set(str(j.salvo_id))
        self.tv.see(str(j.salvo_id))
        self.app.avisar("Tarefa salva")
        if j.executar:
            self.executar()

    def nova(self):
        self._abrir()

    def editar(self):
        t = self.atual()
        if self._rodando(t):
            return E.info(self, "Esta tarefa está em execução. Espere terminar ou cancele antes de alterar.", TITULO)
        if t:
            self._abrir(t)

    def duplicar(self):
        if self.atual():
            self._abrir(self.atual(), copia=True)

    def executar(self):
        t = self.atual()
        if t:
            try:
                self.app.agente.executar_agora(t["id"])
            except ValueError as exc:
                E.erro(self, str(exc), "Executar agora")

    def pausar(self):
        t = self.atual()
        if not t:
            return
        try:
            (A.pausar if t["ativa"] else A.ativar)(t["id"])
        except ValueError as exc:
            return E.erro(self, str(exc), "Ativar tarefa")
        self.app.avisar(f"{t['nome']}: tarefa {'pausada' if t['ativa'] else 'ativada'}")
        self.app.agente.mudou()

    def excluir(self):
        t = self.atual()
        if t and E.confirmar(self, "Excluir tarefa", f"Excluir a tarefa \"{t['nome']}\"?\n\nO histórico, a lista e as empresas encontradas continuam salvos.") \
                and not self._rodando(t):               # pode ter começado enquanto a pergunta estava aberta
            A.excluir(t["id"])
            self.app.avisar("Tarefa excluída")
            self.app.agente.mudou()

    def _menu(self, ev):
        iid = self.tv.identify_row(ev.y)
        if not iid:
            return
        self.tv.selection_set(iid)
        self._estado()
        m = tk.Menu(self, tearoff=0)
        for b, acao in ((self.bt_abrir, self.editar), (self.bt_agora, self.executar), (self.bt_pausar, self.pausar), (self.bt_duplicar, self.duplicar),
                        (self.bt_lista, lambda: self._ver_lista(self.atual())), (self.bt_excluir, self.excluir)):
            m.add_command(label=b.cget("text"), command=acao, state="disabled" if b.instate(["disabled"]) else "normal")
        m.tk_popup(ev.x_root, ev.y_root)

    def _ver_lista(self, r):
        if r and r["lista_id"]:
            self.app.tela("campanhas").abrir_lista(r["lista_id"])

    def ver_empresas(self):
        e = self._execucao()
        b = e and next((b for b in leads.buscas() if b["id"] == e["busca_id"]), None)
        if b:
            self.app.tela("buscar").abrir_resultado(b)

    # ------------------------------------------------------------ opções
    def _ligar(self):
        database.salvar_config("agente_ligado", int(self.v_ligado.get()))
        if self.v_ligado.get():
            A.reagendar()
        else:
            boas_vindas.parar("O Copiloto foi desligado.")
        self.app.avisar("Copiloto ligado" if self.v_ligado.get() else "Copiloto desligado")
        self.app.agente.mudou()

    def _opcoes(self):
        database.salvar_configs({"agente_abrir_sozinho": int(self.v_abrir.get()), "agente_acordar": int(self.v_acordar.get())})
        self.app.agente.mudou()
