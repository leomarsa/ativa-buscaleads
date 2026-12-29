"""Componentes visuais compartilhados pelas telas: cabeçalho, cards e tabela de leads."""
import tkinter as tk
import webbrowser
from datetime import date
from tkinter import filedialog, ttk
from tkinter import font as tkfont
from urllib.parse import quote

import acesso
import database
import estilo as E
import exportacao
import leads
import paths
import ui_icons as UI
import whatsapp_dados
from busca import simplificar
from cofre import ErroCofre
from tarefa import Tarefa
from verificacao import Verificacao
from whatsapp_api import ErroEvolution, nome_estado


def cabecalho(pai, titulo, subtitulo):
    f = ttk.Frame(pai)
    ttk.Label(f, text=titulo, font=E.F_PAGINA).pack(anchor="w")
    f.subtitulo = ttk.Label(f, text=subtitulo, style="Suave.TLabel")
    f.subtitulo.pack(anchor="w")
    return f


def data_br(texto: str) -> str:
    return f"{texto[8:10]}/{texto[5:7]}/{texto[:4]} {texto[11:16]}"


def dia_hora(texto: str) -> str:
    """2026-12-29 08:00 para 29/12, 08:00. Outro ano aparece."""
    if not texto:
        return ""
    ano = "" if texto[:4] == str(date.today().year) else f"/{texto[:4]}"
    return f"{texto[8:10]}/{texto[5:7]}{ano}, {texto[11:16]}"


def painel(pai):
    """Cartão branco com borda e cantos arredondados."""
    return E.cartao(pai)


def secao(pai, titulo, icone="", folga=12):
    """(cartão, corpo): cartão com título dentro. O corpo é onde entram os campos."""
    c = painel(pai)
    cab = tk.Frame(c, bg=E.BRANCO)
    cab.pack(fill="x", padx=folga, pady=(6, 4))
    if icone:
        UI.icone(cab, icone, E.TERRACOTA, E.BRANCO, 18).pack(side="left", padx=(0, 8))
    tk.Label(cab, text=titulo, bg=E.BRANCO, fg=E.TEXTO, font=E.F_TITULO).pack(side="left")
    corpo = tk.Frame(c, bg=E.BRANCO)
    corpo.pack(fill="both", expand=True, padx=folga, pady=(0, 10))
    return c, corpo


class CampoFiltro(ttk.Entry):
    """Campo de filtro com lupa e texto de exemplo, que some quando se digita."""

    def __init__(self, pai, variavel, exemplo="Filtrar", largura=30):
        super().__init__(pai, textvariable=variavel, width=largura, style="Filtro.TEntry")
        self.var = variavel
        self.exemplo = tk.Label(self, text=exemplo, bg=E.BRANCO, fg=E.TEXTO_SUAVE, font=E.F_PEQUENA, bd=0, padx=0, pady=0, cursor="xterm")
        self.exemplo.bind("<Button-1>", lambda e: self.focus_set())
        self._recuo = round(34 * UI.escala(self))
        self._rastro = variavel.trace_add("write", self._mostrar)
        self.bind("<Destroy>", self._soltar, add="+")
        self._mostrar()

    def _mostrar(self, *_):
        if self.var.get():
            self.exemplo.place_forget()
        else:
            self.exemplo.place(x=self._recuo, rely=.5, anchor="w")

    def _soltar(self, _):
        if self._rastro:
            self.var.trace_remove("write", self._rastro)
            self._rastro = None


def restringir(chave, *widgets) -> bool:
    """Esconde os widgets de quem não tem a permissão. As ações também conferem, com acesso.exigir."""
    pode = acesso.pode(chave)
    for w in () if pode else widgets:
        (w.pack_forget if w.winfo_manager() == "pack" else w.grid_remove)()
    return pode


def quebrar(lb):
    """Quebra o texto na largura que o rótulo receber."""
    lb.configure(width=1, wraplength=300)         # width=1: o texto se adapta ao espaço, sem alargar a tela
    lb.bind("<Configure>", lambda e: lb.configure(wraplength=max(160, e.width - 4)))
    return lb


class Card(ttk.Frame):
    """Número em destaque com ícone e título. empilhado: a observação vai embaixo do número, e não ao lado."""

    def __init__(self, pai, titulo, icone, empilhado=False):
        super().__init__(pai, style="Cartao.TFrame", padding=E.FOLGA_CARTAO)
        cab = tk.Frame(self, bg=E.BRANCO)
        cab.pack(fill="x", padx=10, pady=(4, 0))
        UI.icone(cab, icone, E.TERRACOTA, E.BRANCO, 17).pack(side="left", padx=(0, 6))
        tk.Label(cab, text=titulo, font=E.F_NORMAL, fg=E.TEXTO_SUAVE, bg=E.BRANCO, pady=0).pack(side="left")
        linha = tk.Frame(self, bg=E.BRANCO)
        linha.pack(fill="x", padx=10, pady=(0, 4))
        self._valor = tk.Label(linha, text="0", font=E.F_NUMERO, fg=E.TEXTO, bg=E.BRANCO, pady=0)
        self._sub = tk.Label(linha, text="", font=E.F_PEQUENA, fg=E.TEXTO_SUAVE, bg=E.BRANCO, pady=0)
        if empilhado:
            self._valor.pack(anchor="w")
            self._sub.pack(anchor="w")
        else:
            self._valor.pack(side="left")
            self._sub.pack(side="left", padx=(8, 0), anchor="s", pady=(0, 3))

    def definir(self, valor, sub=""):
        self._valor.configure(text=valor if isinstance(valor, str) else f"{valor:,}".replace(",", "."))
        self._sub.configure(text=sub)


class IconesWhatsApp:
    """Ícone ao lado do telefone. O Treeview só aceita imagem na primeira coluna, então os ícones ficam sobre as linhas visíveis."""

    def __init__(self, tv):
        self.tv, self.ids, self._rotulos, self._agendado = tv, set(), [], None
        self.lado = round(15 * max(1.0, tv.winfo_fpixels("1i") / 96))
        self.imagem = UI.whatsapp(tv, self.lado)
        for opcao in ("yscrollcommand", "xscrollcommand"):
            tv.configure(**{opcao: self._ao_rolar(tv.cget(opcao))})
        for evento in ("<Configure>", "<<TreeviewSelect>>", "<B1-Motion>", "<ButtonRelease-1>"):
            tv.bind(evento, self.agendar, add="+")

    def _ao_rolar(self, comando):
        def rolou(*args):
            self.tv.tk.call(comando, *args)
            self.agendar()
        return rolou

    def definir(self, ids):
        self.ids = set(ids)
        self.agendar()

    def agendar(self, _=None):
        if self._agendado is None:
            self._agendado = self.tv.after_idle(self._desenhar)

    def _linhas_visiveis(self):
        """(id, x, y, largura, altura) da célula do telefone nas linhas da tela."""
        vistas = set()
        for y in range(0, self.tv.winfo_height(), 8):       # nenhuma densidade tem linha com menos de 18 pixels
            iid = self.tv.identify_row(y)
            if iid and iid not in vistas:
                vistas.add(iid)
                caixa = self.tv.bbox(iid, "telefone")       # vazia sob o cabeçalho, onde o Tk aponta uma linha já rolada
                if caixa:
                    yield (iid, *caixa)

    def _desenhar(self):
        self._agendado = None
        fonte = tkfont.Font(self.tv, ttk.Style(self.tv).lookup("Treeview", "font"))      # muda com a densidade da tela
        n, recuo = 0, E.RECUO_CELULA + fonte.measure("(65) 99999-9999") + 6
        selecionados = set(self.tv.selection())
        for iid, x, y, largura, altura in self._linhas_visiveis() if self.ids else ():
            if iid not in self.ids or x + recuo < 0 or recuo + self.lado > largura:
                continue
            if n == len(self._rotulos):
                self._rotulos.append(self._novo())
            fundo = E.SELECAO if iid in selecionados else (
                E.LINHA_ALTERNADA if "impar" in self.tv.item(iid, "tags") else E.BRANCO)
            self._rotulos[n].configure(bg=fundo)
            self._rotulos[n].place(x=x + recuo, y=y + (altura - self.lado) // 2, width=self.lado, height=self.lado)
            n += 1
        for lb in self._rotulos[n:]:
            lb.place_forget()

    def _novo(self):
        """O ícone repassa o mouse para a tabela, como se fizesse parte da linha."""
        lb = tk.Label(self.tv, image=self.imagem, bd=0, padx=0, pady=0)
        for evento in ("<Button-1>", "<ButtonRelease-1>", "<Double-1>", "<Button-3>", "<MouseWheel>"):
            lb.bind(evento, lambda e, nome=evento: self._repassar(e, nome))
        return lb

    def _repassar(self, e, nome):
        extra = {"delta": e.delta} if nome == "<MouseWheel>" else {}
        nome = "<Button-1>" if nome == "<Double-1>" else nome       # o Tk reconhece o clique duplo pela sequência
        self.tv.event_generate(nome, x=e.x + e.widget.winfo_x(), y=e.y + e.widget.winfo_y(), rootx=e.x_root, rooty=e.y_root,
                               state=e.state, **extra)
        return "break"


class Paginas(ttk.Frame):
    """Rodapé da tabela: o trecho mostrado, as páginas e quantas linhas cada uma tem."""

    AJUSTAR = "Ajustar à tela"
    OPCOES = (AJUSTAR, "25", "50", "100")

    def __init__(self, pai, ao_ir, ao_mudar_tamanho):
        super().__init__(pai)
        self.v_tamanho = tk.StringVar(value=self.AJUSTAR)
        self.lb_trecho = ttk.Label(self, style="Suave.TLabel")
        self.lb_trecho.pack(side="left")
        cb = ttk.Combobox(self, textvariable=self.v_tamanho, values=self.OPCOES, state="readonly", width=14)
        cb.pack(side="right")
        cb.bind("<<ComboboxSelected>>", lambda e: ao_mudar_tamanho())
        ttk.Label(self, text="Linhas por página", style="Suave.TLabel").pack(side="right", padx=(16, 6))
        self.botoes = {}
        for passo, texto in (("ultima", "»"), ("proxima", "›"), (None, ""), ("anterior", "‹"), ("primeira", "«")):
            if passo is None:
                self.lb_pagina = ttk.Label(self, anchor="center", width=16)
                self.lb_pagina.pack(side="right", padx=4)
            else:
                self.botoes[passo] = ttk.Button(self, text=texto, width=3, command=lambda p=passo: ao_ir(p))
                self.botoes[passo].pack(side="right", padx=1)

    def fixo(self) -> int:
        """Linhas por página escolhidas, ou 0 para ajustar à tela."""
        return int(self.v_tamanho.get()) if self.v_tamanho.get().isdigit() else 0

    def mostrar(self, pagina, paginas, inicio, fim, total):
        self.lb_trecho.configure(text=f"{inicio + 1} a {fim} de {total}" if total else "")
        self.lb_pagina.configure(text=f"Página {pagina + 1} de {paginas}")
        for passo, b in self.botoes.items():
            b.state(["!disabled" if (pagina > 0 if passo in ("primeira", "anterior") else pagina < paginas - 1) else "disabled"])


class ComWhatsApp:
    """Para telas com self.app e self.ativando que enviam ou consultam pelo WhatsApp."""

    def _com_whatsapp(self, titulo, seguir):
        """Chama seguir() com a integração ativa. Se ela estiver só desativada, testa a conexão e ativa aqui mesmo."""
        if whatsapp_dados.configurado() and whatsapp_dados.ativo():
            return seguir()
        instancia = whatsapp_dados.obter("instancia")
        if not whatsapp_dados.configurado() or not instancia:
            return self._oferecer_whatsapp(titulo, "O WhatsApp ainda não está configurado.")
        if self.ativando or not E.confirmar(self, titulo, "A conexão com o WhatsApp está salva, mas desativada.\n\n"
                                                          "Testar a conexão e ativar agora?"):
            return

        def testou(estado):
            self.ativando = False
            whatsapp_dados.registrar_estado(instancia, estado)
            if estado != "open":
                return self._oferecer_whatsapp(titulo, f"O servidor respondeu, mas o WhatsApp não está conectado nele. "
                                                       f"Situação: {nome_estado(estado)}.")
            whatsapp_dados.salvar(ativo="1")
            self.app.avisar("Integração com o WhatsApp ativada")
            seguir()

        def falhou(exc):
            self.ativando = False
            if not isinstance(exc, ErroEvolution):
                self.app.registrar_erro(exc)
            self._oferecer_whatsapp(titulo, str(exc))

        try:
            cliente = whatsapp_dados.cliente()
        except (ErroEvolution, ErroCofre) as exc:
            return self._oferecer_whatsapp(titulo, str(exc))
        self.ativando = True
        self.app.avisar("Testando a conexão com o WhatsApp…")
        Tarefa(self, lambda c, p: cliente.estado(instancia), None, testou, falhou)

    def _oferecer_whatsapp(self, titulo, motivo):
        if E.messagebox.askyesno(titulo, f"{motivo}\n\nAbrir a tela WhatsApp Connect agora?", parent=self):
            self.app.mostrar("whatsapp")


class ListaLeads(ComWhatsApp, ttk.Frame):
    """Cards, filtro, tabela e ações. Usada na busca, na carteira de leads e nos resultados do histórico."""

    COLUNAS = (("nome", "Nome", 250, "w"), ("telefone", "Telefone", 170, "w"), ("email", "E-mail", 210, "w"),
               ("site", "Site", 200, "w"), ("categoria", "Categoria", 150, "w"), ("endereco", "Endereço", 330, "w"),
               ("cidade", "Cidade", 120, "w"), ("nota", "Nota", 75, "center"), ("avaliacoes", "Avaliações", 110, "center"),
               ("instagram", "Instagram", 190, "w"), ("facebook", "Facebook", 190, "w"))
    UNIDADE = "dos leads"
    OCULTAVEIS = ("facebook", "instagram", "endereco")
    EXCLUIR = "registros.excluir"               # permissão do botão Excluir
    CARDS = (("total", "Leads", "fornecedores", None), ("telefone", "Com telefone", "telefone", lambda r: r["telefone"]),
             ("email", "Com e-mail", "email", lambda r: r["email"]), ("site", "Com site", "site", lambda r: r["site"]))
    FILTROS = {"Todos": lambda r: True, "Com telefone": lambda r: r["telefone"], "Com WhatsApp": lambda r: r["_whatsapp"],
               "Com e-mail": lambda r: r["email"],
               "Com site": lambda r: r["site"], "Sem site": lambda r: not r["site"],
               "Com rede social": lambda r: any(r[c] for c in leads.REDES)}

    def __init__(self, pai, app, rotulo="leads", vazio="Nenhum lead para mostrar."):
        super().__init__(pai)
        self.app, self.rotulo, self.vazio = app, rotulo, vazio
        self.registros, self.visiveis = [], []
        self._ordem, self._desc = "nome", False
        self.pagina, self._por_pagina, self._reajuste = 0, 25, None
        self._fora = set()          # ids selecionados que estão em outras páginas
        self.verificacao, self.ativando = None, False
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

        cards = ttk.Frame(self)
        cards.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        self.cards = {}
        for i, (k, titulo, icone, _) in enumerate(self.CARDS):
            cards.columnconfigure(i, weight=1, uniform="card")
            self.cards[k] = Card(cards, titulo, icone)
            self.cards[k].grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 3, 0 if i == 3 else 3))

        barra = ttk.Frame(self)
        barra.grid(row=1, column=0, sticky="ew", pady=(0, 5))
        self.v_texto = tk.StringVar()
        CampoFiltro(barra, self.v_texto, "Filtrar por nome, telefone ou cidade", 36).pack(side="left")
        self.v_filtro = tk.StringVar(value=next(iter(self.FILTROS)))
        cb = ttk.Combobox(barra, textvariable=self.v_filtro, values=list(self.FILTROS), state="readonly", width=16)
        cb.pack(side="left", padx=6)
        self.lb_total = ttk.Label(barra, text="", style="Suave.TLabel")
        self.lb_total.pack(side="left", padx=6)
        self.bt_verificar = ttk.Button(barra, text="Verificar WhatsApp", command=self.verificar_whatsapp)
        self.bt_verificar.pack(side="right", before=self.lb_total)       # o texto é o que encolhe, não os botões
        self.bt_lista = ttk.Button(barra, text="Importar para lista", command=self.adicionar_a_lista)
        self.bt_lista.pack(side="right", padx=4, before=self.lb_total)
        self.bt_funil = ttk.Button(barra, text="Adicionar ao funil", command=self.adicionar_ao_funil)
        UI.botao(self.bt_funil, "funil", E.TEXTO)
        self.bt_funil.pack(side="right", before=self.lb_total)
        self._timer = None
        self.v_texto.trace_add("write", self._digitou)
        cb.bind("<<ComboboxSelected>>", lambda e: self.atualizar())

        quadro, self.tv = E.tabela_com_rolagem(self, self.COLUNAS, 8, self.OCULTAVEIS, selectmode="extended")
        quadro.grid(row=2, column=0, sticky="nsew")
        for campo, *_ in self.COLUNAS:
            self.tv.heading(campo, command=lambda c=campo: self._ordenar(c))
        self.tv.bind("<Double-1>", self._duplo_clique)
        self.tv.bind("<Button-3>", self._menu_contexto)
        self.tv.bind("<<TreeviewSelect>>", lambda e: self._estado_acoes())
        self.tv.bind("<Button-1>", self._clicou, add="+")
        for tecla in ("<Up>", "<Down>"):
            self.tv.bind(tecla, lambda e: self._fora.clear(), add="+")
        self.tv.bind("<Configure>", self._mudou_tamanho, add="+")
        self.tv.bind("<Control-a>", self._selecionar_tudo)
        self.tv.bind("<Control-c>", lambda e: self.copiar("telefone"))
        self.icones = IconesWhatsApp(self.tv)
        self.lb_vazio = tk.Label(self.tv, text=vazio, bg=E.BRANCO, fg=E.TEXTO_SUAVE, font=E.F_NORMAL)

        self.paginas = Paginas(self, self.ir_para, self._mudou_por_pagina)
        self.paginas.grid(row=3, column=0, sticky="ew", pady=(5, 0))
        salvo = database.obter_config("leads_por_pagina")
        if salvo in Paginas.OPCOES:
            self.paginas.v_tamanho.set(salvo)

        acoes = ttk.Frame(self)
        acoes.grid(row=4, column=0, sticky="ew", pady=6)
        self.bt_site = ttk.Button(acoes, text="Abrir site", command=self.abrir_site)
        self.bt_maps = ttk.Button(acoes, text="Ver no Maps", command=self.abrir_maps)
        self.bt_fone = ttk.Button(acoes, text="Copiar telefone", command=lambda: self.copiar("telefone"))
        self.bt_zap = ttk.Button(acoes, text="Enviar WhatsApp", command=self.enviar_whatsapp)
        self.bt_cliente = ttk.Button(acoes, text="Importar cliente", command=self.cadastrar_cliente)
        self.bt_excluir = ttk.Button(acoes, text="Excluir", style="Perigo.TButton", command=self.excluir)
        for b in (self.bt_site, self.bt_maps, self.bt_fone, self.bt_zap, self.bt_cliente, self.bt_excluir):
            b.pack(side="left", padx=(0, 4))
        self.bt_csv = ttk.Button(acoes, text="Exportar CSV", style="Accent.TButton", command=lambda: self.exportar("csv"))
        self.bt_xlsx = ttk.Button(acoes, text="Exportar Excel", command=lambda: self.exportar("xlsx"))
        UI.botao(self.bt_csv, "baixar", E.BRANCO)
        self.bt_csv.pack(side="right")
        self.bt_xlsx.pack(side="right", padx=4)
        for chave, botoes in (("whatsapp.enviar", (self.bt_zap, self.bt_verificar)), ("campanhas.usar", (self.bt_lista,)), ("funil.usar", (self.bt_funil,)),
                              ("clientes.usar", (self.bt_cliente,)), (self.EXCLUIR, (self.bt_excluir,)), ("dados.exportar", (self.bt_csv, self.bt_xlsx))):
            restringir(chave, *botoes)
        self.definir([])

    # ------------------------------------------------------------ dados
    def definir(self, registros, rotulo=None):
        self.registros = registros
        if rotulo:
            self.rotulo, self.pagina = rotulo, 0
        self._marcar_whatsapp()
        for r in registros:
            r["_busca"] = simplificar(" ".join(str(r[c] or "") for c in ("nome", "telefone", "email", "site", "categoria",
                                                                       "endereco", "cidade")))
        self.atualizar(self.pagina)

    def _marcar_whatsapp(self):
        """_whatsapp: True, False ou None (ainda não verificado)."""
        conhecidos = whatsapp_dados.verificados()
        for r in self.registros:
            r["_numero"] = whatsapp_dados.numero_verificavel(r["telefone"])
            r["_whatsapp"] = conhecidos.get(r["_numero"])

    def _digitou(self, *_):
        if self._timer:
            self.after_cancel(self._timer)
        self._timer = self.after(200, self.atualizar)

    def atualizar(self, pagina=0):
        """Refaz o filtro e a ordem com todos os leads e mostra uma página deles."""
        self._timer = None
        termos = simplificar(self.v_texto.get()).split()
        passa = self.FILTROS[self.v_filtro.get()]
        self.visiveis = [r for r in self.registros if passa(r) and all(t in r["_busca"] for t in termos)]
        numerica = self._ordem in ("nota", "avaliacoes")
        cheios = [r for r in self.visiveis if r[self._ordem] not in ("", None)]
        vazios = [r for r in self.visiveis if r[self._ordem] in ("", None)]
        cheios.sort(key=lambda r: r[self._ordem] if numerica else simplificar(r[self._ordem]), reverse=self._desc)
        self.visiveis = cheios + vazios             # sem valor fica sempre no fim
        self._mostrar_pagina(pagina, ())
        self.icones.definir(str(r["id"]) for r in self.visiveis if r["_whatsapp"])
        for c, titulo, *_ in self.COLUNAS:
            self.tv.heading(c, text=titulo + ((" ▼" if self._desc else " ▲") if c == self._ordem else ""))
        total = len(self.visiveis)
        self.cards["total"].definir(total, f"de {len(self.registros)}" if total != len(self.registros) else "")
        for campo, _, _, conta in self.CARDS[1:]:
            n = sum(1 for r in self.visiveis if conta(r))
            self.cards[campo].definir(n, f"{round(100 * n / total)}% {self.UNIDADE}" if total else "")
        if total:
            self.lb_vazio.place_forget()
        else:
            self.lb_vazio.configure(text="Nenhum lead atende ao filtro." if self.registros else self.vazio)
            self.lb_vazio.place(relx=0.5, rely=0.5, anchor="center")
        self._estado_acoes()

    # ------------------------------------------------------------ páginas
    def _mostrar_pagina(self, pagina, marcados):
        """marcados: ids que continuam selecionados, nesta página ou em outras."""
        tamanho = self.paginas.fixo() or self._por_pagina
        total = len(self.visiveis)
        paginas = max(1, -(-total // tamanho))
        self.pagina = max(0, min(pagina, paginas - 1))
        inicio = self.pagina * tamanho
        trecho = self.visiveis[inicio:inicio + tamanho]
        self.tv.delete(*self.tv.get_children())
        nota = [c for c, *_ in self.COLUNAS].index("nota")
        for n, r in enumerate(trecho):
            valores = [r[c] if r[c] is not None else "" for c, *_ in self.COLUNAS]
            valores[nota] = f"{r['nota']:.1f}".replace(".", ",") if r["nota"] is not None else ""
            self.tv.insert("", "end", iid=str(r["id"]), values=valores, tags=("impar" if n % 2 else "par", *self._marcas(r)))
        self.paginas.mostrar(self.pagina, paginas, inicio, inicio + len(trecho), total)
        self.marcar(marcados)
        self.icones.agendar()

    def _marcas(self, r) -> tuple:
        """Marcas (tags) extras da linha, para quem estende a tabela."""
        return ()

    def marcar(self, ids):
        """Troca a seleção. ids pode ter leads de outras páginas."""
        ids = set(ids) & {str(r["id"]) for r in self.visiveis}
        na_pagina = [i for i in self.tv.get_children() if i in ids]
        self._fora = ids.difference(na_pagina)
        self.tv.selection_set(na_pagina)

    def marcados(self) -> set:
        return self._fora | set(self.tv.selection())

    def ir_para(self, passo):
        self._mostrar_pagina({"primeira": 0, "anterior": self.pagina - 1, "proxima": self.pagina + 1,
                              "ultima": len(self.visiveis)}[passo], self.marcados())
        self.tv.yview_moveto(0)
        self._estado_acoes()

    def _mudou_por_pagina(self):
        database.salvar_config("leads_por_pagina", self.paginas.v_tamanho.get())
        self._repaginar()

    def _repaginar(self, tamanho=None):
        """Muda as linhas por página sem perder de vista o primeiro lead mostrado."""
        linhas = self.tv.get_children()
        ids = [str(r["id"]) for r in self.visiveis]
        primeiro = ids.index(linhas[0]) if linhas and linhas[0] in ids else 0
        if tamanho:
            self._por_pagina = tamanho
        self._mostrar_pagina(primeiro // (self.paginas.fixo() or self._por_pagina), self.marcados())
        self._estado_acoes()

    def _mudou_tamanho(self, _=None):
        if self._reajuste is None:
            self._reajuste = E.agendar(self, 60, self._ajustar_a_tela)

    def _ajustar_a_tela(self):
        self._reajuste = None
        linhas = self.tv.get_children()
        if not linhas or not self.tv.winfo_ismapped():
            return
        self.tv.see(linhas[0])
        caixa = self.tv.bbox(linhas[0])
        if caixa:
            cabem = max(3, (self.tv.winfo_height() - caixa[1] - 1) // caixa[3])
            if cabem != self._por_pagina and not self.paginas.fixo():
                self._repaginar(cabem)

    def _clicou(self, ev):
        """Um clique simples vale só para a linha clicada; com Ctrl ou Shift, a seleção das outras páginas continua."""
        if self.tv.identify_region(ev.x, ev.y) == "cell" and not ev.state & 0x5:
            self._fora.clear()

    def _ordenar(self, campo):
        self._desc = not self._desc if campo == self._ordem else False
        self._ordem = campo
        self.atualizar()

    def selecionados(self) -> list:
        ids = self.marcados()
        return [r for r in self.visiveis if str(r["id"]) in ids]

    def _estado_acoes(self):
        sel = self.selecionados()
        n = len(sel)
        if self.verificacao is None:
            fora = len(self._fora)
            self.lb_total.configure(text="" if n < 2 and not fora else f"{n} selecionado{'s' if n > 1 else ''}"
                                         + (f", {fora} em outras páginas" if fora else ""))
        for botao, ativo in ((self.bt_site, n == 1 and sel[0]["site"]), (self.bt_maps, n == 1),
                             (self.bt_fone, any(r["telefone"] for r in sel)), (self.bt_excluir, n), (self.bt_funil, n), (self.bt_cliente, n),
                             (self.bt_zap, n == 1 and sel[0]["telefone"]), (self.bt_lista, any(r["_numero"] for r in sel or self.visiveis)),
                             (self.bt_verificar, self.verificacao or any(r["_numero"] for r in self.visiveis)),
                             (self.bt_csv, self.visiveis), (self.bt_xlsx, self.visiveis)):
            botao.state(["!disabled" if ativo else "disabled"])

    # ------------------------------------------------------------ ações
    def aviso_fora(self) -> str:
        """Para as confirmações: a seleção pode incluir leads que não estão à vista."""
        n = len(self._fora)
        return f"\nA seleção inclui {n} de outras páginas." if n else ""

    def _selecionar_tudo(self, _):
        """Todos os leads do filtro, em todas as páginas."""
        self.marcar(str(r["id"]) for r in self.visiveis)
        return "break"

    def _duplo_clique(self, ev):
        if self.tv.identify_region(ev.x, ev.y) == "cell":
            self.abrir_maps()

    def _menu_contexto(self, ev):
        iid = self.tv.identify_row(ev.y)
        if not iid:
            return
        if iid not in self.tv.selection():
            self.marcar([iid])
        r = next(x for x in self.visiveis if str(x["id"]) == iid)
        m = tk.Menu(self, tearoff=0)
        m.add_command(label="Ver no Google Maps", command=lambda: self._abrir(r["link_maps"]) or None)
        for campo, nome in (("site", "Abrir site"), *((c, f"Abrir {t}") for c, t in (
                ("instagram", "Instagram"), ("facebook", "Facebook"), ("linkedin", "LinkedIn"), ("tiktok", "TikTok"),
                ("youtube", "YouTube"), ("x", "X")))):
            if r[campo]:
                m.add_command(label=nome, command=lambda c=campo: self._abrir(r[c]))
        m.add_separator()
        for campo, nome in (("telefone", "telefone"), ("email", "e-mail"), ("endereco", "endereço")):
            m.add_command(label=f"Copiar {nome}", command=lambda c=campo: self.copiar(c),
                          state="normal" if r[campo] else "disabled")
        m.add_separator()
        for chave, nome, acao, ativo in (
                ("whatsapp.enviar", "Enviar WhatsApp…", self.enviar_whatsapp, len(self.selecionados()) == 1 and r["telefone"]),
                ("funil.usar", "Adicionar ao funil…", self.adicionar_ao_funil, True),
                ("clientes.usar", "Importar para cadastro de cliente", self.cadastrar_cliente, True),
                ("campanhas.usar", "Copiar para lista de campanha…", self.adicionar_a_lista, any(x["_numero"] for x in self.selecionados())),
                (self.EXCLUIR, "Excluir…", self.excluir, True)):
            if acesso.pode(chave):
                m.add_command(label=nome, command=acao, state="normal" if ativo else "disabled")
        m.tk_popup(ev.x_root, ev.y_root)

    @staticmethod
    def _abrir(url):
        """Só endereços da web: o texto vem de sites de terceiros."""
        url = (url or "").strip()
        if "://" not in url:
            url = "https://" + url
        if url.lower().startswith(("http://", "https://")) and len(url) > 8:
            webbrowser.open(url)

    def abrir_site(self):
        sel = self.selecionados()
        if sel and sel[0]["site"]:
            self._abrir(sel[0]["site"])

    def abrir_maps(self):
        sel = self.selecionados()
        if sel:
            r = sel[0]
            self._abrir(r["link_maps"] or "https://www.google.com/maps/search/?api=1&query="
                        + quote(f"{r['nome']} {r['endereco']}"))

    def copiar(self, campo):
        valores = [r[campo] for r in self.selecionados() if r[campo]]
        if valores:
            self.clipboard_clear()
            self.clipboard_append("\n".join(valores))
            self.app.avisar("Copiado para a área de transferência")
        return "break"

    def enviar_whatsapp(self):
        acesso.exigir("whatsapp.enviar")
        sel = self.selecionados()
        if len(sel) == 1:
            self._com_whatsapp("Enviar WhatsApp", lambda: self._abrir_mensagem(sel[0]))

    def adicionar_a_lista(self):
        """Leva os selecionados ou, sem seleção, todos os da tela."""
        acesso.exigir("campanhas.usar")
        from campanhas import JanelaEscolherLista      # campanhas usa este módulo
        busca = "" if self.rotulo == "leads" else self.rotulo
        JanelaEscolherLista(self, self.app, self.selecionados() or self.visiveis, busca)

    def adicionar_ao_funil(self):
        acesso.exigir("funil.usar")
        from funil_janelas import JanelaAdicionar      # funil_janelas usa este módulo
        sel = self.selecionados()
        if sel:
            JanelaAdicionar(self, self.app, sel)

    def cadastrar_cliente(self):
        """Uma empresa abre a ficha preenchida; várias entram de uma vez, para completar depois."""
        acesso.exigir("clientes.usar")
        import clientes                                 # clientes usa este módulo
        sel = self.selecionados()
        if len(sel) == 1:
            clientes.cadastrar_lead(self, self.app, sel[0])
        elif sel and E.confirmar(self, "Importar para cadastro de cliente", f"Importar {len(sel)} empresas para o cadastro de clientes?{self.aviso_fora()}\n"
                                 "Entram com os dados do Google; o CNPJ e o resto são buscados ao abrir cada ficha. "
                                 "As que já são clientes não se repetem."):
            clientes.importar(self, self.app, sel)

    def _abrir_mensagem(self, lead):
        from whatsapp import JanelaMensagem      # whatsapp usa este módulo
        JanelaMensagem(self, self.app, lead)

    def verificar_whatsapp(self):
        """Com vários selecionados, verifica só eles. Os já verificados só são repetidos a pedido."""
        acesso.exigir("whatsapp.enviar")
        if self.verificacao:
            self.verificacao.cancelar()
            self.bt_verificar.state(["disabled"])
            return
        self._com_whatsapp("Verificar WhatsApp", self._verificar)

    def _verificar(self):
        titulo = "Verificar WhatsApp"
        sel = self.selecionados()
        alvo = [r for r in (sel if len(sel) > 1 else self.visiveis) if r["_numero"]]
        numeros = list(dict.fromkeys(r["_numero"] for r in alvo if r["_whatsapp"] is None))
        repetir = not numeros
        if repetir:
            numeros = list(dict.fromkeys(r["_numero"] for r in alvo))
        if not numeros:
            return E.info(self, "Os leads selecionados não têm telefone para verificar.", titulo)
        pergunta = (f"Todos já foram verificados. Verificar de novo {len(numeros)} telefone(s)?" if repetir else
                    f"Verificar quais de {len(numeros)} telefone(s) têm WhatsApp?")
        if not E.confirmar(self, titulo, f"{pergunta}\n\nNenhuma mensagem é enviada. A consulta usa o número conectado e vai aos "
                                         "poucos."):
            return
        try:
            self.verificacao = Verificacao(self, numeros, self._verificacao_andou, self._verificacao_fim)
        except ErroEvolution as exc:
            return E.erro(self, str(exc), titulo)
        self.bt_verificar.configure(text="Parar verificação")
        self.lb_total.configure(text=f"Verificando WhatsApp: 0 de {len(numeros)}")

    def _verificacao_andou(self, feitos, total):
        self._marcar_whatsapp()
        self.icones.definir(str(r["id"]) for r in self.visiveis if r["_whatsapp"])
        self.lb_total.configure(text=f"Verificando WhatsApp: {feitos} de {total}")

    def _verificacao_fim(self, erro, cancelada):
        v, self.verificacao = self.verificacao, None
        self.bt_verificar.configure(text="Verificar WhatsApp")
        selecao = self.marcados()
        self.atualizar(self.pagina)
        self.marcar(selecao)
        if erro is not None:
            if not isinstance(erro, ErroEvolution):
                self.app.registrar_erro(erro)
            return E.erro(self, f"{erro}\n\nTelefones verificados: {v.feitos} de {v.total}.", "Verificar WhatsApp")
        self.app.avisar(f"{v.com_whatsapp} de {v.feitos} telefones têm WhatsApp" + (" (verificação parada)" if cancelada else ""))

    def excluir(self):
        acesso.exigir("registros.excluir")
        sel = self.selecionados()
        if not sel:
            return
        alvo = f'"{sel[0]["nome"]}"' if len(sel) == 1 else f"{len(sel)} leads"
        if not E.confirmar(self, "Excluir leads", f"Excluir {alvo} do banco de dados?{self.aviso_fora()}\nEsta ação não pode ser desfeita."):
            return
        ids = leads.excluir([r["id"] for r in sel])
        self.definir([r for r in self.registros if r["id"] not in ids])
        self.app.dados_alterados()
        if len(ids) < len(sel):
            E.info(self, f"{len(sel) - len(ids)} de {len(sel)} não foram excluídos, porque têm histórico no funil de vendas.\n\n"
                         "Se algum entrou no funil por engano, use antes Retirar do funil.", "Excluir leads")

    def exportar(self, extensao):
        acesso.exigir("dados.exportar")
        sel = self.selecionados()
        registros = sel if len(sel) > 1 else self.visiveis
        if not registros:
            return
        pasta = database.obter_config("pasta_exportacao")
        try:
            pasta = pasta if pasta and paths.Path(pasta).is_dir() else str(paths.subpasta("exports"))
        except OSError:
            pasta = str(paths.subpasta("exports"))
        tipos = {"csv": ("CSV", "*.csv"), "xlsx": ("Excel", "*.xlsx")}
        destino = filedialog.asksaveasfilename(
            parent=self, title="Exportar leads", initialdir=pasta, defaultextension="." + extensao,
            initialfile=exportacao.nome_sugerido(self.rotulo, extensao), filetypes=[tipos[extensao]])
        if not destino:
            return
        try:
            n = exportacao.exportar(registros, destino)
        except ImportError:
            return E.erro(self, "Falta uma biblioteca para gerar Excel. Execute instalar.bat e tente de novo.", "Exportar leads")
        except OSError as exc:
            return E.erro(self, f"Não foi possível gravar o arquivo. Se ele estiver aberto no Excel, feche-o.\n\n{exc}",
                          "Exportar leads")
        self.app.avisar(f"{n} leads exportados")
        if E.messagebox.askyesno("Exportar leads", f"{n} leads exportados para:\n{destino}\n\nAbrir o arquivo agora?", parent=self):
            E.abrir_no_sistema(destino)
