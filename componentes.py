"""Componentes visuais compartilhados pelas telas: cabeçalho, cards e tabela de leads."""
import tkinter as tk
import unicodedata
import webbrowser
from tkinter import filedialog, ttk
from urllib.parse import quote

import database
import estilo as E
import exportacao
import leads
import paths
import ui_icons as UI
import whatsapp_dados


def simplificar(texto) -> str:
    """Sem acentos e em minúsculas, para comparar e filtrar."""
    t = unicodedata.normalize("NFD", str(texto or ""))
    return "".join(c for c in t if not unicodedata.combining(c)).casefold()


def cabecalho(pai, titulo, subtitulo):
    f = ttk.Frame(pai)
    ttk.Label(f, text=titulo, font=(E.FONTE, 17, "bold")).pack(anchor="w")
    f.subtitulo = ttk.Label(f, text=subtitulo, style="Suave.TLabel")
    f.subtitulo.pack(anchor="w")
    return f


def data_br(texto: str) -> str:
    return f"{texto[8:10]}/{texto[5:7]}/{texto[:4]} {texto[11:16]}"


def painel(pai):
    return tk.Frame(pai, bg=E.BRANCO, highlightbackground=E.BORDA, highlightthickness=1)


class Card(tk.Frame):
    def __init__(self, pai, titulo, icone, cor=E.VERDE_PETROLEO, fundo="#E3F1F1"):
        super().__init__(pai, bg=E.BRANCO, highlightbackground=E.BORDA, highlightthickness=1)
        quadro = tk.Frame(self, bg=fundo, padx=6, pady=6)
        quadro.grid(row=0, column=0, rowspan=3, padx=(8, 8), pady=6)
        UI.icone(quadro, icone, cor, fundo, 20).pack()
        tk.Label(self, text=titulo, font=E.F_PEQUENA, fg=E.TEXTO, bg=E.BRANCO).grid(row=0, column=1, sticky="sw", pady=(3, 0))
        self._valor = tk.Label(self, text="0", font=(E.FONTE, 14, "bold"), fg=E.TEXTO, bg=E.BRANCO)
        self._valor.grid(row=1, column=1, sticky="w")
        self._sub = tk.Label(self, text="", font=E.F_PEQUENA, fg=E.TEXTO_SUAVE, bg=E.BRANCO)
        self._sub.grid(row=2, column=1, sticky="nw", pady=(0, 3))

    def definir(self, valor, sub=""):
        self._valor.configure(text=f"{valor:,}".replace(",", "."))
        self._sub.configure(text=sub)


class ListaLeads(ttk.Frame):
    """Cards, filtro, tabela e ações. Usada na busca, na carteira de leads e nos resultados do histórico."""

    COLUNAS = (("nome", "Nome", 250, "w"), ("telefone", "Telefone", 135, "w"), ("email", "E-mail", 210, "w"),
               ("site", "Site", 200, "w"), ("categoria", "Categoria", 150, "w"), ("endereco", "Endereço", 330, "w"),
               ("cidade", "Cidade", 120, "w"), ("nota", "Nota", 75, "center"), ("avaliacoes", "Avaliações", 110, "center"),
               ("instagram", "Instagram", 190, "w"), ("facebook", "Facebook", 190, "w"))
    FILTROS = {"Todos": lambda r: True, "Com telefone": lambda r: r["telefone"], "Com e-mail": lambda r: r["email"],
               "Com site": lambda r: r["site"], "Sem site": lambda r: not r["site"],
               "Com rede social": lambda r: any(r[c] for c in leads.REDES)}

    def __init__(self, pai, app, rotulo="leads", vazio="Nenhum lead para mostrar."):
        super().__init__(pai)
        self.app, self.rotulo, self.vazio = app, rotulo, vazio
        self.registros, self.visiveis = [], []
        self._ordem, self._desc = "nome", False
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

        cards = ttk.Frame(self)
        cards.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        self.cards = {}
        for i, (k, titulo, icone) in enumerate((("total", "Leads", "fornecedores"), ("telefone", "Com telefone", "telefone"),
                                                ("email", "Com e-mail", "email"), ("site", "Com site", "site"))):
            cards.columnconfigure(i, weight=1, uniform="card")
            self.cards[k] = Card(cards, titulo, icone)
            self.cards[k].grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 3, 0 if i == 3 else 3))

        barra = ttk.Frame(self)
        barra.grid(row=1, column=0, sticky="ew", pady=(0, 5))
        ttk.Label(barra, text="Filtrar:").pack(side="left", padx=(0, 6))
        self.v_texto = tk.StringVar()
        ttk.Entry(barra, textvariable=self.v_texto, width=30).pack(side="left")
        self.v_filtro = tk.StringVar(value="Todos")
        cb = ttk.Combobox(barra, textvariable=self.v_filtro, values=list(self.FILTROS), state="readonly", width=16)
        cb.pack(side="left", padx=6)
        self.lb_total = ttk.Label(barra, text="", style="Suave.TLabel")
        self.lb_total.pack(side="left", padx=6)
        self._timer = None
        self.v_texto.trace_add("write", self._digitou)
        cb.bind("<<ComboboxSelected>>", lambda e: self.atualizar())

        quadro, self.tv = E.tabela_com_rolagem(self, self.COLUNAS, 8, selectmode="extended")
        quadro.grid(row=2, column=0, sticky="nsew")
        for campo, *_ in self.COLUNAS:
            self.tv.heading(campo, command=lambda c=campo: self._ordenar(c))
        self.tv.bind("<Double-1>", self._duplo_clique)
        self.tv.bind("<Button-3>", self._menu_contexto)
        self.tv.bind("<<TreeviewSelect>>", lambda e: self._estado_acoes())
        self.tv.bind("<Control-a>", self._selecionar_tudo)
        self.tv.bind("<Control-c>", lambda e: self.copiar("telefone"))
        self.lb_vazio = tk.Label(self.tv, text=vazio, bg=E.BRANCO, fg=E.TEXTO_SUAVE, font=E.F_NORMAL)

        acoes = ttk.Frame(self)
        acoes.grid(row=3, column=0, sticky="ew", pady=6)
        self.bt_site = ttk.Button(acoes, text="Abrir site", command=self.abrir_site)
        self.bt_maps = ttk.Button(acoes, text="Ver no Google Maps", command=self.abrir_maps)
        self.bt_fone = ttk.Button(acoes, text="Copiar telefone", command=lambda: self.copiar("telefone"))
        self.bt_zap = ttk.Button(acoes, text="Enviar WhatsApp", command=self.enviar_whatsapp)
        self.bt_excluir = ttk.Button(acoes, text="Excluir", style="Perigo.TButton", command=self.excluir)
        for b in (self.bt_site, self.bt_maps, self.bt_fone, self.bt_zap, self.bt_excluir):
            b.pack(side="left", padx=(0, 4))
        self.bt_csv = ttk.Button(acoes, text="Exportar CSV", style="Accent.TButton", command=lambda: self.exportar("csv"))
        self.bt_xlsx = ttk.Button(acoes, text="Exportar Excel", command=lambda: self.exportar("xlsx"))
        self.bt_csv.pack(side="right")
        self.bt_xlsx.pack(side="right", padx=4)
        self.definir([])

    # ------------------------------------------------------------ dados
    def definir(self, registros, rotulo=None):
        self.registros = registros
        if rotulo:
            self.rotulo = rotulo
        for r in registros:
            r["_busca"] = simplificar(" ".join(str(r[c] or "") for c in ("nome", "telefone", "email", "site", "categoria",
                                                                       "endereco", "cidade")))
        self.atualizar()

    def _digitou(self, *_):
        if self._timer:
            self.after_cancel(self._timer)
        self._timer = self.after(200, self.atualizar)

    def atualizar(self):
        self._timer = None
        termos = simplificar(self.v_texto.get()).split()
        passa = self.FILTROS[self.v_filtro.get()]
        self.visiveis = [r for r in self.registros if passa(r) and all(t in r["_busca"] for t in termos)]
        numerica = self._ordem in ("nota", "avaliacoes")
        cheios = [r for r in self.visiveis if r[self._ordem] not in ("", None)]
        vazios = [r for r in self.visiveis if r[self._ordem] in ("", None)]
        cheios.sort(key=lambda r: r[self._ordem] if numerica else simplificar(r[self._ordem]), reverse=self._desc)
        self.visiveis = cheios + vazios             # sem valor fica sempre no fim
        self.tv.delete(*self.tv.get_children())
        for n, r in enumerate(self.visiveis):
            valores = [r[c] if r[c] is not None else "" for c, *_ in self.COLUNAS]
            valores[7] = f"{r['nota']:.1f}".replace(".", ",") if r["nota"] is not None else ""
            self.tv.insert("", "end", iid=str(r["id"]), values=valores, tags=("impar" if n % 2 else "par",))
        for c, titulo, *_ in self.COLUNAS:
            self.tv.heading(c, text=titulo + ((" ▼" if self._desc else " ▲") if c == self._ordem else ""))
        total = len(self.visiveis)
        self.cards["total"].definir(total, f"de {len(self.registros)}" if total != len(self.registros) else "")
        for campo in ("telefone", "email", "site"):
            n = sum(1 for r in self.visiveis if r[campo])
            self.cards[campo].definir(n, f"{round(100 * n / total)}% dos leads" if total else "")
        if total:
            self.lb_vazio.place_forget()
        else:
            self.lb_vazio.configure(text="Nenhum lead atende ao filtro." if self.registros else self.vazio)
            self.lb_vazio.place(relx=0.5, rely=0.5, anchor="center")
        self._estado_acoes()

    def _ordenar(self, campo):
        self._desc = not self._desc if campo == self._ordem else False
        self._ordem = campo
        self.atualizar()

    def selecionados(self) -> list:
        ids = set(self.tv.selection())
        return [r for r in self.visiveis if str(r["id"]) in ids]

    def _estado_acoes(self):
        sel = self.selecionados()
        n = len(sel)
        self.lb_total.configure(text=f"{n} selecionados. A exportação leva somente eles." if n > 1 else "")
        for botao, ativo in ((self.bt_site, n == 1 and sel[0]["site"]), (self.bt_maps, n == 1),
                             (self.bt_fone, any(r["telefone"] for r in sel)), (self.bt_excluir, n),
                             (self.bt_zap, n == 1 and sel[0]["telefone"]),
                             (self.bt_csv, self.visiveis), (self.bt_xlsx, self.visiveis)):
            botao.state(["!disabled" if ativo else "disabled"])

    # ------------------------------------------------------------ ações
    def _selecionar_tudo(self, _):
        self.tv.selection_set(self.tv.get_children())
        return "break"

    def _duplo_clique(self, ev):
        if self.tv.identify_region(ev.x, ev.y) == "cell":
            self.abrir_maps()

    def _menu_contexto(self, ev):
        iid = self.tv.identify_row(ev.y)
        if not iid:
            return
        if iid not in self.tv.selection():
            self.tv.selection_set(iid)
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
        m.add_command(label="Enviar WhatsApp…", command=self.enviar_whatsapp,
                      state="normal" if len(self.selecionados()) == 1 and r["telefone"] else "disabled")
        m.add_command(label="Excluir…", command=self.excluir)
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
        sel = self.selecionados()
        if len(sel) != 1:
            return
        if not whatsapp_dados.configurado() or not whatsapp_dados.ativo():
            if E.messagebox.askyesno("Enviar WhatsApp", "O WhatsApp ainda não está configurado e ativo.\n\nAbrir a tela WhatsApp "
                                     "Connect agora?", parent=self):
                self.app.mostrar("whatsapp")
            return
        from whatsapp import JanelaMensagem      # whatsapp usa este módulo
        JanelaMensagem(self, self.app, sel[0])

    def excluir(self):
        sel = self.selecionados()
        if not sel:
            return
        alvo = f'"{sel[0]["nome"]}"' if len(sel) == 1 else f"{len(sel)} leads"
        if not E.confirmar(self, "Excluir leads", f"Excluir {alvo} do banco de dados?\nEsta ação não pode ser desfeita."):
            return
        leads.excluir([r["id"] for r in sel])
        ids = {r["id"] for r in sel}
        self.definir([r for r in self.registros if r["id"] not in ids])
        self.app.dados_alterados()

    def exportar(self, extensao):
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
