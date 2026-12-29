"""Telas do programa: busca, leads e histórico."""
import json
import time
import tkinter as tk
from tkinter import ttk

import acesso
import busca
import conexao
import database
import estilo as E
import leads
import ui_icons as UI
from componentes import ListaLeads, cabecalho, data_br, painel, restringir, simplificar
from tarefa import Tarefa


def duracao(segundos: int) -> str:
    return f"{segundos // 60} min {segundos % 60:02d} s" if segundos >= 60 else f"{segundos} s"


def dados_da_busca(b: dict) -> dict:
    """Os parâmetros de uma busca do histórico, como em busca.Parametros."""
    try:
        opcoes = json.loads(b["opcoes"])
    except ValueError:
        opcoes = {}
    return {**opcoes, **{k: b[k] for k in ("tipo", "uf", "cidade", "bairro")}}


class CaixaSugestoes(ttk.Combobox):
    """Combobox que filtra a lista enquanto se digita, sem diferenciar acentos."""

    def __init__(self, pai, variavel, opcoes=(), **kw):
        super().__init__(pai, textvariable=variavel, **kw)
        self.var = variavel
        self.definir(opcoes)
        self.bind("<KeyRelease>", self._filtrar)
        self.bind("<FocusOut>", lambda e: self.configure(values=self.opcoes), add="+")

    def definir(self, opcoes):
        self.opcoes = list(opcoes)
        self.configure(values=self.opcoes)

    def _filtrar(self, ev):
        if ev.keysym in ("Up", "Down", "Return", "Escape", "Tab"):
            return
        t = simplificar(self.var.get())
        comeco = [o for o in self.opcoes if simplificar(o).startswith(t)]
        self.configure(values=comeco + [o for o in self.opcoes if t in simplificar(o) and o not in comeco])

    def exata(self) -> str:
        """A opção igual ao texto digitado (ignora acentos e maiúsculas), ou o próprio texto."""
        t = simplificar(self.var.get().strip())
        return next((o for o in self.opcoes if simplificar(o) == t), self.var.get().strip())


class TelaBusca(ttk.Frame):
    def __init__(self, pai, app):
        super().__init__(pai)
        self.app, self.tarefa = app, None
        self.columnconfigure(0, weight=1)
        self.rowconfigure(3, weight=1)
        topo = cabecalho(self, "Buscar leads", "Procure pelo tipo de negócio ou pelo nome da empresa. As empresas vêm do Google Maps.")
        topo.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        self.indicador = conexao.IndicadorInternet(topo, app.internet)
        self.indicador.place(relx=1, rely=1, anchor="se")
        self._montar_formulario().grid(row=1, column=0, sticky="ew")
        self._montar_andamento().grid(row=2, column=0, sticky="ew", pady=6)
        self.lista = ListaLeads(self, app, vazio="Faça uma busca para ver os leads aqui.")
        self.lista.grid(row=3, column=0, sticky="nsew")
        self._restaurar()

    def ao_mostrar(self):
        self.app.internet.conferir()

    def _montar_formulario(self):
        c = painel(self)
        f = tk.Frame(c, bg=E.BRANCO)
        f.pack(fill="x", padx=12, pady=8)
        self.v_tipo, self.v_uf, self.v_cidade = tk.StringVar(), tk.StringVar(), tk.StringVar()
        self.v_bairro, self.v_abr = tk.StringVar(), tk.StringVar(value=list(busca.ABRANGENCIAS)[1])
        self.v_email, self.v_redes = tk.BooleanVar(value=True), tk.BooleanVar(value=True)
        self.v_fone, self.v_sem_site = tk.BooleanVar(), tk.BooleanVar()
        self.ufs = {f"{e['nome']} ({uf})": uf for uf, e in busca.municipios().items()}

        self.v_modo = tk.StringVar(value="tipo")
        linha = tk.Frame(c, bg=E.BRANCO)
        linha.pack(fill="x", padx=12, pady=(8, 0), before=f)
        tk.Label(linha, text="Buscar por", font=E.F_NORMAL, fg=E.TEXTO_SUAVE, bg=E.BRANCO).pack(side="left", padx=(0, 10))
        self.modos = [ttk.Radiobutton(linha, text=t, value=v, variable=self.v_modo,
                                      command=self._mudou_modo) for v, t in busca.MODOS.items()]
        for rb in self.modos:
            rb.pack(side="left", padx=(0, 14))

        def rotulo(texto, col, extra="", lin=0):
            r = tk.Frame(f, bg=E.BRANCO)
            r.grid(row=lin, column=col, sticky="w", padx=(0, 10))
            lb = tk.Label(r, text=texto, font=E.F_NEGRITO, fg=E.TEXTO, bg=E.BRANCO)
            lb.pack(side="left")
            tk.Label(r, text=extra, font=E.F_NORMAL, bg=E.BRANCO,
                     fg=E.NEGATIVO if extra == " *" else E.TEXTO_SUAVE).pack(side="left")
            return lb

        for col, peso in enumerate((3, 2, 3, 2, 3)):
            f.columnconfigure(col, weight=peso)
        self.lb_tipo = rotulo("Tipo de negócio", 0, " *")
        rotulo("Estado", 1, " *")
        rotulo("Cidade", 2, " *")
        rotulo("Bairro", 3, " (opcional)")
        rotulo("Abrangência", 4)
        self.cb_tipo = CaixaSugestoes(f, self.v_tipo, busca.TIPOS, width=22)
        self.cb_uf = ttk.Combobox(f, textvariable=self.v_uf, values=list(self.ufs), state="readonly", width=18)
        self.cb_cidade = CaixaSugestoes(f, self.v_cidade, width=22)
        self.en_bairro = ttk.Entry(f, textvariable=self.v_bairro, width=14)
        self.cb_abr = ttk.Combobox(f, textvariable=self.v_abr, values=list(busca.ABRANGENCIAS), state="readonly", width=24)
        self.campos = (self.cb_tipo, self.cb_uf, self.cb_cidade, self.en_bairro, self.cb_abr)
        for col, w in enumerate(self.campos):
            w.grid(row=1, column=col, sticky="ew", padx=(0, 10 if col < 4 else 0), pady=(2, 6))
        self.cb_uf.bind("<<ComboboxSelected>>", lambda e: self._mudou_uf())
        for w in (self.cb_tipo, self.cb_cidade, self.en_bairro):
            w.bind("<Return>", lambda e: self.buscar())

        op = tk.Frame(f, bg=E.BRANCO)
        op.grid(row=2, column=0, columnspan=5, sticky="ew")
        self.opcoes = [ttk.Checkbutton(op, text=t, variable=v) for t, v in (
            ("Procurar e-mails nos sites", self.v_email), ("Procurar redes sociais", self.v_redes),
            ("Somente com telefone", self.v_fone), ("Somente sem site", self.v_sem_site))]
        for ck in self.opcoes:
            ck.pack(side="left", padx=(0, 14))
        self.bt_buscar = ttk.Button(op, text=" Buscar leads", style="Accent.TButton", command=self.buscar)
        UI.botao(self.bt_buscar, "buscar", E.BRANCO)
        self.bt_buscar.pack(side="right")
        self.bt_cancelar = ttk.Button(op, text="Cancelar", command=self.cancelar)
        return c

    def _montar_andamento(self):
        f = ttk.Frame(self)
        f.columnconfigure(0, weight=1)
        self.lb_status = ttk.Label(f, text="", style="Suave.TLabel")
        self.lb_status.grid(row=0, column=0, sticky="w")
        self.lb_tempo = ttk.Label(f, text="", style="Suave.TLabel")
        self.lb_tempo.grid(row=0, column=1, sticky="e")
        self.barra = ttk.Progressbar(f, style="Progresso.Horizontal.TProgressbar", maximum=100)
        self.barra.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(3, 0))
        self.barra.grid_remove()
        return f

    # ------------------------------------------------------------ formulário
    def _mudou_modo(self):
        modo = self.v_modo.get()
        self.lb_tipo.configure(text=busca.MODOS[modo])
        self.cb_tipo.definir(busca.TIPOS if modo == "tipo" else ())
        self.cb_abr.state(["!disabled" if modo == "tipo" else "disabled"])       # pelo nome, a busca é sempre curta

    def _mudou_uf(self):
        self.cb_cidade.definir(busca.cidades(self.ufs.get(self.v_uf.get(), "")))
        self.v_cidade.set("")

    def preencher(self, d: dict):
        uf = next((r for r, sigla in self.ufs.items() if sigla == d.get("uf")), "")
        self.v_uf.set(uf)
        self._mudou_uf()
        self.v_modo.set(d["modo"] if d.get("modo") in busca.MODOS else "tipo")
        self._mudou_modo()
        self.v_tipo.set(d.get("tipo", ""))
        self.v_cidade.set(d.get("cidade", ""))
        self.v_bairro.set(d.get("bairro", ""))
        if d.get("abrangencia") in busca.ABRANGENCIAS:
            self.v_abr.set(d["abrangencia"])
        for chave, var, padrao in (("emails", self.v_email, True), ("redes", self.v_redes, True),
                                   ("so_telefone", self.v_fone, False), ("so_sem_site", self.v_sem_site, False)):
            var.set(bool(d.get(chave, padrao)))

    def _restaurar(self):
        try:
            ultima = json.loads(database.obter_config("ultima_busca", "{}"))
        except ValueError:
            ultima = {}
        self.preencher(ultima or {"uf": "MT", "cidade": "Cuiabá"})

    def _parametros(self):
        return busca.Parametros(
            tipo=self.v_tipo.get().strip(), uf=self.ufs.get(self.v_uf.get(), ""), cidade=self.cb_cidade.exata(),
            bairro=self.v_bairro.get().strip(), abrangencia=self.v_abr.get(), emails=self.v_email.get(),
            redes=self.v_redes.get(), so_telefone=self.v_fone.get(), so_sem_site=self.v_sem_site.get(),
            modo=self.v_modo.get())

    def abrir_resultado(self, b: dict) -> bool:
        """Mostra os leads de uma busca do histórico. False se há uma busca em andamento."""
        if self.buscando:
            E.info(self, "Há uma busca em andamento. Aguarde o fim ou cancele antes.")
            return False
        self.preencher(dados_da_busca(b))
        self.lista.vazio = "Esta busca não tem leads salvos."
        self.lista.definir(leads.listar(b["id"]), f"{b['tipo']} {b['cidade']} {b['uf']}")
        self.lb_status.configure(text=f"Resultados salvos da busca de {data_br(b['criada_em'])}.")
        self.app.mostrar("buscar")
        return True

    # ------------------------------------------------------------ busca
    @property
    def buscando(self) -> bool:
        return self.tarefa is not None

    def buscar(self):
        if self.buscando:
            return
        if self.app.agente.executando:
            return E.erro(self, f"O Copiloto está executando a tarefa \"{self.app.agente.executando['nome']}\". Espere ela terminar ou "
                                "cancele em Copiloto IA.", "Buscar leads")
        p = self._parametros()
        try:
            busca.validar(p)
        except busca.ErroBusca as exc:
            return E.erro(self, str(exc))
        if self.app.internet.estado == conexao.SEM_INTERNET:        # pode ter voltado depois da última consulta
            self.bt_buscar.state(["disabled"])
            self.lb_status.configure(text="Verificando a internet…")
            return self.app.internet.conferir(self._soube_da_internet)
        self._iniciar(p)

    def _soube_da_internet(self, estado):
        self.bt_buscar.state(["!disabled"])
        self.lb_status.configure(text="")
        if estado != conexao.SEM_INTERNET:
            return self.buscar()
        E.erro(self, "O computador está sem internet, e a busca precisa dela para consultar o Google Maps.\n\n"
                     "Confira o Wi-Fi ou o cabo de rede e tente de novo.", "Sem internet")

    def _iniciar(self, p):
        self.v_cidade.set(p.cidade)
        database.salvar_config("ultima_busca", json.dumps(p.para_dict()))
        self.parametros, self.inicio = p, time.monotonic()
        self._ocupado(True)
        self.barra["value"] = 0
        self.tarefa = Tarefa(self, lambda cancelar, prog: busca.executar(p, cancelar, prog),
                             self._progresso, self._concluiu, self._falhou)
        self._relogio()

    def cancelar(self):
        if self.buscando:
            self.tarefa.cancelar.set()
            self.bt_cancelar.state(["disabled"])

    def _ocupado(self, sim):
        for w in (*self.modos, *self.campos, *self.opcoes, self.bt_buscar):
            w.state(["disabled" if sim else "!disabled"])
        if not sim:
            self._mudou_modo()
        if sim:
            self.bt_cancelar.state(["!disabled"])
            self.bt_cancelar.pack(side="right", padx=6)
            self.barra.grid()
        else:
            self.bt_cancelar.pack_forget()
            self.barra.grid_remove()

    def _relogio(self):
        if self.buscando:
            self.lb_tempo.configure(text=duracao(int(time.monotonic() - self.inicio)))
            E.agendar(self, 1000, self._relogio)

    def _progresso(self, info):
        texto, pct = info
        self.lb_status.configure(text=texto)
        if pct is not None:
            self.barra["value"] = max(self.barra["value"], pct)      # nunca recua

    def _terminou(self) -> int:
        self.tarefa = None
        self._ocupado(False)
        self.lb_tempo.configure(text="")
        return int(time.monotonic() - self.inicio)

    def _concluiu(self, r: busca.Resultado):
        segundos = self._terminou()
        p = self.parametros
        res = leads.salvar_busca(p.para_dict(), r.linhas, r.situacao, r.mensagem, segundos)
        self.lista.v_texto.set("")
        self.lista.v_filtro.set("Todos")
        if not res["encontrados"]:
            self.lista.vazio = "Nenhuma empresa encontrada nesta busca."
        self.lista.definir(leads.listar(res["id"]), f"{p.tipo} {p.cidade} {p.uf}")
        n, novos = res["encontrados"], res["novos"]
        self.lb_status.configure(text=" ".join(filter(None, (
            r.mensagem, f"{n} {'lead encontrado' if n == 1 else 'leads encontrados'} em {duracao(segundos)}, "
                        f"{novos} {'novo' if novos == 1 else 'novos'}."))))
        self.app.dados_alterados()
        self.app.mascote.dizer(f"Busca terminada: {n} {'empresa' if n == 1 else 'empresas'}, {novos} {'nova' if novos == 1 else 'novas'}.", "buscar", n > 0)
        if r.situacao == "Incompleta":
            E.messagebox.showwarning("Busca incompleta", f"{r.mensagem}\n\nOs {res['encontrados']} leads encontrados foram "
                                     "salvos.", parent=self)

    def _falhou(self, exc):
        segundos = self._terminou()
        if not isinstance(exc, busca.ErroBusca):
            self.app.registrar_erro(exc)
            exc = f"A busca não foi concluída.\n\n{exc}"
        leads.salvar_busca(self.parametros.para_dict(), [], "Falhou", str(exc), segundos)
        self.lb_status.configure(text="A busca não foi concluída.")
        self.app.dados_alterados()
        E.erro(self, str(exc), "Buscar leads")


class TelaLeads(ttk.Frame):
    def __init__(self, pai, app):
        super().__init__(pai)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        cabecalho(self, "Meus leads", "Todas as empresas já encontradas, sem repetição.").grid(
            row=0, column=0, sticky="ew", pady=(0, 6))
        self.lista = ListaLeads(self, app, "leads", "Nenhum lead salvo ainda. Comece por Buscar leads.")
        self.lista.grid(row=1, column=0, sticky="nsew")

    def ao_mostrar(self):
        self.lista.definir(leads.listar())


class TelaHistorico(ttk.Frame):
    COLUNAS = (("data", "Data", 145, "center"), ("tipo", "Tipo ou nome", 200, "w"), ("local", "Local", 230, "w"),
               ("situacao", "Situação", 100, "center"), ("encontrados", "Leads", 70, "center"), ("novos", "Novos", 70, "center"),
               ("duracao", "Duração", 100, "center"), ("mensagem", "Observação", 260, "w"))

    def __init__(self, pai, app):
        super().__init__(pai)
        self.app, self.buscas = app, {}
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        cabecalho(self, "Histórico de buscas", "Reabra os resultados de uma busca ou repita com os mesmos dados.").grid(
            row=0, column=0, sticky="ew", pady=(0, 6))
        quadro, self.tv = E.tabela_com_rolagem(self, self.COLUNAS, selectmode="browse")
        quadro.grid(row=1, column=0, sticky="nsew")
        self.tv.tag_configure("Falhou", foreground=E.NEGATIVO)
        self.tv.bind("<Double-1>", lambda e: self.ver() if self.tv.identify_region(e.x, e.y) == "cell" else None)
        self.tv.bind("<<TreeviewSelect>>", lambda e: self._estado())
        acoes = ttk.Frame(self)
        acoes.grid(row=2, column=0, sticky="ew", pady=6)
        self.botoes = [ttk.Button(acoes, text="Ver resultados", style="Accent.TButton", command=self.ver),
                       ttk.Button(acoes, text="Repetir busca", command=self.repetir),
                       ttk.Button(acoes, text="Importar para lista", command=self.importar),
                       ttk.Button(acoes, text="Excluir do histórico", style="Perigo.TButton", command=self.excluir)]
        for b in self.botoes:
            b.pack(side="left", padx=(0, 4))
        restringir("campanhas.usar", self.botoes[2])
        restringir("registros.excluir", self.botoes[3])

    def ao_mostrar(self):
        self.tv.delete(*self.tv.get_children())
        self.buscas = {str(b["id"]): b for b in leads.buscas()}
        for n, (iid, b) in enumerate(self.buscas.items()):
            local = ", ".join(t for t in (b["bairro"], b["cidade"]) if t) + f" - {b['uf']}"
            self.tv.insert("", "end", iid=iid, tags=("impar" if n % 2 else "par", b["situacao"]), values=(
                data_br(b["criada_em"]), b["tipo"], local, b["situacao"], b["encontrados"], b["novos"],
                duracao(b["duracao_s"]), b["mensagem"]))
        self._estado()

    def _atual(self):
        sel = self.tv.selection()
        return self.buscas.get(sel[0]) if sel else None

    def _estado(self):
        atual = self._atual()
        for b in self.botoes:
            b.state(["!disabled" if atual else "disabled"])
        if atual and not atual["encontrados"]:
            self.botoes[2].state(["disabled"])

    def ver(self):
        b = self._atual()
        if b:
            self.app.tela("buscar").abrir_resultado(b)

    def importar(self):
        acesso.exigir("campanhas.usar")
        b = self._atual()
        if b and b["encontrados"]:
            from campanhas import JanelaEscolherLista
            JanelaEscolherLista(self, self.app, leads.listar(b["id"]), f"{b['tipo']} {b['cidade']} {b['uf']}")

    def repetir(self):
        b, tela = self._atual(), self.app.tela("buscar")
        if b and tela.buscando:
            E.info(self, "Há uma busca em andamento. Aguarde o fim ou cancele antes.")
        elif b:
            tela.preencher(dados_da_busca(b))
            self.app.mostrar("buscar")
            tela.buscar()

    def excluir(self):
        acesso.exigir("registros.excluir")
        b = self._atual()
        if b and E.confirmar(self, "Excluir do histórico", "Excluir esta busca do histórico?\nOs leads encontrados "
                             "continuam salvos em Meus leads."):
            leads.excluir_busca(b["id"])
            self.ao_mostrar()
            self.app.dados_alterados()
