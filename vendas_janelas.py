"""Janelas de Vendas: pedido com itens e parcelas, escolha de cliente, recebimento, cancelamento e metas."""
import os
import tempfile
import tkinter as tk
from datetime import date
from tkinter import ttk

import acesso
import catalogo_dados as C
import clientes_dados
import estilo as E
import ui_icons as UI
import vendas_dados as V
import whatsapp_dados
from busca import simplificar
from campanhas import Janela, qtd
from componentes import CampoFiltro, data_br, secao
from disparos import LIMITE_LEGENDA
from funil_dados import ler_data, ler_valor, mostrar_data
from funil_janelas import JanelaFunil, protegido
from whatsapp_api import ErroEvolution, formatar_numero


def data_ou_vazio(texto: str) -> str:
    return ler_data(texto) if texto.strip() else ""


def frase_totais(t: dict) -> tuple:
    """(texto, cor) do custo e da margem."""
    if not t["bruto"]:
        return "", E.TEXTO_SUAVE
    if t["lucro"] is None:
        return f"Margem não calculada: {qtd(t['sem_custo'], 'item sem custo', 'itens sem custo')}.", E.TEXTO_SUAVE
    if t["lucro"] < 0:
        return f"Prejuízo de {C.reais(-t['lucro'])}: a venda está abaixo do custo.", E.NEGATIVO
    pct = "" if t["margem"] is None else f"Margem de {t['margem']:.1f}%: ".replace(".", ",")
    return pct + C.reais(t["lucro"]), E.POSITIVO


class EscolherCliente(Janela):
    """cliente_id traz o escolhido."""

    COLUNAS = (("nome", "Nome ou razão social", 300, "w"), ("documento_formatado", "CPF/CNPJ", 160, "center"), ("nome_fantasia", "Nome fantasia", 190, "w"),
               ("cidade_uf", "Cidade", 150, "w"))

    def __init__(self, pai, app):
        super().__init__(pai, "Escolher cliente", "Escolher")
        self.app, self.cliente_id = app, None
        topo = ttk.Frame(self.corpo)
        topo.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        self.v_texto = tk.StringVar(self)
        en = CampoFiltro(topo, self.v_texto, "Procurar por nome, documento ou cidade", 46)
        en.pack(side="left")
        UI.botao(ttk.Button(topo, text="Novo cliente", command=self.novo), "novo", E.TEXTO).pack(side="right")
        q, self.tv = E.tabela_com_rolagem(self.corpo, self.COLUNAS, 11, selectmode="browse")
        q.grid(row=1, column=0, columnspan=2, sticky="nsew")
        self.corpo.rowconfigure(1, weight=1)
        self.tv.bind("<<TreeviewSelect>>", lambda e: self.bt.state(["!disabled" if self.tv.selection() else "disabled"]))
        self.tv.bind("<Double-1>", lambda e: self.confirmar() if self.tv.identify_region(e.x, e.y) == "cell" else None)
        en.bind("<Down>", lambda e: self.tv.focus_set())
        self.v_texto.trace_add("write", lambda *_: self._mostrar())
        self._carregar()
        self.abrir(en)

    def _carregar(self):
        self.itens = [c for c in clientes_dados.listar() if c["ativo"]]
        for c in self.itens:
            c["_busca"] = simplificar(" ".join((c["nome"], c["nome_fantasia"], c["contato"], c["cidade_uf"], c["documento"], c["documento_formatado"])))
        self._mostrar()

    def _mostrar(self):
        termos = simplificar(self.v_texto.get()).split()
        self.tv.delete(*self.tv.get_children())
        for n, c in enumerate(c for c in self.itens if all(t in c["_busca"] for t in termos)):
            self.tv.insert("", "end", iid=str(c["id"]), values=[c[k] for k, *_ in self.COLUNAS], tags=("impar" if n % 2 else "par",))
        primeiros = self.tv.get_children()[:1]
        self.tv.selection_set(primeiros)
        self.tv.focus(*primeiros)
        self.bt.state(["!disabled" if primeiros else "disabled"])

    def novo(self):
        from clientes import cadastrar
        novo = cadastrar(self, self.app)
        if self.winfo_exists():
            self.grab_set()
            if novo:
                self.cliente_id = novo
                self.destroy()

    def confirmar(self):
        if self.tv.selection():
            self.cliente_id = int(self.tv.selection()[0])
            self.destroy()


class JanelaItem(Janela):
    """Inclui itens, um ou vários em seguida, ou edita um. ao_salvar recebe o item pronto."""

    COLUNAS = (("tipo_nome", "Para", 80, "center"), ("codigo", "Código", 80, "center"), ("descricao", "Produto ou serviço", 310, "w"),
               ("categoria", "Categoria", 130, "w"), ("preco_texto", "Preço", 130, "e"), ("estoque_texto", "Estoque", 75, "e"))

    def __init__(self, pai, ao_salvar, item=None):
        super().__init__(pai, "Editar item" if item else "Adicionar item", "Salvar item" if item else "Adicionar")
        self.ao_salvar, self.item, self.origem = ao_salvar, item, dict(item or {})
        self.corpo.columnconfigure(0, weight=1)
        self.bind("<Return>", lambda e: None if isinstance(e.widget, tk.Text) else self.bt.invoke())
        if not item:
            ttk.Button(self.bt.master, text="Adicionar e continuar", command=lambda: self.confirmar(True)).pack(side="right", after=self.bt, padx=(0, 6))
            self._montar_catalogo()
        self._montar_campos()
        self.abrir(self.w["quantidade"] if item else self.en_filtro)

    def _montar_catalogo(self):
        self.catalogo = V.catalogo()
        for n, c in enumerate(self.catalogo):
            c.update(tipo_nome=V.TIPOS[c["tipo"]], _busca=simplificar(f"{c['descricao']} {c['codigo']} {c['categoria']} {V.TIPOS[c['tipo']]}"),
                     preco_texto=C.reais(c["preco"]) + (f" / {c['periodo'].lower()}" if c["periodo"] and c["preco"] is not None else ""))
        self.v_filtro = tk.StringVar(self)
        self.en_filtro = CampoFiltro(self.corpo, self.v_filtro, "Procurar no cadastro de produtos e serviços", 46)
        self.en_filtro.grid(row=0, column=0, sticky="w", pady=(0, 6))
        q, self.tv = E.tabela_com_rolagem(self.corpo, self.COLUNAS, 7, selectmode="browse")
        q.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=(0, 10))
        self.corpo.rowconfigure(1, weight=1)
        self.v_filtro.trace_add("write", lambda *_: self._filtrar())
        self.tv.bind("<<TreeviewSelect>>", lambda e: self._escolheu())
        self.en_filtro.bind("<Down>", lambda e: self._descer())
        self._filtrar()

    def _filtrar(self):
        termos = simplificar(self.v_filtro.get()).split()
        self.tv.delete(*self.tv.get_children())
        for n, c in enumerate(self.catalogo):
            if all(t in c["_busca"] for t in termos):
                self.tv.insert("", "end", iid=str(n), values=[c[k] for k, *_ in self.COLUNAS], tags=("impar" if len(self.tv.get_children()) % 2 else "par",))

    def _descer(self):
        for iid in self.tv.get_children()[:1]:
            self.tv.focus_set()
            self.tv.focus(iid)
            self.tv.selection_set(iid)

    def _escolheu(self):
        if self.tv.selection():
            self.origem = dict(self.catalogo[int(self.tv.selection()[0])])
            self._preencher({**self.origem, "quantidade": 1000, "periodos": 1})

    def _montar_campos(self):
        c, f = secao(self.corpo, "Item")
        c.grid(row=2, column=0, columnspan=2, sticky="nsew")
        f.columnconfigure((1, 3, 5), weight=1, uniform="campo")
        self.v = {k: tk.StringVar(self) for k in ("tipo", "descricao", "quantidade", "unidade", "preco", "desconto", "periodos", "periodo")}
        self.w, self._so_locacao = {}, []

        def por(linha, coluna, rotulo, chave, w, span=1):
            lb = ttk.Label(f, text=rotulo)
            lb.grid(row=linha, column=coluna, sticky="w", padx=(0 if coluna == 0 else 12, 8), pady=3)
            w.grid(row=linha, column=coluna + 1, columnspan=span, sticky="ew", pady=3)
            self.w[chave] = w
            return lb, w
        por(0, 0, "Descrição", "descricao", ttk.Entry(f, textvariable=self.v["descricao"], width=16), 3)
        por(0, 4, "Tipo", "tipo", ttk.Combobox(f, textvariable=self.v["tipo"], values=list(V.TIPOS.values()), state="readonly", width=14))
        por(1, 0, "Quantidade", "quantidade", ttk.Entry(f, textvariable=self.v["quantidade"], width=14))
        por(1, 2, "Unidade", "unidade", ttk.Combobox(f, textvariable=self.v["unidade"], values=list(dict.fromkeys((*C.UNIDADES, *C.COBRANCAS))), width=14))
        por(1, 4, "Preço (R$)", "preco", ttk.Entry(f, textvariable=self.v["preco"], width=14))
        por(2, 0, "Desconto", "desconto", ttk.Entry(f, textvariable=self.v["desconto"], width=14))
        self._so_locacao += por(2, 2, "Períodos", "periodos", ttk.Entry(f, textvariable=self.v["periodos"], width=14))
        self._so_locacao += por(2, 4, "Cobrado por", "periodo", ttk.Combobox(f, textvariable=self.v["periodo"], values=C.PERIODOS, width=14))
        ttk.Label(f, text="Detalhe").grid(row=3, column=0, sticky="nw", pady=6)
        self.tx = E.area_texto(f, width=30, height=2, pady=4)
        self.tx.bind("<Tab>", lambda e: (e.widget.tk_focusNext().focus_set(), "break")[1])
        self.tx.grid(row=3, column=1, columnspan=5, sticky="ew", pady=3)
        ttk.Label(f, text="Desconto em reais (50,00) ou em porcentagem (5%).", style="Suave.TLabel").grid(row=4, column=0, columnspan=4, sticky="w", pady=(4, 0))
        self.lb_total = ttk.Label(f, font=E.F_NEGRITO, anchor="e")
        self.lb_total.grid(row=4, column=4, columnspan=2, sticky="e", pady=(4, 0))
        self._preencher(self.item or {"tipo": V.PRODUTO, "quantidade": 1000, "periodos": 1, "unidade": C.UNIDADES[0]})
        self.v["tipo"].trace_add("write", lambda *_: self._mudou_tipo())
        for v in self.v.values():
            v.trace_add("write", lambda *_: self._somar())
        self._mudou_tipo()
        self._somar()

    def _preencher(self, d):
        for c in ("descricao", "unidade", "periodo"):
            self.v[c].set(d.get(c) or "")
        self.v["quantidade"].set(C.quantidade(d["quantidade"]))
        self.v["periodos"].set(d["periodos"])
        self.v["preco"].set(C.moeda(d.get("preco")))
        self.v["desconto"].set(V.mostrar_desconto({"desconto": 0, "desconto_pct": None, **d}))
        self.v["tipo"].set(V.TIPOS[d["tipo"]])
        self.tx.delete("1.0", "end")
        self.tx.insert("1.0", d.get("detalhe") or "")

    def _tipo(self):
        return next(k for k, nome in V.TIPOS.items() if nome == self.v["tipo"].get())

    def _mudou_tipo(self):
        for w in self._so_locacao:
            (w.grid if self._tipo() == V.LOCACAO else w.grid_remove)()

    def _ler(self) -> dict:
        tipo, d = self._tipo(), {k: v.get() for k, v in self.v.items()}
        igual = tipo == self.origem.get("tipo")
        ligado = igual or {tipo, self.origem.get("tipo")} == {V.PRODUTO, V.LOCACAO}         # o mesmo produto, vendido ou alugado
        return V.montar_item({**d, "tipo": tipo, "detalhe": self.tx.get("1.0", "end"), "custo": self.origem.get("custo") if igual else None,
                              **{c: self.origem.get(c) if ligado else None for c in ("produto_id", "servico_id", "codigo")}})

    def _somar(self):
        try:
            texto = f"Total do item: {C.reais(self._ler()['total'])}"
        except ValueError:
            texto = "Total do item:"
        self.lb_total.configure(text=texto)

    def confirmar(self, continuar=False):
        def gravar():
            self.ao_salvar(self._ler())
        if not protegido(self, gravar):
            return
        if not continuar:
            return self.destroy()
        self.origem = {}
        self.tv.selection_set(())
        self.v_filtro.set("")
        self._preencher({"tipo": V.PRODUTO, "quantidade": 1000, "periodos": 1, "unidade": C.UNIDADES[0]})
        self.en_filtro.focus_set()


class JanelaParcela(JanelaFunil):
    """Muda uma parcela aberta. parcelas traz a lista nova."""

    def __init__(self, pai, parcelas, n):
        super().__init__(pai, f"Parcela {n + 1}", "Alterar", detalhe="A diferença de valor passa para as outras parcelas em aberto.")
        self.parcelas, self.n, p = parcelas, n, parcelas[n]
        self.entrada("vencimento", "Vencimento", mostrar_data(p["vencimento"]))
        self.entrada("valor", "Valor (R$)", C.moeda(p["valor"]))
        self.entrada("forma", "Forma de pagamento", p["forma"], V.FORMAS, livre=True)
        self.abrir(self.w["vencimento"])

    def gravar(self):
        self.parcelas = V.mudar_parcela(self.parcelas, self.n, ler_data(self.ler("vencimento")), ler_valor(self.ler("valor")), self.ler("forma"))


class JanelaReceber(JanelaFunil):
    def __init__(self, pai, parcela, cliente, pedido):
        super().__init__(pai, "Registrar recebimento", "Registrar", cliente, f"Pedido {pedido}, parcela {parcela['numero']}: {C.reais(parcela['valor'])}, "
                                                                              f"com vencimento em {mostrar_data(parcela['vencimento'])}.")
        self.parcela = parcela
        self.entrada("data", "Recebido em", mostrar_data(date.today().isoformat()))
        self.entrada("forma", "Forma de pagamento", parcela["forma"], V.FORMAS, livre=True)
        self.abrir(self.w["data"] if parcela["forma"] else self.w["forma"])

    def gravar(self):
        V.receber(self.parcela["id"], ler_data(self.ler("data")), self.ler("forma"))


class JanelaEnviar(JanelaFunil):
    """O PDF do pedido por WhatsApp: a pessoa confere o número e o texto, e o clique em Enviar é a confirmação."""

    def __init__(self, pai, p):
        super().__init__(pai, "Enviar por WhatsApp", "Enviar", p["cliente"], f"{p['situacao_nome']} {p['numero']}, {p['total_reais']}")
        import pedido_pdf
        self.p, self.enviando, self.arquivo = p, False, pedido_pdf.nome_arquivo(p)
        enviadas = [m for m in whatsapp_dados.do_pedido(p["id"]) if m["status"] == "enviada"]
        if enviadas:
            self.texto(f"Já enviado em {data_br(enviadas[0]['enviada_em'])} para {formatar_numero(enviadas[0]['numero'])}.").configure(foreground=E.AMBAR)
        fones = [f for f in dict.fromkeys(clientes_dados.obter(p["cliente_id"])[c] for c in ("celular", "telefone")) if f]
        self.entrada("numero", "WhatsApp do cliente", fones[0] if fones else "", fones, livre=True)
        self.area("texto", "Mensagem", 7).insert("1.0", pedido_pdf.mensagem(p))
        anexo = ttk.Frame(self.corpo)
        self.campo(self._linha, "Anexo", anexo)
        self._linha += 1
        self.bt_ver = ttk.Button(anexo, text="Ver PDF", command=self.ver)
        self.bt_ver.pack(side="right")
        ttk.Label(anexo, text=self.arquivo if len(self.arquivo) < 46 else self.arquivo[:42] + "….pdf").pack(side="left")
        self.lb = self.texto("")
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.abrir(self.w["texto"] if fones else self.w["numero"])

    def destroy(self):
        if not self.enviando:               # fechar no meio deixaria a mensagem sem resultado
            super().destroy()

    def ver(self):
        import pedido_pdf
        destino = os.path.join(tempfile.gettempdir(), self.arquivo)
        try:
            pedido_pdf.gerar(self.p, destino)
            E.abrir_no_sistema(destino)
        except OSError as exc:
            E.erro(self, f"Não foi possível abrir o PDF. Se ele já estiver aberto, feche-o.\n\n{exc}", self.title())

    def confirmar(self):
        import whatsapp
        texto = self.ler("texto")
        if len(texto) > LIMITE_LEGENDA:
            return E.erro(self, f"A mensagem passa de {LIMITE_LEGENDA} caracteres.", self.title())
        try:
            m = whatsapp_dados.registrar_envio(self.ler("numero"), texto, pedido_id=self.p["id"], documento=self.arquivo)
        except ErroEvolution as exc:
            return E.erro(self, str(exc), self.title())
        self.enviando = True
        self.bt.state(["disabled"])
        self.lb.configure(text="Enviando…")
        whatsapp.enviar(self, m, self._fim)

    def _fim(self, erro):
        self.enviando = False
        if erro:
            self.bt.state(["!disabled"])
            self.lb.configure(text="")
            return E.erro(self, erro, "Pedido não enviado")
        self.mudou = True
        self.destroy()


class JanelaCancelar(JanelaFunil):
    MOTIVOS = ("Cliente desistiu", "Preço", "Prazo", "Concorrente", "Sem resposta", "Lançado por engano")

    def __init__(self, pai, p):
        super().__init__(pai, "Cancelar pedido", "Cancelar pedido", p["cliente"], f"{p['situacao_nome']} {p['numero']}, {p['total_reais']}. O histórico fica guardado"
                                                                                  + (" e o estoque é devolvido." if p["situacao"] != V.ORCAMENTO else "."))
        self.p = p
        self.entrada("motivo", "Motivo", "", self.MOTIVOS, livre=True)
        self.abrir(self.w["motivo"])

    def gravar(self):
        V.cancelar(self.p["id"], self.ler("motivo"))


class JanelaMeta(JanelaFunil):
    def __init__(self, pai, vendedor):
        super().__init__(pai, "Meta e comissão", "Salvar", vendedor["nome"], "Em branco: não definida. A comissão é sobre os itens, sem frete nem outras despesas.")
        self.vendedor, m = vendedor, V.meta(vendedor["id"])
        self.entrada("meta", "Meta mensal (R$)", C.moeda(m["meta"]))
        self.entrada("comissao", "Comissão (%)", V.mostrar_pct(m["comissao"]).rstrip("%"))
        self.abrir(self.w["meta"])

    def gravar(self):
        V.definir_meta(self.vendedor["id"], self.ler("meta"), self.ler("comissao"))


# ------------------------------------------------------------ pedido
class JanelaPedido(Janela):
    """Cria ou edita um pedido. Concluído, cancelado ou sem permissão de criar: só leitura. salvo_id traz o id depois de gravar."""

    ITENS = (("tipo", "Tipo", 75, "center"), ("descricao", "Descrição", 300, "w"), ("quantidade", "Qtd.", 65, "e"), ("unidade", "Unidade", 95, "center"),
             ("periodos", "Períodos", 100, "center"), ("preco", "Preço", 110, "e"), ("desconto", "Desconto", 85, "e"), ("total", "Total", 115, "e"))
    PARCELAS = (("numero", "Parcela", 80, "center"), ("vencimento", "Vencimento", 120, "center"), ("valor", "Valor", 130, "e"), ("forma", "Forma", 200, "w"),
                ("estado", "Situação", 190, "center"))
    EVENTOS = (("quando", "Quando", 140, "center"), ("titulo", "O que aconteceu", 260, "w"), ("texto", "Detalhe", 380, "w"), ("usuario", "Por", 130, "w"))

    def __init__(self, pai, app, pedido):
        self.pode_editar = pedido["situacao"] in V.EDITAVEIS and acesso.pode("pedidos.criar" if pedido["situacao"] == V.ORCAMENTO else "pedidos.confirmar")
        nome = "Novo orçamento" if not pedido.get("id") else f"{V.SITUACOES[pedido['situacao']] if pedido['situacao'] == V.ORCAMENTO else 'Pedido'} {pedido['numero']}"
        super().__init__(pai, nome, "Salvar")
        self.app, self.p, self.salvo_id = app, pedido, None
        self.itens, self.parcelas = [dict(i) for i in pedido["itens"]], [dict(x) for x in pedido["parcelas"]]
        self.bind("<Return>", lambda e: None if isinstance(e.widget, (tk.Text, ttk.Treeview)) else self._enter(e))
        self.v = {c: tk.StringVar(self, mostrar_data(pedido[c])) for c in V.DATAS}
        self.v.update({c: tk.StringVar(self, pedido[c]) for c in V.TEXTOS}, desconto=tk.StringVar(self, V.mostrar_desconto(pedido)),
                      frete=tk.StringVar(self, C.moeda(pedido["frete"] or None)), outras=tk.StringVar(self, C.moeda(pedido["outras"] or None)))
        self.corpo.columnconfigure((0, 1), weight=1, uniform="lado")
        self.corpo.rowconfigure(1, weight=1)
        self._montar_cliente()
        self._montar_dados()
        self.nb = ttk.Notebook(self.corpo)
        self.nb.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=(2, 8))
        self._abas = {}
        self._montar_itens(self._aba("itens", "Itens"))
        self._montar_pagamento(self._aba("pagamento", "Pagamento"))
        self._montar_entrega(self._aba("entrega", "Entrega e observações"))
        if pedido.get("id"):
            self._montar_historico(self._aba("historico", "Histórico"))
        self._montar_totais()
        for c in ("desconto", "frete", "outras"):
            self.v[c].trace_add("write", lambda *_: self._somar())
        self._mostrar_itens()
        self._mostrar_cliente()
        self.bt_cancelar = next(b for b in self.bt.master.winfo_children() if b is not self.bt)
        if not self.pode_editar:
            self._so_leitura(self.corpo)
            self.bt.configure(text="Fechar", command=self.destroy)
            self.bt_cancelar.pack_forget()
        self.abrir(self.bt_cliente if not pedido["cliente_id"] else self.tv_itens)
        self._inicial = self._digitado()
        self.protocol("WM_DELETE_WINDOW", self.fechar)
        self.bind("<Escape>", lambda e: self.fechar())
        self.bt_cancelar.configure(command=self.fechar)

    def _digitado(self):
        """Tudo que a janela tem, para saber se algo mudou."""
        return ({c: v.get() for c, v in self.v.items()}, {c: w.get("1.0", "end") for c, w in self.tx.items()}, self.cliente_id, self.cb_vendedor.get(),
                [dict(i) for i in self.itens], [dict(x) for x in self.parcelas])

    def fechar(self):
        if not self.pode_editar or self._digitado() == self._inicial or E.confirmar(self, self.title(), "Fechar sem salvar o que foi mudado?"):
            self.destroy()

    def _enter(self, ev):
        """Enter em um botão aciona o botão; nos campos, salva."""
        (ev.widget if isinstance(ev.widget, ttk.Button) else self.bt).invoke()

    def _so_leitura(self, w):
        for f in w.winfo_children():
            if isinstance(f, (ttk.Entry, ttk.Button, ttk.Combobox, ttk.Spinbox)):
                f.state(["disabled"])
            elif isinstance(f, tk.Text):
                f.configure(state="disabled")
            self._so_leitura(f)

    def _aba(self, chave, titulo):
        f = self._abas[chave] = ttk.Frame(self.nb, padding=(0, 9, 0, 0))
        self.nb.add(f, text=titulo)
        return f

    # ------------------------------------------------------------ montagem
    def _montar_cliente(self):
        c, f = secao(self.corpo, "Cliente")
        c.grid(row=0, column=0, sticky="nsew", pady=(0, 6))
        f.columnconfigure(0, weight=1)
        self.lb_cliente = tk.Label(f, bg=E.BRANCO, fg=E.TEXTO, font=E.F_NEGRITO, anchor="w", width=1)
        self.lb_cliente.grid(row=0, column=0, sticky="ew")
        self.lb_cliente2 = tk.Label(f, bg=E.BRANCO, fg=E.TEXTO_SUAVE, font=E.F_NORMAL, anchor="w", width=1)
        self.lb_cliente2.grid(row=1, column=0, columnspan=2, sticky="ew")
        self.bt_cliente = ttk.Button(f, text="Escolher cliente", command=self.escolher_cliente)
        self.bt_cliente.grid(row=0, column=1, padx=(10, 0))
        self.cliente_id = self.p["cliente_id"]
        q = ttk.Frame(f)
        q.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(5, 0))
        q.columnconfigure(1, weight=1)
        ttk.Label(q, text="Referência").grid(row=0, column=0, padx=(0, 8))
        ttk.Entry(q, textvariable=self.v["referencia"], width=20).grid(row=0, column=1, sticky="ew")

    def _montar_dados(self):
        nome = self.p.get("situacao_nome") or V.SITUACOES[self.p["situacao"]]
        c, f = secao(self.corpo, nome if self.p.get("id") else "Orçamento novo")
        c.grid(row=0, column=1, sticky="nsew", padx=(12, 0), pady=(0, 6))
        f.columnconfigure((1, 3), weight=1)
        for n, (chave, rotulo) in enumerate((("data", "Data"), ("validade", "Válido até"))):
            ttk.Label(f, text=rotulo).grid(row=0, column=2 * n, sticky="w", padx=(12 * n, 8), pady=3)
            ttk.Entry(f, textvariable=self.v[chave], width=14).grid(row=0, column=2 * n + 1, sticky="ew", pady=3)
        ttk.Label(f, text="Vendedor").grid(row=1, column=0, sticky="w", padx=(0, 8), pady=3)
        self.vendedores = {u["nome"]: u["id"] for u in V.vendedores()}
        atual = next((n for n, i in self.vendedores.items() if i == self.p["vendedor_id"]), self.p.get("vendedor") or "")
        if atual:
            self.vendedores.setdefault(atual, self.p["vendedor_id"])            # inativo, mas foi quem vendeu
        self.cb_vendedor = ttk.Combobox(f, values=list(self.vendedores), state="readonly" if self.vendedores else "disabled", width=14)
        self.cb_vendedor.set(atual)
        self.cb_vendedor.grid(row=1, column=1, columnspan=3, sticky="ew", pady=3)

    def _botoes(self, pai, linha, botoes):
        f = ttk.Frame(pai)
        f.grid(row=linha, column=0, sticky="ew", pady=(6, 0))
        r = []
        for texto, acao, estilo in botoes:
            r.append(ttk.Button(f, text=texto, command=acao, style=estilo))
            r[-1].pack(side="left", padx=(0, 4))
        return r

    def _montar_itens(self, f):
        f.columnconfigure(0, weight=1)
        f.rowconfigure(0, weight=1)
        q, self.tv_itens = E.tabela_com_rolagem(f, self.ITENS, 7, ("unidade",), selectmode="browse")
        q.grid(row=0, column=0, sticky="nsew")
        self.lb_vazio = tk.Label(self.tv_itens, text="Clique em Adicionar item para começar.", bg=E.BRANCO, fg=E.TEXTO_SUAVE, font=E.F_NORMAL)
        _, *self.bts_item = self._botoes(f, 1, (("Adicionar item", self.adicionar_item, "Contorno.TButton"), ("Editar", self.editar_item, "TButton"),
                                                ("Subir", lambda: self.mover_item(-1), "TButton"), ("Descer", lambda: self.mover_item(1), "TButton"),
                                                ("Remover", self.remover_item, "Perigo.TButton")))
        self.tv_itens.bind("<<TreeviewSelect>>", lambda e: self._estado())
        self.tv_itens.bind("<Double-1>", lambda e: self.editar_item() if self.tv_itens.identify_region(e.x, e.y) == "cell" else None)
        self.tv_itens.bind("<Return>", lambda e: self.editar_item())
        self.tv_itens.bind("<Delete>", lambda e: self.remover_item())

    def _montar_pagamento(self, f):
        f.columnconfigure(0, weight=1)
        f.rowconfigure(1, weight=1)
        q = ttk.Frame(f)
        q.grid(row=0, column=0, sticky="w", pady=(0, 8))
        abertas = [x for x in self.parcelas if not x["recebida_em"]]
        self.g = {c: tk.StringVar(self, v) for c, v in (("forma", abertas[0]["forma"] if abertas else ""), ("entrada", ""), ("vezes", str(len(abertas) or 1)),
                                                        ("primeiro", mostrar_data(abertas[0]["vencimento"] if abertas else date.today().isoformat())),
                                                        ("intervalo", V.MENSAL))}
        for n, (chave, rotulo, w) in enumerate((
                ("forma", "Forma", ttk.Combobox(q, textvariable=self.g["forma"], values=V.FORMAS, width=17)),
                ("entrada", "Entrada (R$)", ttk.Entry(q, textvariable=self.g["entrada"], width=11)),
                ("vezes", "Parcelas", ttk.Spinbox(q, textvariable=self.g["vezes"], from_=1, to=V.MAX_PARCELAS, width=5)),
                ("primeiro", "1º vencimento", ttk.Entry(q, textvariable=self.g["primeiro"], width=12)),
                ("intervalo", "Intervalo", ttk.Combobox(q, textvariable=self.g["intervalo"], values=list(V.INTERVALOS), state="readonly", width=14)))):
            ttk.Label(q, text=rotulo, style="Suave.TLabel").grid(row=0, column=n, sticky="w", padx=(0, 8))
            w.grid(row=1, column=n, sticky="ew", padx=(0, 8))
        ttk.Button(q, text="Gerar parcelas", style="Contorno.TButton", command=self.gerar).grid(row=1, column=5)
        t, self.tv_parcelas = E.tabela_com_rolagem(f, self.PARCELAS, 5, selectmode="browse")
        t.grid(row=1, column=0, sticky="nsew")
        self.bt_parcela, = self._botoes(f, 2, (("Alterar parcela", self.mudar_parcela, "TButton"),))
        self.lb_parcelas = ttk.Label(self.bt_parcela.master, style="Suave.TLabel")
        self.lb_parcelas.pack(side="left", padx=8)
        self.tv_parcelas.bind("<<TreeviewSelect>>", lambda e: self._estado())
        self.tv_parcelas.bind("<Double-1>", lambda e: self.mudar_parcela() if self.tv_parcelas.identify_region(e.x, e.y) == "cell" else None)

    def _montar_entrega(self, f):
        f.columnconfigure((0, 1), weight=1, uniform="lado")
        f.rowconfigure(1, weight=1)
        q = ttk.Frame(f)
        q.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 6))
        q.columnconfigure(5, weight=1)
        for n, (chave, rotulo, largura) in enumerate((("entrega", "Entrega ou início", 12), ("devolucao", "Devolução ou fim", 12), ("local_entrega", "Local", 30))):
            ttk.Label(q, text=rotulo).grid(row=0, column=2 * n, sticky="w", padx=(12 if n else 0, 8), pady=3)
            ttk.Entry(q, textvariable=self.v[chave], width=largura).grid(row=0, column=2 * n + 1, sticky="ew", pady=3)
        ttk.Button(q, text="Endereço do cliente", command=self.usar_endereco).grid(row=0, column=6, padx=(6, 0))
        self.tx = {}
        for n, (chave, titulo) in enumerate((("condicoes", "Condições e observações (saem no PDF)"), ("interna", "Anotação interna (não sai no PDF)"))):
            c, miolo = secao(f, titulo)
            c.grid(row=1, column=n, sticky="nsew", padx=(12 * n, 0))
            w = self.tx[chave] = E.area_texto(miolo, width=30, height=5)
            w.insert("1.0", self.p[chave])
            w.bind("<Tab>", lambda e: (e.widget.tk_focusNext().focus_set(), "break")[1])
            w.pack(fill="both", expand=True)

    def _montar_historico(self, f):
        f.columnconfigure(0, weight=1)
        f.rowconfigure(0, weight=1)
        q, tv = E.tabela_com_rolagem(f, self.EVENTOS, 8, selectmode="browse")
        q.grid(row=0, column=0, sticky="nsew")
        for n, e in enumerate(self.p["eventos"]):
            tv.insert("", "end", tags=("impar" if n % 2 else "par",), values=(data_br(e["criado_em"]), e["titulo"], " ".join(e["texto"].split()), e["usuario"]))

    def _montar_totais(self):
        c = E.cartao(self.corpo)
        c.grid(row=2, column=0, columnspan=2, sticky="ew")
        f = tk.Frame(c, bg=E.BRANCO, padx=12, pady=7)
        f.pack(fill="x")
        f.columnconfigure(4, weight=1)

        def coluna(n, rotulo, w):
            tk.Label(f, text=rotulo, bg=E.BRANCO, fg=E.TEXTO_SUAVE, font=E.F_PEQUENA).grid(row=0, column=n, sticky="w", padx=(0, 14))
            w.grid(row=1, column=n, sticky="w", padx=(0, 14))
            return w
        self.lb_itens = coluna(0, "Itens", tk.Label(f, bg=E.BRANCO, fg=E.TEXTO, font=E.F_NEGRITO, width=14, anchor="w"))
        for n, (chave, rotulo) in enumerate((("desconto", "Desconto (R$ ou %)"), ("frete", "Frete (R$)"), ("outras", "Outras despesas (R$)")), start=1):
            coluna(n, rotulo, ttk.Entry(f, textvariable=self.v[chave], width=13))
        self.lb_margem = tk.Label(f, bg=E.BRANCO, font=E.F_NORMAL, anchor="e", width=1)
        self.lb_margem.grid(row=1, column=4, sticky="ew", padx=(0, 16))
        tk.Label(f, text="Total", bg=E.BRANCO, fg=E.TEXTO_SUAVE, font=E.F_PEQUENA).grid(row=0, column=5, sticky="e")
        self.lb_total = tk.Label(f, bg=E.BRANCO, fg=E.TEXTO, font=E.F_NUMERO, pady=0)
        self.lb_total.grid(row=1, column=5, sticky="e")

    # ------------------------------------------------------------ o que aparece
    def _mostrar_cliente(self):
        if not self.cliente_id:
            self.lb_cliente.configure(text="Nenhum cliente escolhido")
            return self.lb_cliente2.configure(text="Escolha um cliente ou cadastre um novo.")
        c = clientes_dados.obter(self.cliente_id)
        self.lb_cliente.configure(text=c["nome"])
        self.lb_cliente2.configure(text="  ·  ".join(t for t in (c["documento_formatado"] or "Sem CPF/CNPJ", c["fone"], c["cidade_uf"]) if t))
        self.bt_cliente.configure(text="Trocar cliente")

    def _mostrar_itens(self, escolher=None):
        tv = self.tv_itens
        tv.delete(*tv.get_children())
        for n, i in enumerate(self.itens):
            periodos = f"{i['periodos']} × {i['periodo'].lower()}" if i["tipo"] == V.LOCACAO else ""
            tv.insert("", "end", iid=str(n), tags=("impar" if n % 2 else "par",), values=(
                V.TIPOS[i["tipo"]], i["descricao"], C.quantidade(i["quantidade"]), i["unidade"], periodos, C.reais(i["preco"]), V.mostrar_desconto(i), C.reais(i["total"])))
        if self.itens:
            self.lb_vazio.place_forget()
        else:
            self.lb_vazio.place(relx=0.5, rely=0.5, anchor="center")
        if escolher is not None and self.itens:
            iid = str(min(escolher, len(self.itens) - 1))
            tv.selection_set(iid)
            tv.focus(iid)
            tv.see(iid)
        self._somar()

    def _ler_totais(self) -> dict:
        desconto, pct = V.ler_desconto(self.v["desconto"].get())
        frete, outras = (ler_valor(self.v[c].get()) or 0 for c in ("frete", "outras"))
        return V.totais(self.itens, desconto, pct, frete, outras)

    def _somar(self):
        """Refaz os totais e as parcelas a cada mudança. O que estiver errado aparece no lugar da margem."""
        try:
            t = self._ler_totais()
            self.parcelas = V.ajustar_parcelas(self.parcelas, t["total"]) if self.parcelas else []
            if not self.parcelas and t["total"]:
                self.parcelas = V.gerar_parcelas(t["total"], 1, self._data_base(), forma=self.g["forma"].get())
            self._valido = True
        except ValueError as exc:
            self._valido = False
            self.lb_margem.configure(text=str(exc), fg=E.NEGATIVO)
            return self.lb_total.configure(text="")
        self.lb_itens.configure(text=C.reais(t["subtotal"]))
        self.lb_total.configure(text=C.reais(t["total"]))
        texto, cor = frase_totais(t) if acesso.pode("valores.custo") else ("", E.TEXTO)
        self.lb_margem.configure(text=texto, fg=cor)
        self._mostrar_parcelas()

    def _data_base(self):
        try:
            return ler_data(self.g["primeiro"].get())
        except ValueError:
            return date.today().isoformat()

    def _mostrar_parcelas(self):
        tv, sel, hoje = self.tv_parcelas, self.tv_parcelas.selection(), date.today().isoformat()
        tv.delete(*tv.get_children())
        for n, x in enumerate(self.parcelas):
            estado = f"Recebida em {mostrar_data(x['recebida_em'])}" if x["recebida_em"] else "Vencida" if x["vencimento"] < hoje and self.p["situacao"] in V.VENDIDOS else "Em aberto"
            tv.insert("", "end", iid=str(n), tags=("impar" if n % 2 else "par",), values=(n + 1, mostrar_data(x["vencimento"]), C.reais(x["valor"]), x["forma"], estado))
        tv.selection_set([i for i in sel if tv.exists(i)])
        recebido = sum(x["valor"] for x in self.parcelas if x["recebida_em"])
        self.lb_parcelas.configure(text=f"Já recebido: {C.reais(recebido)}. As parcelas recebidas não mudam." if recebido else "")
        self._estado()

    def _estado(self):
        i = self.tv_itens.selection()
        n = int(i[0]) if i else -1
        for b, ativo in zip(self.bts_item, (i, n > 0, 0 <= n < len(self.itens) - 1, i)):
            b.state(["!disabled" if ativo and self.pode_editar else "disabled"])
        x = self.tv_parcelas.selection()
        self.bt_parcela.state(["!disabled" if x and self.pode_editar and not self.parcelas[int(x[0])]["recebida_em"] else "disabled"])

    # ------------------------------------------------------------ ações
    def _janela(self, classe, *args):
        """Abre uma janela por cima desta e espera."""
        j = classe(self, *args)
        self.wait_window(j)
        if self.winfo_exists():
            self.grab_set()
        return j

    def escolher_cliente(self):
        j = self._janela(EscolherCliente, self.app)
        if j.cliente_id:
            self.cliente_id = j.cliente_id
            self._mostrar_cliente()

    def adicionar_item(self):
        def incluir(item):
            self.itens.append(item)
            self._mostrar_itens(len(self.itens) - 1)
        self._janela(JanelaItem, incluir)

    def _item(self):
        sel = self.tv_itens.selection()
        return int(sel[0]) if sel and self.pode_editar else None

    def editar_item(self):
        n = self._item()
        if n is not None:
            def trocar(item):
                self.itens[n] = item
                self._mostrar_itens(n)
            self._janela(JanelaItem, trocar, self.itens[n])

    def mover_item(self, passo):
        n = self._item()
        if n is not None and 0 <= n + passo < len(self.itens):
            self.itens[n], self.itens[n + passo] = self.itens[n + passo], self.itens[n]
            self._mostrar_itens(n + passo)

    def remover_item(self):
        n = self._item()
        if n is not None:
            del self.itens[n]
            self._mostrar_itens(n)

    def gerar(self):
        def fazer():
            recebidas = [x for x in self.parcelas if x["recebida_em"]]
            falta = self._ler_totais()["total"] - sum(x["valor"] for x in recebidas)
            if falta <= 0:
                raise V.ErroVenda("Inclua os itens antes de gerar as parcelas." if not recebidas else "Não há valor em aberto para parcelar.")
            vezes = self.g["vezes"].get().strip()
            self.parcelas = recebidas + V.gerar_parcelas(falta, int(vezes) if vezes.isdecimal() else 0, ler_data(self.g["primeiro"].get()), self.g["intervalo"].get(),
                                                         self.g["forma"].get().strip(), ler_valor(self.g["entrada"].get()) or 0)
            self._mostrar_parcelas()
        protegido(self, fazer)

    def mudar_parcela(self):
        sel = self.tv_parcelas.selection()
        if sel and self.pode_editar and not self.parcelas[int(sel[0])]["recebida_em"]:
            self.parcelas = self._janela(JanelaParcela, self.parcelas, int(sel[0])).parcelas
            self._mostrar_parcelas()

    def usar_endereco(self):
        if not self.cliente_id:
            return E.erro(self, "Escolha o cliente antes.", self.title())
        self.v["local_entrega"].set(clientes_dados.endereco(clientes_dados.obter(self.cliente_id)))

    # ------------------------------------------------------------ gravar
    def confirmar(self):
        def gravar():
            t = self._ler_totais()
            if not self._valido:
                raise V.ErroVenda(self.lb_margem.cget("text"))
            dados = {**self.p, **{c: data_ou_vazio(self.v[c].get()) for c in V.DATAS}, **{c: self.v[c].get() for c in V.TEXTOS},
                     **{c: w.get("1.0", "end") for c, w in self.tx.items()}, "cliente_id": self.cliente_id, "itens": self.itens, "parcelas": self.parcelas,
                     "vendedor_id": self.vendedores.get(self.cb_vendedor.get()), "desconto": t["desconto"], "desconto_pct": V.ler_desconto(self.v["desconto"].get())[1],
                     "frete": t["frete"], "outras": t["outras"]}
            falta = V.faltas(self.itens, dados["entrega"], dados["devolucao"], self.p.get("id")) if self.p["situacao"] != V.ORCAMENTO else []
            if falta and not E.confirmar(self, self.title(), "\n".join(falta) + "\n\nSalvar mesmo assim?"):
                return
            self.salvo_id = V.salvar(dados, self.p.get("id"))
        if protegido(self, gravar) and self.salvo_id:
            self.destroy()
