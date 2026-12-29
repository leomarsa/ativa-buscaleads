"""Telas Produtos e Serviços: tabela, filtros e ficha. As regras ficam em catalogo_dados.py."""
import tkinter as tk
from tkinter import filedialog, ttk

import acesso
import catalogo_dados as C
import database
import estilo as E
import exportacao
import funil_dados
import imagens
import paths
import ui_icons as UI
from busca import simplificar
from campanhas import Janela, qtd
from componentes import CampoFiltro, Card, cabecalho, restringir, secao

TODAS = "Todas as categorias"


# ------------------------------------------------------------ fichas
class Ficha(Janela):
    """Base das fichas, em duas colunas de cartões. salvo_id traz o id depois de gravar."""

    def __init__(self, pai, app, cadastro, item=None, novo=None):
        super().__init__(pai, f"Editar {cadastro.NOME}" if item else f"Novo {cadastro.NOME}", "Salvar")
        self.app, self.cadastro, self.item, self.salvo_id = app, cadastro, item, None
        self.bind("<Return>", lambda e: None if isinstance(e.widget, tk.Text) else self.bt.invoke())
        dados = dict(item or novo or {})
        self.v = {c: tk.StringVar(self, dados.get(c) or "") for c in cadastro.TEXTOS}
        self.v.update({c: tk.StringVar(self, C.moeda(dados.get(c))) for c in cadastro.VALORES})
        if not self.v["codigo"].get():
            self.v["codigo"].set(cadastro.proximo_codigo())
        self.w, self.tx, self.dados = {}, {}, dados
        self.corpo.columnconfigure((0, 1), weight=1, uniform="lado")
        self.montar()
        for c in cadastro.VALORES:
            self.w[c].bind("<FocusOut>", lambda e, c=c: self._pontuar(c))
        for c in ("custo", "preco"):
            self.v[c].trace_add("write", lambda *_: self.mostrar_margem())
        self.mostrar_margem()
        restringir("valores.custo", self.lb_margem)
        restringir("catalogo.editar", self.bt)
        self.abrir(self.w["nome"])

    def montar(self):
        raise NotImplementedError

    def quadro(self, linha, coluna, titulo, linhas=1):
        c, f = secao(self.corpo, titulo)
        c.grid(row=linha, column=coluna, rowspan=linhas, sticky="nsew", padx=(0 if coluna == 0 else 12, 0), pady=(0, 6))
        f.columnconfigure((1, 3), weight=1)
        return f

    def _rotulo(self, f, linha, coluna, texto):
        lb = ttk.Label(f, text=texto)
        lb.grid(row=linha, column=coluna, sticky="w", padx=(0 if coluna == 0 else 12, 8), pady=3)
        return lb

    def entrada(self, f, linha, coluna, rotulo, chave, span=1, largura=15) -> tuple:
        lb = self._rotulo(f, linha, coluna, rotulo)
        w = self.w[chave] = ttk.Entry(f, textvariable=self.v[chave], width=largura)
        w.grid(row=linha, column=coluna + 1, columnspan=span, sticky="ew", pady=3)
        if chave == "custo":
            restringir("valores.custo", lb, w)          # o valor gravado continua na ficha e não se perde ao salvar
        return lb, w

    def escolha(self, f, linha, coluna, rotulo, chave, opcoes, largura=13) -> tuple:
        """Lista de sugestões, que também aceita outro texto. O que já foi usado em outros cadastros entra na lista."""
        lb = self._rotulo(f, linha, coluna, rotulo)
        valores = [*opcoes, *(u for u in self.cadastro.usados(chave) if u not in opcoes)]
        w = self.w[chave] = ttk.Combobox(f, textvariable=self.v[chave], values=valores, width=largura)
        w.grid(row=linha, column=coluna + 1, sticky="ew", pady=3)
        return lb, w

    def texto(self, f, linha, chave, altura):
        w = self.tx[chave] = E.area_texto(f, width=30, height=altura)
        w.insert("1.0", self.dados.get(chave) or "")
        w.bind("<Tab>", lambda e: (e.widget.tk_focusNext().focus_set(), "break")[1])
        w.grid(row=linha, column=0, columnspan=4, sticky="nsew", pady=3)
        f.rowconfigure(linha, weight=1)

    def _pontuar(self, chave):
        try:
            self.v[chave].set(C.moeda(funil_dados.ler_valor(self.v[chave].get())))
        except ValueError:                  # a gravação explica o problema
            pass

    def mostrar_margem(self):
        try:
            m = C.margem(*(funil_dados.ler_valor(self.v[c].get()) for c in ("custo", "preco")))
        except ValueError:
            m = None
        if m is None:
            texto, cor = "Informe o custo e o preço para ver a margem.", E.TEXTO_SUAVE
        elif m[0] < 0:
            texto, cor = f"Prejuízo de {C.reais(-m[0])}: o preço está abaixo do custo.", E.NEGATIVO
        else:
            texto, cor = f"Margem de {m[1]:.1f}% sobre o preço: ".replace(".", ",") + C.reais(m[0]), E.POSITIVO
        self.lb_margem.configure(text=texto, foreground=cor)

    def digitado(self) -> dict:
        return {**{c: v.get() for c, v in self.v.items()}, **{c: t.get("1.0", "end") for c, t in self.tx.items()}}

    def confirmar(self):
        acesso.exigir("catalogo.editar")
        try:
            self.salvo_id = self.cadastro.salvar(self.digitado(), self.item and self.item["id"])
        except ValueError as exc:
            return E.erro(self, str(exc), self.title())
        self.destroy()


class FichaProduto(Ficha):
    LADO_FOTO = 104

    def montar(self):
        self.v["finalidade"].set(self.v["finalidade"].get() or C.VENDA)
        self.v["unidade"].set(self.v["unidade"].get() or C.UNIDADES[0])
        self.v["periodo_locacao"].set(self.v["periodo_locacao"].get() or C.PERIODOS[0])
        self.v.update({c: tk.StringVar(self, C.quantidade(self.dados.get(c))) for c in C.Produtos.QUANTIDADES})
        self.foto = self.dados.get("foto") or ""
        opcoes = ttk.Frame(self.corpo)
        opcoes.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 3))
        for chave, nome in C.FINALIDADES.items():
            ttk.Radiobutton(opcoes, text=nome, value=chave, variable=self.v["finalidade"]).pack(side="left", padx=(0, 18))

        f = self.quadro(1, 0, "Identificação")
        self.entrada(f, 0, 0, "Nome", "nome", 3)
        self.entrada(f, 1, 0, "Código", "codigo")
        self.escolha(f, 1, 2, "Categoria", "categoria", ())
        self.escolha(f, 2, 0, "Marca", "marca", ())
        self.entrada(f, 2, 2, "Modelo", "modelo")
        self.entrada(f, 3, 0, "Cód. de barras", "codigo_barras")
        self.entrada(f, 3, 2, "NCM", "ncm")

        f = self.quadro(1, 1, "Preços")
        self.entrada(f, 0, 0, "Custo (R$)", "custo")
        self._so_venda = self.entrada(f, 0, 2, "Venda (R$)", "preco")
        self.lb_margem = ttk.Label(f, style="Suave.TLabel", width=1)
        self.lb_margem.grid(row=1, column=0, columnspan=4, sticky="ew", pady=(2, 4))
        self._so_locacao = (*self.entrada(f, 2, 0, "Locação (R$)", "preco_locacao"), *self.escolha(f, 2, 2, "Cobrada por", "periodo_locacao", C.PERIODOS))
        self.escolha(f, 3, 0, "Unidade", "unidade", C.UNIDADES)

        f = self.quadro(2, 0, "Estoque")
        self.entrada(f, 0, 0, "Quantidade", "estoque")
        self.entrada(f, 0, 2, "Mínimo", "estoque_minimo")
        self.escolha(f, 1, 0, "Onde fica", "localizacao", ())
        self.escolha(f, 1, 2, "Fornecedor", "fornecedor", ())
        ttk.Label(f, text="Em branco: estoque não controlado.", style="Suave.TLabel").grid(row=2, column=0, columnspan=4, sticky="w")

        f = self.quadro(2, 1, "Foto e descrição", linhas=2)
        self._montar_foto(f)
        self.texto(f, 0, "descricao", 4)
        self.tx["descricao"].grid(column=1, columnspan=3, padx=(10, 0))
        self.texto(self.quadro(3, 0, "Observação interna"), 0, "observacao", 2)
        self.v["finalidade"].trace_add("write", lambda *_: self._mudou_finalidade())
        self._mudou_finalidade()

    def _montar_foto(self, f):
        lado = round(self.LADO_FOTO * UI.escala(self))
        lateral = ttk.Frame(f)
        lateral.grid(row=0, column=0, sticky="n", pady=3)
        q = tk.Frame(lateral, bg=E.LINHA_ALTERNADA, width=lado, height=lado, highlightthickness=1, highlightbackground=E.BORDA)
        q.pack()
        q.pack_propagate(False)
        self.lb_foto = tk.Label(q, bg=E.LINHA_ALTERNADA, fg=E.TEXTO_SUAVE, font=E.F_PEQUENA, cursor="hand2")
        self.lb_foto.pack(fill="both", expand=True)
        self.lb_foto.bind("<Button-1>", lambda e: self.escolher_foto())
        self.bt_foto = ttk.Button(lateral, style="Mini.TButton")
        self.bt_foto.pack(fill="x", pady=(5, 0))
        self._mostrar_foto()

    def _mostrar_foto(self):
        from PIL import Image, ImageTk
        lado, self._img = round(self.LADO_FOTO * UI.escala(self)) - 4, None
        try:
            if self.foto:
                with Image.open(imagens.caminho(self.foto)) as img:
                    img.thumbnail((lado, lado), Image.Resampling.LANCZOS)
                    self._img = ImageTk.PhotoImage(img, master=self)
        except OSError:
            pass
        self.lb_foto.configure(image=self._img or "", text="" if self._img else "Foto não\nencontrada" if self.foto else "Sem foto")
        self.bt_foto.configure(text="Retirar foto" if self.foto else "Escolher foto", command=self.retirar_foto if self.foto else self.escolher_foto)

    def escolher_foto(self):
        arquivo = filedialog.askopenfilename(parent=self, title="Escolher foto", filetypes=[("Imagens", "*.jpg *.jpeg *.png")])
        if arquivo:
            try:
                self.foto = imagens.guardar(arquivo)
            except ValueError as exc:
                return E.erro(self, str(exc), "Foto")
            self._mostrar_foto()

    def retirar_foto(self):
        self.foto = ""
        self._mostrar_foto()

    def _mudou_finalidade(self):
        """Só aparecem os preços que valem para a finalidade."""
        f = self.v["finalidade"].get()
        for widgets, vale in ((self._so_venda, f != C.LOCACAO), ((self.lb_margem,), f != C.LOCACAO and acesso.pode("valores.custo")), (self._so_locacao, f != C.VENDA)):
            for w in widgets:
                (w.grid if vale else w.grid_remove)()

    def digitado(self):
        return {**super().digitado(), "foto": self.foto}


class FichaServico(Ficha):
    def montar(self):
        self.v["cobranca"].set(self.v["cobranca"].get() or C.COBRANCAS[0])
        self.v_funil = tk.BooleanVar(self, bool(self.dados.get("no_funil", 1)))
        f = self.quadro(0, 0, "Identificação")
        self.entrada(f, 0, 0, "Nome", "nome", 3)
        self.entrada(f, 1, 0, "Código", "codigo")
        self.escolha(f, 1, 2, "Categoria", "categoria", ())
        self.entrada(f, 2, 0, "Prazo", "prazo")
        self.entrada(f, 2, 2, "Código LC 116", "item_servico")
        ttk.Checkbutton(f, text="Oferecer no Funil de vendas", variable=self.v_funil).grid(row=3, column=0, columnspan=4, sticky="w", pady=(6, 0))

        f = self.quadro(0, 1, "Preço")
        self.escolha(f, 0, 0, "Cobrança por", "cobranca", C.COBRANCAS)
        self.entrada(f, 1, 0, "Custo (R$)", "custo")
        self.entrada(f, 1, 2, "Preço (R$)", "preco")
        self.lb_margem = ttk.Label(f, style="Suave.TLabel", width=1)
        self.lb_margem.grid(row=2, column=0, columnspan=4, sticky="ew", pady=(2, 4))
        ttk.Label(f, text="Preço sob consulta? Deixe em branco.", style="Suave.TLabel").grid(row=3, column=0, columnspan=4, sticky="w", pady=(4, 0))
        for n, (chave, titulo) in enumerate((("descricao", "Descrição"), ("incluso", "O que está incluso"))):
            self.texto(self.quadro(1, n, titulo), 0, chave, 3)
        f = self.quadro(2, 0, "Observação interna")
        f.master.grid(columnspan=2)
        self.texto(f, 0, "observacao", 2)

    def digitado(self):
        return {**super().digitado(), "no_funil": self.v_funil.get()}


# ------------------------------------------------------------ telas
class TelaCadastro(ttk.Frame):
    """Cards, filtros, tabela e ações. Quem estende define os textos, as colunas e os filtros."""

    CADASTRO = FICHA = None
    TITULO = SUBTITULO = ICONE = PLURAL = VAZIO = ""
    COLUNAS, OCULTAVEIS, BUSCA = (), (), ()
    CARDS = ()                      # (chave, título, ícone, quem conta)
    FILTROS = {}

    def __init__(self, pai, app):
        super().__init__(pai)
        self.app, self.itens, self.visiveis = app, [], []
        self._ordem, self._desc = "nome", False
        if not acesso.pode("valores.custo"):
            self.COLUNAS = tuple(c for c in self.COLUNAS if c[0] not in ("custo_reais", "margem"))
        nome = self.CADASTRO.NOME
        self.columnconfigure(0, weight=1)
        self.rowconfigure(3, weight=1)
        topo = ttk.Frame(self)
        topo.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        cabecalho(topo, self.TITULO, self.SUBTITULO).pack(side="left")
        self.bt_novo = UI.botao(ttk.Button(topo, text=f"Novo {nome}", style="Accent.TButton", command=self.novo), "novo", E.BRANCO)
        self.bt_novo.pack(side="right")

        cards = ttk.Frame(self)
        cards.grid(row=1, column=0, sticky="ew", pady=(0, 6))
        self.cards = {}
        for i, (k, titulo, icone, _) in enumerate(self.CARDS):
            cards.columnconfigure(i, weight=1, uniform="card")
            self.cards[k] = Card(cards, titulo, icone)
            self.cards[k].grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 3, 0 if i == len(self.CARDS) - 1 else 3))

        barra = ttk.Frame(self)
        barra.grid(row=2, column=0, sticky="ew", pady=(0, 5))
        self.v_texto, self.v_categoria, self.v_filtro = tk.StringVar(self), tk.StringVar(self, TODAS), tk.StringVar(self, next(iter(self.FILTROS)))
        CampoFiltro(barra, self.v_texto, "Filtrar por nome, código ou categoria", 38).pack(side="left")
        self.cb_categoria = ttk.Combobox(barra, textvariable=self.v_categoria, state="readonly", width=22)
        self.cb_categoria.pack(side="left", padx=(6, 0))
        ttk.Combobox(barra, textvariable=self.v_filtro, values=list(self.FILTROS), state="readonly", width=16).pack(side="left", padx=(6, 0))
        self.lb_total = ttk.Label(barra, style="Suave.TLabel")
        self.lb_total.pack(side="left", padx=8)

        q, self.tv = E.tabela_com_rolagem(self, self.COLUNAS, 8, self.OCULTAVEIS, selectmode="browse")
        q.grid(row=3, column=0, sticky="nsew")
        for campo, *_ in self.COLUNAS:
            self.tv.heading(campo, command=lambda c=campo: self._ordenar(c))
        self.tv.tag_configure("alerta", foreground=E.NEGATIVO)
        self.tv.bind("<<TreeviewSelect>>", lambda e: self._estado())
        self.tv.bind("<Double-1>", lambda e: self.editar() if self.tv.identify_region(e.x, e.y) == "cell" else None)
        self.tv.bind("<Return>", lambda e: self.editar())
        self.tv.bind("<Button-3>", self._menu)
        self.lb_vazio = tk.Label(self.tv, bg=E.BRANCO, fg=E.TEXTO_SUAVE, font=E.F_NORMAL)

        acoes = ttk.Frame(self)
        acoes.grid(row=4, column=0, sticky="ew", pady=6)
        self.bt_editar = ttk.Button(acoes, text="Abrir cadastro", command=self.editar)
        self.bt_duplicar = ttk.Button(acoes, text="Duplicar", command=self.duplicar)
        self.bt_situacao = ttk.Button(acoes, text="Inativar", width=10, command=self.mudar_situacao)
        self.bt_excluir = ttk.Button(acoes, text="Excluir", style="Perigo.TButton", command=self.excluir)
        for b in (self.bt_editar, self.bt_duplicar, self.bt_situacao, self.bt_excluir):
            b.pack(side="left", padx=(0, 4))
        self.bt_xlsx = ttk.Button(acoes, text="Exportar Excel", command=lambda: self.exportar("xlsx"))
        self.bt_csv = ttk.Button(acoes, text="Exportar CSV", command=lambda: self.exportar("csv"))
        self.bt_xlsx.pack(side="right")
        self.bt_csv.pack(side="right", padx=4)
        restringir("dados.exportar", self.bt_xlsx, self.bt_csv)
        restringir("registros.excluir", self.bt_excluir)
        restringir("catalogo.editar", self.bt_novo, self.bt_duplicar, self.bt_situacao, self.bt_excluir)
        for v in (self.v_texto, self.v_categoria, self.v_filtro):
            v.trace_add("write", lambda *_: self._mostrar())
        self._mostrar()

    # ------------------------------------------------------------ dados
    def ao_mostrar(self):
        self.itens = self.CADASTRO.listar()
        for r in self.itens:
            r["_busca"] = simplificar(" ".join(r[c] for c in self.BUSCA))
        ativos = [r for r in self.itens if r["ativo"]]
        for k, _, _, conta in self.CARDS:
            n = sum(1 for r in ativos if conta(r))
            self.cards[k].definir(n, self.nota_card(k, n))
        categorias = [TODAS, *sorted({r["categoria"] for r in self.itens} - {""}, key=simplificar)]
        self.cb_categoria.configure(values=categorias)
        if self.v_categoria.get() not in categorias:
            self.v_categoria.set(TODAS)             # isto já mostra
        else:
            self._mostrar()

    def nota_card(self, chave, n) -> str:
        if chave == "ativos":
            inativos = len(self.itens) - n
            return qtd(inativos, "inativo", "inativos") if inativos else ""
        return "para completar" if chave == "sem_preco" and n else ""

    def _ordenar(self, campo):
        self._desc = not self._desc if campo == self._ordem else False
        self._ordem = campo
        self._mostrar()

    def _chave(self, r):
        """Para ordenar: valores e quantidades pelo número; textos sem diferenciar acentos."""
        v = r[self.NUMERICAS.get(self._ordem, self._ordem)]
        if self._ordem == "margem":
            m = C.margem(r["custo"], r["preco"])
            return m and m[1]
        return simplificar(v) or None if isinstance(v, str) else v

    NUMERICAS = {"custo_reais": "custo", "preco_reais": "preco", "locacao_texto": "preco_locacao", "estoque_texto": "estoque"}

    def _mostrar(self):
        termos, categoria, passa = simplificar(self.v_texto.get()).split(), self.v_categoria.get(), self.FILTROS[self.v_filtro.get()]
        sel = self.tv.selection()
        lista = [r for r in self.itens if passa(r) and categoria in (TODAS, r["categoria"]) and all(t in r["_busca"] for t in termos)]
        cheios = sorted((r for r in lista if self._chave(r) is not None), key=self._chave, reverse=self._desc)
        self.visiveis = cheios + [r for r in lista if self._chave(r) is None]           # sem valor fica sempre no fim
        self.tv.delete(*self.tv.get_children())
        for n, r in enumerate(self.visiveis):
            self.tv.insert("", "end", iid=str(r["id"]), values=[r[c] for c, *_ in self.COLUNAS],
                           tags=("impar" if n % 2 else "par", *(("alerta",) if r["ativo"] and r.get("estoque_baixo") else ())))
        self.tv.selection_set([i for i in sel if self.tv.exists(i)])
        for c, titulo, *_ in self.COLUNAS:
            self.tv.heading(c, text=titulo + ((" ▼" if self._desc else " ▲") if c == self._ordem else ""))
        n, total = len(self.visiveis), len(self.itens)
        self.lb_total.configure(text=f"{n} de {total}" if n != total else "")
        if self.visiveis:
            self.lb_vazio.place_forget()
        else:
            self.lb_vazio.configure(text=f"Nenhum {self.CADASTRO.NOME} atende ao filtro." if self.itens else self.VAZIO)
            self.lb_vazio.place(relx=0.5, rely=0.5, anchor="center")
        self._estado()

    def atual(self):
        sel = self.tv.selection()
        return next((r for r in self.visiveis if str(r["id"]) == sel[0]), None) if sel else None

    def _estado(self):
        r = self.atual()
        for b, ativo in ((self.bt_editar, r), (self.bt_duplicar, r), (self.bt_situacao, r), (self.bt_excluir, r), (self.bt_csv, self.visiveis),
                         (self.bt_xlsx, self.visiveis)):
            b.state(["!disabled" if ativo else "disabled"])
        self.bt_situacao.configure(text="Reativar" if r and not r["ativo"] else "Inativar")

    # ------------------------------------------------------------ ações
    def _abrir(self, item=None, novo=None):
        j = self.FICHA(self, self.app, self.CADASTRO, item, novo)
        self.wait_window(j)
        if j.salvo_id and self.winfo_exists():
            self.app.avisar(f"{self.CADASTRO.NOME.capitalize()} salvo")
            self.ao_mostrar()
            if self.tv.exists(str(j.salvo_id)):
                self.tv.selection_set(str(j.salvo_id))
                self.tv.see(str(j.salvo_id))

    def novo(self):
        self._abrir()

    def editar(self):
        if self.atual():
            self._abrir(self.atual())

    def duplicar(self):
        if self.atual():
            self._abrir(novo=self.CADASTRO.copia(self.atual()))

    def mudar_situacao(self):
        acesso.exigir("catalogo.editar")
        r = self.atual()
        if r:
            self.CADASTRO.mudar_situacao(r["id"], not r["ativo"])
            self.app.avisar(f"{r['nome']}: cadastro {'inativado' if r['ativo'] else 'reativado'}")
            self.ao_mostrar()

    def excluir(self):
        acesso.exigir("catalogo.editar")
        acesso.exigir("registros.excluir")
        r = self.atual()
        if r and E.confirmar(self, f"Excluir {self.CADASTRO.NOME}", f"Excluir o cadastro de {r['nome']}?\n\nEsta ação não pode ser desfeita. "
                                                                   "Para só tirar da lista, use Inativar."):
            self.CADASTRO.excluir(r["id"])
            self.app.avisar(f"{self.CADASTRO.NOME.capitalize()} excluído")
            self.ao_mostrar()

    def _menu(self, ev):
        iid = self.tv.identify_row(ev.y)
        if not iid:
            return
        self.tv.selection_set(iid)
        m = tk.Menu(self, tearoff=0)
        m.add_command(label="Abrir cadastro…", command=self.editar)
        if acesso.pode("catalogo.editar"):
            m.add_command(label="Duplicar…", command=self.duplicar)
            m.add_separator()
            m.add_command(label="Inativar" if self.atual()["ativo"] else "Reativar", command=self.mudar_situacao)
            if acesso.pode("registros.excluir"):
                m.add_command(label="Excluir…", command=self.excluir)
        m.tk_popup(ev.x_root, ev.y_root)

    def exportar(self, extensao):
        """Leva os itens do filtro, na ordem da tela."""
        acesso.exigir("dados.exportar")
        colunas = [c for c in self.CADASTRO.COLUNAS_EXPORTAR if c[0] not in ("custo_num", "margem") or acesso.pode("valores.custo")]
        titulo, pasta = f"Exportar {self.PLURAL}", database.obter_config("pasta_exportacao")
        if not pasta or not paths.Path(pasta).is_dir():
            pasta = str(paths.subpasta("exports"))
        destino = filedialog.asksaveasfilename(
            parent=self, title=titulo, initialdir=pasta, defaultextension="." + extensao,
            initialfile=exportacao.nome_sugerido(self.PLURAL, extensao),
            filetypes=[{"csv": ("CSV", "*.csv"), "xlsx": ("Excel", "*.xlsx")}[extensao]])
        if not destino:
            return
        try:
            n = exportacao.exportar(self.visiveis, destino, colunas, self.TITULO)
        except ImportError:
            return E.erro(self, "Falta uma biblioteca para gerar Excel. Execute instalar.bat e tente de novo.", titulo)
        except OSError as exc:
            return E.erro(self, f"Não foi possível gravar o arquivo. Se ele estiver aberto no Excel, feche-o.\n\n{exc}", titulo)
        frase = qtd(n, f"{self.CADASTRO.NOME} exportado", f"{self.PLURAL} exportados")
        self.app.avisar(frase)
        if E.confirmar(self, titulo, f"{frase} para:\n{destino}\n\nAbrir o arquivo agora?"):
            E.abrir_no_sistema(destino)


def _filtros(**extras) -> dict:
    return {"Ativos": lambda r: r["ativo"], "Sem preço": lambda r: r["ativo"] and r["sem_preco"], **extras,
            "Inativos": lambda r: not r["ativo"], "Ativos e inativos": lambda r: True}


class TelaProdutos(TelaCadastro):
    CADASTRO, FICHA, PLURAL = C.PRODUTOS, FichaProduto, "produtos"
    TITULO, SUBTITULO = "Produtos", "Equipamentos e materiais para venda e locação."
    VAZIO = "Nenhum produto cadastrado. Clique em Novo produto para começar."
    COLUNAS = (("codigo", "Código", 75, "center"), ("nome", "Produto", 290, "w"), ("categoria", "Categoria", 130, "w"),
               ("marca", "Marca", 90, "w"), ("finalidade_nome", "Para", 115, "center"), ("custo_reais", "Custo", 100, "e"),
               ("preco_reais", "Venda", 100, "e"), ("margem", "Margem", 80, "e"), ("locacao_texto", "Locação", 140, "e"),
               ("estoque_texto", "Estoque", 80, "e"))
    OCULTAVEIS = ("marca", "categoria")
    BUSCA = ("nome", "codigo", "categoria", "marca", "modelo", "codigo_barras", "fornecedor")
    CARDS = (("ativos", "Produtos ativos", "produtos", lambda r: True), ("venda", "Para venda", "moedas", lambda r: r["finalidade"] != C.LOCACAO),
             ("locacao", "Para locação", "prazos", lambda r: r["finalidade"] != C.VENDA),
             ("baixo", "Estoque baixo", "alertas", lambda r: r["estoque_baixo"]))
    FILTROS = _filtros(**{"Para venda": lambda r: r["ativo"] and r["finalidade"] != C.LOCACAO,
                          "Para locação": lambda r: r["ativo"] and r["finalidade"] != C.VENDA,
                          "Estoque baixo": lambda r: r["ativo"] and r["estoque_baixo"]})

    def nota_card(self, chave, n):
        return "para repor" if chave == "baixo" and n else super().nota_card(chave, n)


class TelaServicos(TelaCadastro):
    CADASTRO, FICHA, PLURAL = C.SERVICOS, FichaServico, "serviços"
    TITULO, SUBTITULO = "Serviços", "O que a empresa oferece. Os marcados para o funil aparecem ao abrir e ao fechar negociações."
    VAZIO = "Nenhum serviço cadastrado. Clique em Novo serviço para começar."
    COLUNAS = (("codigo", "Código", 85, "center"), ("nome", "Serviço", 260, "w"), ("categoria", "Categoria", 150, "w"),
               ("cobranca", "Cobrança por", 130, "center"), ("custo_reais", "Custo", 110, "e"), ("preco_reais", "Preço", 110, "e"),
               ("margem", "Margem", 85, "e"), ("prazo", "Prazo", 140, "w"), ("funil_texto", "No funil", 90, "center"))
    OCULTAVEIS = ("prazo", "categoria")
    BUSCA = ("nome", "codigo", "categoria", "descricao")
    CARDS = (("ativos", "Serviços ativos", "servicos", lambda r: True), ("funil", "No funil", "funil", lambda r: r["no_funil"]),
             ("com_preco", "Com preço", "moedas", lambda r: not r["sem_preco"]), ("sem_preco", "Sem preço", "alertas", lambda r: r["sem_preco"]))
    FILTROS = _filtros(**{"No funil": lambda r: r["ativo"] and r["no_funil"]})
