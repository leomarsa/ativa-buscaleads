"""Tela Vendas: orçamentos e pedidos, recebimentos e resultado por vendedor. As regras ficam em vendas_dados.py."""
import tkinter as tk
from datetime import date, timedelta
from tkinter import filedialog, ttk

import acesso
import catalogo_dados as C
import conexao
import database
import estilo as E
import exportacao
import paths
import ui_icons as UI
import vendas_dados as V
import whatsapp_dados
from busca import simplificar
from campanhas import qtd
from componentes import CampoFiltro, Card, ComWhatsApp, cabecalho, restringir
from funil_janelas import protegido
from responsive_layout import tooltip
from vendas_janelas import JanelaCancelar, JanelaEnviar, JanelaMeta, JanelaPedido, JanelaReceber

TODOS = "Todos os vendedores"


def inteiro(centavos) -> str:
    """Valor sem os centavos, para caber nos cards."""
    return "R$ " + f"{(centavos + 50) // 100:,}".replace(",", ".")


def periodos() -> dict:
    """Nome -> (primeiro dia, último dia)."""
    hoje = date.today()
    mes, ano = hoje.replace(day=1), hoje.replace(month=1, day=1)
    anterior = mes - timedelta(days=1)
    fim_mes = V.somar_meses(mes, 1) - timedelta(days=1)
    r = {"Este mês": (mes, fim_mes), "Mês passado": (anterior.replace(day=1), anterior), "Últimos 3 meses": (V.somar_meses(mes, -2), fim_mes),
         "Este ano": (ano, ano.replace(month=12, day=31)), "Ano passado": (ano.replace(year=ano.year - 1), ano - timedelta(days=1))}
    return {k: (a.isoformat(), b.isoformat()) for k, (a, b) in r.items()}


class Aba(ttk.Frame):
    """Cards, filtros, tabela e botões. Quem estende define as colunas, os cards e quem passa em cada filtro."""

    COLUNAS, OCULTAVEIS, CARDS, BUSCA, NUMERICAS = (), (), (), (), {}
    ORDEM = ("", False)                 # em branco: na ordem em que os dados chegam
    EXEMPLO = VAZIO = ""

    def __init__(self, pai, app):
        super().__init__(pai, padding=(0, 9, 0, 0))
        self.app, self.itens, self.visiveis = app, [], []
        self._ordem, self._desc = self.ORDEM
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)
        q = ttk.Frame(self)
        q.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        self.cards = {}
        for i, (k, titulo, icone) in enumerate(self.CARDS):
            q.columnconfigure(i, weight=1, uniform="card")
            self.cards[k] = Card(q, titulo, icone)
            self.cards[k].grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 3, 0 if i == len(self.CARDS) - 1 else 3))
        self.barra = ttk.Frame(self)
        self.barra.grid(row=1, column=0, sticky="ew", pady=(0, 5))
        self.v_texto = tk.StringVar(self)
        self.v_texto.trace_add("write", lambda *_: self._mostrar())
        if self.EXEMPLO:
            CampoFiltro(self.barra, self.v_texto, self.EXEMPLO, 34).pack(side="left", padx=(0, 6))
        self.montar_filtros()
        self.lb_total = ttk.Label(self.barra, style="Suave.TLabel")
        self.lb_total.pack(side="left", padx=4)
        q, self.tv = E.tabela_com_rolagem(self, self.COLUNAS, 8, self.OCULTAVEIS, selectmode="browse")
        q.grid(row=2, column=0, sticky="nsew")
        for campo, *_ in self.COLUNAS:
            self.tv.heading(campo, command=lambda c=campo: self._ordenar(c))
        self.tv.tag_configure("alerta", foreground=E.NEGATIVO)
        self.tv.tag_configure("bom", foreground=E.POSITIVO)
        self.tv.tag_configure("apagado", foreground=E.TEXTO_SUAVE)
        self.tv.bind("<<TreeviewSelect>>", lambda e: self._estado())
        self.tv.bind("<Double-1>", lambda e: self.abrir() if self.tv.identify_region(e.x, e.y) == "cell" else None)
        self.tv.bind("<Return>", lambda e: self.abrir())
        self.tv.bind("<Button-3>", self._menu)
        self.lb_vazio = tk.Label(self.tv, bg=E.BRANCO, fg=E.TEXTO_SUAVE, font=E.F_NORMAL)
        self.acoes = ttk.Frame(self)
        self.acoes.grid(row=3, column=0, sticky="ew", pady=6)
        self.montar_acoes()

    def filtro(self, valores, largura, ao_mudar=None) -> tuple:
        """(variável, lista): lista de escolha na barra."""
        v = tk.StringVar(self, valores[0])
        cb = ttk.Combobox(self.barra, textvariable=v, values=valores, state="readonly", width=largura)
        cb.pack(side="left", padx=(0, 6))
        v.trace_add("write", lambda *_: (ao_mudar or self._mostrar)())
        return v, cb

    def botao(self, texto, acao, estilo="TButton", **kw):
        b = ttk.Button(self.acoes, text=texto, command=acao, style=estilo, **kw)
        b.pack(side="left", padx=(0, 4))
        return b

    def filtro_vendedor(self):
        """Só para quem vê os pedidos de todos."""
        self.v_vendedor, self.cb_vendedor = self.filtro([TODOS], 18)

    def _atualizar_vendedores(self):
        nomes = sorted({r["vendedor"] for r in self.itens} - {""}, key=str.casefold)
        self.cb_vendedor.configure(values=[TODOS, *nomes])
        if self.v_vendedor.get() not in (TODOS, *nomes):
            self.v_vendedor.set(TODOS)
        if nomes and acesso.pode("pedidos.todos"):
            self.cb_vendedor.pack(side="left", padx=(0, 6), before=self.lb_total)
        else:
            self.cb_vendedor.pack_forget()

    def do_vendedor(self, r) -> bool:
        return self.v_vendedor.get() in (TODOS, r["vendedor"])

    def carregar(self, itens):
        self.itens = itens
        for r in itens:
            r["_busca"] = simplificar(" ".join(str(r[c]) for c in self.BUSCA))
        self._mostrar()

    def _ordenar(self, campo):
        self._desc = not self._desc if campo == self._ordem else False
        self._ordem = campo
        self._mostrar()

    def _chave(self, r):
        v = r[self.NUMERICAS.get(self._ordem, self._ordem)]
        return simplificar(v) or None if isinstance(v, str) else v

    def _mostrar(self):
        termos, sel = simplificar(self.v_texto.get()).split(), self.tv.selection()
        lista = [r for r in self.itens if self.passa(r) and all(t in r["_busca"] for t in termos)]
        if self._ordem:
            cheios = sorted((r for r in lista if self._chave(r) is not None), key=self._chave, reverse=self._desc)
            lista = cheios + [r for r in lista if self._chave(r) is None]       # sem valor fica sempre no fim
        self.visiveis = lista
        self.tv.delete(*self.tv.get_children())
        for n, r in enumerate(lista):
            self.tv.insert("", "end", iid=str(r["id"]), values=[r[c] for c, *_ in self.COLUNAS], tags=("impar" if n % 2 else "par", self.cor(r)))
        self.tv.selection_set([i for i in sel if self.tv.exists(i)])
        for c, titulo, *_ in self.COLUNAS:
            self.tv.heading(c, text=titulo + ((" ▼" if self._desc else " ▲") if c == self._ordem else ""))
        self.lb_total.configure(text=self.frase())
        if lista:
            self.lb_vazio.place_forget()
        else:
            self.lb_vazio.configure(text="Nada atende ao filtro." if self.itens else self.VAZIO)
            self.lb_vazio.place(relx=0.5, rely=0.5, anchor="center")
        self._estado()

    def atual(self):
        sel = self.tv.selection()
        return next((r for r in self.visiveis if str(r["id"]) == sel[0]), None) if sel else None

    def escolher(self, item_id):
        if self.tv.exists(str(item_id)):
            self.tv.selection_set(str(item_id))
            self.tv.see(str(item_id))

    def _ligar(self, *pares):
        for b, ativo in pares:
            b.state(["!disabled" if ativo else "disabled"])

    def _menu(self, ev):
        iid = self.tv.identify_row(ev.y)
        if iid:
            self.tv.selection_set(iid)
            m = tk.Menu(self, tearoff=0)
            for texto, acao, ativo in self.opcoes(self.atual()):
                m.add_command(label=texto, command=acao, state="normal" if ativo else "disabled") if texto else m.add_separator()
            m.tk_popup(ev.x_root, ev.y_root)

    def _mudou(self, aviso=""):
        """Depois de gravar: atualiza as três abas e o que mais depende disso."""
        if aviso:
            self.app.avisar(aviso)
        self.app.dados_alterados()

    def _janela(self, classe, *args):
        j = classe(self, *args)
        self.wait_window(j)
        return j

    # quem estende muda o que precisar
    def montar_filtros(self): pass
    def montar_acoes(self): pass
    def passa(self, r) -> bool: return True
    def cor(self, r) -> str: return ""
    def frase(self) -> str: return ""
    def opcoes(self, r) -> list: return []
    def abrir(self): pass
    def _estado(self): pass

    # ------------------------------------------------------------ exportar
    def botao_exportar(self):
        b = ttk.Menubutton(self.acoes, text="Exportar", style="TButton")
        m = tk.Menu(b, tearoff=0)
        m.add_command(label="Planilha do Excel…", command=lambda: self.exportar("xlsx"))
        m.add_command(label="Arquivo CSV…", command=lambda: self.exportar("csv"))
        b.configure(menu=m)
        b.pack(side="right")
        restringir("dados.exportar", b)
        return b

    def exportar(self, extensao):
        """Leva o que está no filtro, na ordem da tela."""
        acesso.exigir("dados.exportar")
        colunas, nome = self.exportacao()
        destino = salvar_como(self, f"Exportar {nome}", exportacao.nome_sugerido(nome, extensao), extensao)
        if destino and gravar_arquivo(self, f"Exportar {nome}", lambda: exportacao.exportar(self.visiveis, destino, colunas, nome.capitalize())):
            self.app.avisar(qtd(len(self.visiveis), "linha exportada", "linhas exportadas"))
            oferecer_abrir(self, destino)


def salvar_como(pai, titulo, nome, extensao) -> str:
    pasta = database.obter_config("pasta_exportacao")
    if not pasta or not paths.Path(pasta).is_dir():
        pasta = str(paths.subpasta("exports"))
    tipo = {"csv": "CSV", "xlsx": "Excel", "pdf": "PDF"}[extensao]
    return filedialog.asksaveasfilename(parent=pai, title=titulo, initialdir=pasta, initialfile=nome, defaultextension="." + extensao, filetypes=[(tipo, f"*.{extensao}")])


def gravar_arquivo(pai, titulo, gravar) -> bool:
    try:
        gravar()
        return True
    except ImportError:
        E.erro(pai, "Falta uma biblioteca para gerar o arquivo. Execute instalar.bat e tente de novo.", titulo)
    except OSError as exc:
        E.erro(pai, f"Não foi possível gravar o arquivo. Se ele estiver aberto em outro programa, feche-o.\n\n{exc}", titulo)
    return False


def oferecer_abrir(pai, destino):
    if E.confirmar(pai, "Arquivo salvo", f"{destino}\n\nAbrir agora?"):
        E.abrir_no_sistema(destino)


class AbaPedidos(ComWhatsApp, Aba):
    ativando = False
    COLUNAS = (("numero", "Número", 80, "center"), ("data_br", "Data", 95, "center"), ("cliente", "Cliente", 270, "w"), ("vendedor", "Vendedor", 130, "w"),
               ("situacao_nome", "Situação", 140, "center"), ("entrega_br", "Entrega", 95, "center"), ("total_reais", "Total", 120, "e"),
               ("aberto_texto", "A receber", 120, "e"), ("vencimento_br", "Vencimento", 105, "center"))
    OCULTAVEIS = ("vendedor", "entrega_br")
    NUMERICAS = {"numero": "id", "data_br": "data", "entrega_br": "entrega", "total_reais": "total", "aberto_texto": "aberto", "vencimento_br": "vencimento"}
    CARDS = (("orcamentos", "Orçamentos em aberto", "licitacoes"), ("abertos", "Para entregar", "pacote"), ("mes", "Vendido no mês", "lucro"), ("receber", "A receber", "moedas"))
    BUSCA = ("numero", "cliente", "fantasia", "documento", "documento_cliente", "vendedor", "referencia")
    EXEMPLO, VAZIO = "Cliente, número ou referência", "Nenhum pedido ainda. Clique em Novo orçamento para começar."
    SITUACOES = {"Em aberto": lambda r: r["situacao"] in V.EDITAVEIS or r["aberto"] > 0, "Orçamentos": lambda r: r["situacao"] == V.ORCAMENTO,
                 "Para entregar": lambda r: r["situacao"] in (V.CONFIRMADO, V.ANDAMENTO), "Concluídos": lambda r: r["situacao"] == V.CONCLUIDO,
                 "Pagamento em atraso": lambda r: r["em_atraso"], "Cancelados": lambda r: r["situacao"] == V.CANCELADO, "Todos": lambda r: True}
    PASSOS = {V.ORCAMENTO: "Confirmar pedido", V.CONFIRMADO: "Iniciar", V.ANDAMENTO: "Concluir", V.CONCLUIDO: "Reabrir", V.CANCELADO: "Reabrir"}

    def montar_filtros(self):
        self.v_situacao, _ = self.filtro(list(self.SITUACOES), 17)
        self.v_periodo, _ = self.filtro(["Qualquer data", *periodos()], 15)
        self.filtro_vendedor()

    def montar_acoes(self):
        self.bt_abrir = self.botao("Abrir", self.abrir)
        self.bt_passo = self.botao("Confirmar pedido", self.avancar, "Contorno.TButton", width=16)
        self.bt_receber = self.botao("Receber", self.receber)
        self.bt_pdf = self.botao("Gerar PDF", self.pdf)
        self.bt_zap = self.botao("Enviar WhatsApp", self.enviar_whatsapp)
        restringir("whatsapp.enviar", self.bt_zap)
        tooltip(self.bt_zap, lambda: self.motivo_whatsapp(self.atual()), lambda: self.motivo_whatsapp(self.atual()))
        self.bt_duplicar = self.botao("Duplicar", self.duplicar)
        self.bt_cancelar = self.botao("Cancelar pedido", self.cancelar, "Perigo.TButton")
        self.bt_exportar = self.botao_exportar()
        self.app.internet.acompanhar(self, lambda estado: self._estado())

    def recarregar(self):
        itens = V.listar()
        for r in itens:
            r["aberto_texto"] = C.reais(r["aberto"]) if r["aberto"] else ""
        s = V.resumo(itens)
        self.cards["orcamentos"].definir(inteiro(s["orcamentos"]["valor"]), qtd(s["orcamentos"]["n"], "orçamento", "orçamentos"))
        self.cards["abertos"].definir(inteiro(s["abertos"]["valor"]), qtd(s["abertos"]["n"], "pedido", "pedidos"))
        self.cards["mes"].definir(inteiro(s["mes"]["valor"]), qtd(s["mes"]["n"], "venda", "vendas"))
        self.cards["receber"].definir(inteiro(s["receber"]["valor"]), f"{s['receber']['n']} em atraso" if s["receber"]["n"] else "")
        self.itens = itens
        self._atualizar_vendedores()
        self.carregar(itens)

    def passa(self, r):
        inicio, fim = periodos().get(self.v_periodo.get(), ("", "9"))
        return self.SITUACOES[self.v_situacao.get()](r) and inicio <= r["data"] <= fim and self.do_vendedor(r)

    def cor(self, r):
        return ("alerta" if r["em_atraso"] or r["entrega_atrasada"] else "apagado" if r["situacao"] == V.CANCELADO or r["vencido"]
                else "bom" if r["situacao"] == V.CONCLUIDO and not r["aberto"] else "")

    def frase(self):
        return f"{qtd(len(self.visiveis), 'pedido', 'pedidos')}, {C.reais(sum(r['total'] for r in self.visiveis))}" if self.visiveis else ""

    def exportacao(self):
        return V.COLUNAS_EXPORTAR + (V.COLUNAS_CUSTO if acesso.pode("valores.custo") else ()), "pedidos"

    def _pode_passo(self, r) -> bool:
        return acesso.pode({V.ORCAMENTO: "pedidos.confirmar", V.CONFIRMADO: "pedidos.ver", V.ANDAMENTO: "pedidos.ver"}.get(r["situacao"], "pedidos.cancelar"))

    def _estado(self):
        r = self.atual()
        s = r and r["situacao"]
        self.bt_passo.configure(text=self.PASSOS[s or V.ORCAMENTO])
        self._ligar((self.bt_abrir, r), (self.bt_passo, r and self._pode_passo(r)), (self.bt_receber, r and r["vencimento"] and acesso.pode("pedidos.receber")),
                    (self.bt_pdf, r), (self.bt_zap, r and not self.motivo_whatsapp(r)), (self.bt_duplicar, r and acesso.pode("pedidos.criar")), (self.bt_cancelar, s in V.EDITAVEIS and acesso.pode("pedidos.cancelar")),
                    (self.bt_exportar, self.visiveis))

    def motivo_whatsapp(self, r) -> str:
        """Por que não dá para enviar este pedido agora, ou vazio."""
        if not r:
            return "Selecione um pedido para enviar."
        if r["situacao"] == V.CANCELADO:
            return "Pedido cancelado não é enviado."
        if not (whatsapp_dados.configurado() and whatsapp_dados.obter("instancia")):
            return "Configure o WhatsApp na tela WhatsApp Connect."
        if self.app.internet.ligada:
            return ""
        return "O computador está sem internet." if self.app.internet.estado == conexao.SEM_INTERNET else "Verificando a internet…"

    def opcoes(self, r):
        s, p = r["situacao"], acesso.pode
        return [("Abrir…", self.abrir, True), ("Gerar PDF…", self.pdf, True),
                *([("Enviar por WhatsApp…", self.enviar_whatsapp, not self.motivo_whatsapp(r))] if p("whatsapp.enviar") else []), ("Copiar resumo para mensagem", self.copiar_resumo, True),
                ("Duplicar…", self.duplicar, p("pedidos.criar")), ("", None, None),
                (self.PASSOS[s] + ("…" if s == V.ORCAMENTO else ""), self.avancar, self._pode_passo(r)),
                *([("Concluir", self.concluir, True)] if s == V.CONFIRMADO else []),
                ("Registrar recebimento…", self.receber, r["vencimento"] and p("pedidos.receber")), ("", None, None),
                ("Cancelar pedido…", self.cancelar, s in V.EDITAVEIS and p("pedidos.cancelar")), ("Excluir orçamento…", self.excluir, s == V.ORCAMENTO and p("pedidos.excluir"))]

    # ------------------------------------------------------------ ações
    def _pedido(self):
        """O pedido escolhido, lido de novo do banco."""
        r = self.atual()
        if r:
            try:
                return V.obter(r["id"])
            except ValueError as exc:
                E.erro(self, str(exc), "Vendas")
                self.recarregar()

    def editar(self, p):
        """Abre a janela de um pedido, novo ou não."""
        salvo = self._janela(JanelaPedido, self.app, p).salvo_id
        if salvo and self.winfo_exists():
            self._mudou(f"Pedido {V.numero(salvo)} salvo")
            if not self.tv.exists(str(salvo)):          # o filtro esconderia o que acabou de ser gravado
                self.v_texto.set("")
                self.v_situacao.set("Todos")
                self.v_periodo.set("Qualquer data")
                self.v_vendedor.set(TODOS)
            self.escolher(salvo)

    def abrir(self):
        p = self._pedido()
        if p:
            self.editar(p)

    def duplicar(self):
        if self.atual() and acesso.pode("pedidos.criar"):
            self.editar(V.copia(self.atual()["id"]))

    def _mudar(self, acao, p, aviso):
        if protegido(self.winfo_toplevel(), lambda: acao(p["id"])):
            self._mudou(f"Pedido {p['numero']}: {aviso}")
            return True
        return False

    def avancar(self):
        p = self._pedido()
        if not p:
            return
        if p["situacao"] == V.ORCAMENTO:
            return self.confirmar(p)
        acao, aviso = {V.CONFIRMADO: (V.iniciar, "em andamento"), V.ANDAMENTO: (V.concluir, "concluído")}.get(p["situacao"], (V.reabrir, "reaberto"))
        self._mudar(acao, p, aviso)

    def confirmar(self, p):
        falta = V.faltas(p["itens"], p["entrega"], p["devolucao"], p["id"])
        partes = [f"Confirmar o pedido {p['numero']}, de {p['cliente']}, no valor de {p['total_reais']}?"]
        if p["vencido"]:
            partes.append(f"A validade do orçamento terminou em {p['validade_br']}.")
        if falta:
            partes.append("Quantidade insuficiente:\n" + "\n".join(falta))
        partes.append("Ele passa a contar como venda" + (" e os produtos vendidos saem do estoque." if any(i["tipo"] == V.PRODUTO for i in p["itens"]) else "."))
        if E.confirmar(self, "Confirmar pedido", "\n\n".join(partes)):
            self._mudar(V.confirmar, p, "confirmado")

    def concluir(self):
        p = self._pedido()
        if p:
            self._mudar(V.concluir, p, "concluído")

    def cancelar(self):
        p = self._pedido()
        if p and self._janela(JanelaCancelar, p).mudou:
            self._mudou(f"Pedido {p['numero']} cancelado")

    def excluir(self):
        p = self._pedido()
        if p and E.confirmar(self, "Excluir orçamento", f"Excluir o orçamento {p['numero']}, de {p['cliente']}?\n\nEsta ação não pode ser desfeita."):
            self._mudar(V.excluir, p, "excluído")

    def receber(self):
        p = self._pedido()
        aberta = p and next((x for x in p["parcelas"] if not x["recebida_em"]), None)
        if aberta and self._janela(JanelaReceber, aberta, p["cliente"], p["numero"]).mudou:
            self._mudou(f"Pedido {p['numero']}: parcela {aberta['numero']} recebida")

    def copiar_resumo(self):
        import pedido_pdf
        p = self._pedido()
        if p:
            self.clipboard_clear()
            self.clipboard_append(pedido_pdf.resumo(p))
            self.app.avisar("Resumo copiado. Cole na conversa com o cliente.")

    def enviar_whatsapp(self):
        acesso.exigir("whatsapp.enviar")
        p = self._pedido()
        if p and not self.motivo_whatsapp(p):
            self._com_whatsapp("Enviar por WhatsApp", lambda: self._enviar_whatsapp(p))

    def _enviar_whatsapp(self, p):
        if self._janela(JanelaEnviar, p).mudou:
            self._mudou(f"Pedido {p['numero']} enviado para {p['cliente']}")

    def pdf(self):
        p = self._pedido()
        if not p:
            return
        try:
            import pedido_pdf
        except ImportError:
            return E.erro(self, "Falta uma biblioteca para gerar o arquivo. Execute instalar.bat e tente de novo.", "Gerar PDF")
        destino = salvar_como(self, "Gerar PDF", pedido_pdf.nome_arquivo(p), "pdf")

        if destino and gravar_arquivo(self, "Gerar PDF", lambda: pedido_pdf.gerar(p, destino)):
            oferecer_abrir(self, destino)


class AbaRecebimentos(Aba):
    COLUNAS = (("vencimento_br", "Vencimento", 110, "center"), ("cliente", "Cliente", 280, "w"), ("numero_pedido", "Pedido", 85, "center"),
               ("parcela", "Parcela", 85, "center"), ("vendedor", "Vendedor", 140, "w"), ("forma", "Forma", 150, "w"), ("valor_reais", "Valor", 120, "e"),
               ("estado", "Situação", 110, "center"), ("recebida_br", "Recebida em", 110, "center"))
    OCULTAVEIS = ("vendedor", "forma")
    NUMERICAS = {"vencimento_br": "vencimento", "recebida_br": "recebida_em", "valor_reais": "valor", "numero_pedido": "pedido_id"}
    CARDS = (("aberto", "A receber", "moedas"), ("vencidas", "Vencidas", "alertas"), ("semana", "Próximos 7 dias", "prazos"), ("mes", "Recebido no mês", "lucro"))
    BUSCA = ("cliente", "numero_pedido", "vendedor", "forma")
    EXEMPLO, VAZIO = "Filtrar por cliente, pedido ou forma", "As parcelas dos pedidos confirmados aparecem aqui."
    ESTADOS = {"Em aberto": lambda r: not r["recebida_em"], "Vencidas": lambda r: r["atrasada"], "Recebidas": lambda r: r["recebida_em"], "Todas": lambda r: True}

    def montar_filtros(self):
        self.v_estado, _ = self.filtro(list(self.ESTADOS), 13)
        self.v_periodo, _ = self.filtro(["Qualquer vencimento", *periodos()], 19)
        self.filtro_vendedor()

    def montar_acoes(self):
        self.bt_receber = self.botao("Registrar recebimento", self.receber, "Contorno.TButton")
        self.bt_estornar = self.botao("Estornar", self.estornar, "Perigo.TButton")
        self.bt_abrir = self.botao("Abrir pedido", self.abrir)
        self.bt_exportar = self.botao_exportar()

    def recarregar(self):
        self.itens, hoje = V.parcelas(), date.today()
        semana = (hoje + timedelta(days=7)).isoformat()
        grupos = {"aberto": [r for r in self.itens if not r["recebida_em"]], "vencidas": [r for r in self.itens if r["atrasada"]],
                  "semana": [r for r in self.itens if not r["recebida_em"] and hoje.isoformat() <= r["vencimento"] <= semana],
                  "mes": [r for r in self.itens if r["recebida_em"][:7] == hoje.isoformat()[:7]]}
        for k, v in grupos.items():
            self.cards[k].definir(inteiro(sum(r["valor"] for r in v)), qtd(len(v), "parcela", "parcelas") if v else "")
        self._atualizar_vendedores()
        self.carregar(self.itens)

    def passa(self, r):
        inicio, fim = periodos().get(self.v_periodo.get(), ("", "9"))
        return self.ESTADOS[self.v_estado.get()](r) and inicio <= r["vencimento"] <= fim and self.do_vendedor(r)

    def cor(self, r):
        return "alerta" if r["atrasada"] else "bom" if r["recebida_em"] else ""

    def frase(self):
        return f"{qtd(len(self.visiveis), 'parcela', 'parcelas')}, {C.reais(sum(r['valor'] for r in self.visiveis))}" if self.visiveis else ""

    def exportacao(self):
        return V.COLUNAS_PARCELAS, "recebimentos"

    def _estado(self):
        r, pode = self.atual(), acesso.pode("pedidos.receber")
        self._ligar((self.bt_receber, r and not r["recebida_em"] and pode), (self.bt_estornar, r and r["recebida_em"] and pode), (self.bt_abrir, r),
                    (self.bt_exportar, self.visiveis))

    def opcoes(self, r):
        pode = acesso.pode("pedidos.receber")
        return [("Registrar recebimento…", self.receber, not r["recebida_em"] and pode), ("Estornar…", self.estornar, r["recebida_em"] and pode), ("Abrir pedido…", self.abrir, True)]

    def abrir(self):
        if self.atual():
            self.app.tela("vendas").abrir(self.atual()["pedido_id"])

    def receber(self):
        r = self.atual()
        if r and self._janela(JanelaReceber, r, r["cliente"], r["numero_pedido"]).mudou:
            self._mudou(f"Pedido {r['numero_pedido']}: parcela {r['numero']} recebida")

    def estornar(self):
        r = self.atual()
        if r and E.confirmar(self, "Estornar recebimento", f"Desfazer o recebimento de {r['valor_reais']}, de {r['cliente']}?\n\nA parcela volta a ficar em aberto. O histórico guarda o estorno."):
            if protegido(self.winfo_toplevel(), lambda: V.estornar(r["id"])):
                self._mudou("Recebimento estornado")


class AbaVendedores(Aba):
    COLUNAS = (("nome", "Vendedor", 220, "w"), ("orcamentos", "Orçamentos", 100, "center"), ("conversao_texto", "Aprovados", 100, "center"), ("vendas", "Vendas", 80, "center"),
               ("valor_texto", "Vendido", 130, "e"), ("ticket_texto", "Média por venda", 130, "e"), ("meta_texto", "Meta", 130, "e"), ("atingido_texto", "Da meta", 90, "center"),
               ("comissao_texto", "Comissão", 120, "e"))
    OCULTAVEIS = ("ticket_texto",)
    NUMERICAS = {"conversao_texto": "conversao", "valor_texto": "valor", "ticket_texto": "ticket", "meta_texto": "meta", "atingido_texto": "atingido", "comissao_texto": "comissao"}
    CARDS = (("vendido", "Vendido", "lucro"), ("meta", "Meta", "valor"), ("conversao", "Orçamentos aprovados", "ok"), ("comissao", "Comissões", "moedas"))
    BUSCA = ("nome",)
    VAZIO = "Nenhuma venda no período."

    def montar_filtros(self):
        ttk.Label(self.barra, text="Período").pack(side="left", padx=(0, 6))
        self.v_periodo, _ = self.filtro(list(periodos()), 16, self.recarregar)

    def montar_acoes(self):
        self.bt_meta = self.botao("Definir meta e comissão", self.abrir)
        ttk.Label(self.acoes, text="Venda conta no dia da confirmação do pedido.", style="Suave.TLabel").pack(side="left", padx=8)
        self.bt_exportar = self.botao_exportar()

    def recarregar(self):
        itens = V.desempenho(*periodos()[self.v_periodo.get()])
        for r in itens:
            r["id"] = r["id"] or 0
            r.update({f"{c}_texto": C.reais(r[c]) for c in ("valor", "ticket", "meta", "comissao")}, **{f"{c}_num": None if r[c] is None else r[c] / 100 for c in ("valor", "ticket", "meta", "comissao")},
                     conversao_texto=f"{r['aprovados']} de {r['orcamentos']}" if r["orcamentos"] else "", atingido_texto="" if r["atingido"] is None else f"{r['atingido']:.0f}%")
        vendido, meta = sum(r["valor"] for r in itens), sum(r["meta"] or 0 for r in itens)
        feitos, aprovados = sum(r["orcamentos"] for r in itens), sum(r["aprovados"] for r in itens)
        self.cards["vendido"].definir(inteiro(vendido), qtd(sum(r["vendas"] for r in itens), "venda", "vendas"))
        self.cards["meta"].definir(inteiro(meta) if meta else "Não definida", f"{100 * vendido / meta:.0f}% atingido" if meta else "")
        self.cards["conversao"].definir(f"{100 * aprovados / feitos:.0f}%" if feitos else "0%", f"{aprovados} de {feitos}" if feitos else "")
        self.cards["comissao"].definir(inteiro(sum(r["comissao"] or 0 for r in itens)))
        self.carregar(itens)

    def cor(self, r):
        return "bom" if r["atingido"] is not None and r["atingido"] >= 100 else ""

    def exportacao(self):
        return (("nome", "Vendedor", 30), ("orcamentos", "Orçamentos", 12), ("aprovados", "Aprovados", 12), ("vendas", "Vendas", 10), ("valor_num", "Vendido (R$)", 16),
                ("ticket_num", "Média por venda (R$)", 20), ("meta_num", "Meta (R$)", 16), ("atingido_texto", "Da meta", 10), ("comissao_num", "Comissão (R$)", 16)), "vendedores"

    def _estado(self):
        r = self.atual()
        self._ligar((self.bt_meta, r and r["id"] and acesso.pode("valores.custo")), (self.bt_exportar, self.visiveis))

    def opcoes(self, r):
        return [("Definir meta e comissão…", self.abrir, r["id"] and acesso.pode("valores.custo"))]

    def abrir(self):
        r = self.atual()
        if r and r["id"] and acesso.pode("valores.custo") and self._janela(JanelaMeta, r).mudou:
            self._mudou("Meta e comissão salvas")


class TelaVendas(ttk.Frame):
    def __init__(self, pai, app):
        super().__init__(pai)
        self.app = app
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        topo = ttk.Frame(self)
        topo.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        cabecalho(topo, "Vendas", "Do orçamento ao recebimento.").pack(side="left")
        self.bt_novo = UI.botao(ttk.Button(topo, text="Novo orçamento", style="Accent.TButton", command=self.novo), "novo", E.BRANCO)
        self.bt_novo.pack(side="right")
        self.nb = ttk.Notebook(self)
        self.nb.grid(row=1, column=0, sticky="nsew")
        self.pedidos, self.recebimentos, self.vendedores = (classe(self.nb, app) for classe in (AbaPedidos, AbaRecebimentos, AbaVendedores))
        for aba, titulo in ((self.pedidos, "Pedidos"), (self.recebimentos, "Recebimentos"), (self.vendedores, "Vendedores")):
            self.nb.add(aba, text=titulo)

    def ao_mostrar(self):
        self.bt_novo.state(["!disabled" if acesso.pode("pedidos.criar") else "disabled"])
        for aba in (self.pedidos, self.recebimentos, self.vendedores):
            aba.recarregar()
        self.app.internet.conferir()

    def criar(self, dados):
        """Abre um orçamento novo já com estes dados."""
        if acesso.pode("pedidos.criar"):
            self.nb.select(self.pedidos)
            self.pedidos.editar(dados)

    def novo(self, cliente_id=None):
        self.criar(V.novo(cliente_id))

    def abrir(self, pedido_id):
        if protegido(self.winfo_toplevel(), lambda: V.obter(pedido_id)):
            self.nb.select(self.pedidos)
            self.pedidos.editar(V.obter(pedido_id))
