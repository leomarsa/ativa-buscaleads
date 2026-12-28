"""Dashboard: tela inicial com indicadores, distribuição dos leads e buscas recentes."""
import tkinter as tk
from datetime import datetime
from tkinter import ttk

import estilo as E
import leads
import ui_icons as UI
from componentes import Card, cabecalho, data_br, painel

VERDE = "#16A34A"
AZUL = "#102B49"


class Barras(tk.Canvas):
    """Barras horizontais com rótulo e quantidade, redesenhadas conforme a largura."""

    def __init__(self, pai, cor):
        super().__init__(pai, bg=E.BRANCO, highlightthickness=0, bd=0, height=190)
        self.cor, self.dados = cor, []
        self.bind("<Configure>", lambda e: self._desenhar())

    def definir(self, dados):
        self.dados = dados
        self._desenhar()

    def _desenhar(self):
        self.delete("all")
        larg, alt = self.winfo_width(), self.winfo_height()
        if larg < 50:
            return
        if not self.dados:
            self.create_text(larg / 2, alt / 2, text="Faça a primeira busca para ver os números.", fill=E.TEXTO_SUAVE,
                             font=E.F_NORMAL)
            return
        x0, x1 = round(larg * .42), larg - 46
        passo = min(34, alt / len(self.dados))
        maior = max(n for _, n in self.dados)
        for i, (nome, n) in enumerate(self.dados):
            y = passo * (i + .5)
            rotulo = self.create_text(x0 - 10, y, text=nome, anchor="e", fill=E.TEXTO, font=E.F_PEQUENA)
            while self.bbox(rotulo)[0] < 2 and len(nome) > 4:
                nome = nome[:-2].rstrip("…") + "…"
                self.itemconfigure(rotulo, text=nome)
            self.create_rectangle(x0, y - 6, x1, y + 6, fill="#EEF2F6", outline="")
            self.create_rectangle(x0, y - 6, x0 + max(3, (x1 - x0) * n / maior), y + 6, fill=self.cor, outline="")
            self.create_text(x1 + 8, y, text=f"{n:,}".replace(",", "."), anchor="w", fill=E.TEXTO, font=E.F_NEGRITO)


class TelaDashboard(ttk.Frame):
    COLUNAS = (("data", "Data", 125, "center"), ("tipo", "Tipo de negócio", 230, "w"), ("local", "Local", 240, "w"),
               ("situacao", "Situação", 110, "center"), ("leads", "Leads", 80, "center"), ("novos", "Novos", 80, "center"))

    def __init__(self, pai, app):
        super().__init__(pai)
        self.app = app
        self.columnconfigure(0, weight=1)
        self.rowconfigure(3, weight=1)
        topo = ttk.Frame(self)
        topo.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        self.cab = cabecalho(topo, "Visão geral", "")
        self.cab.pack(side="left")
        bt = ttk.Button(topo, text=" Buscar leads", style="Verde.TButton", command=lambda: app.mostrar("buscar"))
        UI.botao(bt, "buscar", E.BRANCO)
        bt.pack(side="right")

        cards = ttk.Frame(self)
        cards.grid(row=1, column=0, sticky="ew", pady=(0, 6))
        self.cards = {}
        for i, (k, titulo, icone) in enumerate((("leads", "Leads salvos", "fornecedores"), ("telefone", "Com telefone", "telefone"),
                                                ("email", "Com e-mail", "email"), ("sem_site", "Sem site", "site"),
                                                ("semana", "Novos em 7 dias", "lucro"))):
            cards.columnconfigure(i, weight=1, uniform="card")
            self.cards[k] = Card(cards, titulo, icone, VERDE, "#DCFCE7")
            self.cards[k].grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 3, 0 if i == 4 else 3))

        meio = ttk.Frame(self)
        meio.grid(row=2, column=0, sticky="ew", pady=(0, 6))
        self.barras = {}
        for i, (k, titulo, icone, cor) in enumerate((("categorias", "Principais categorias", "etapas", VERDE),
                                                     ("cidades", "Leads por cidade", "local", E.VERDE_PETROLEO))):
            meio.columnconfigure(i, weight=1, uniform="meio")
            c = self._quadro(meio, titulo, icone)
            c.grid(row=0, column=i, sticky="nsew", padx=(0, 3) if i == 0 else (3, 0))
            self.barras[k] = Barras(c, cor)
            self.barras[k].pack(fill="both", expand=True, padx=12, pady=(2, 10))

        c = self._quadro(self, "Buscas recentes", "historico")
        c.grid(row=3, column=0, sticky="nsew", pady=(0, 8))
        quadro, self.tv = E.tabela_com_rolagem(c, self.COLUNAS, 4, selectmode="browse")
        for campo in ("tipo", "local"):
            self.tv.column(campo, stretch=True)
        quadro.pack(fill="both", expand=True, padx=12, pady=(2, 10))
        self.tv.bind("<Double-1>", self._abrir)

    @staticmethod
    def _quadro(pai, titulo, icone):
        c = painel(pai)
        cab = tk.Frame(c, bg=E.BRANCO)
        cab.pack(fill="x", padx=12, pady=(8, 4))
        UI.icone(cab, icone, VERDE, E.BRANCO, 16).pack(side="left", padx=(0, 8))
        tk.Label(cab, text=titulo, font=E.F_TITULO, fg=AZUL, bg=E.BRANCO).pack(side="left")
        return c

    def ao_mostrar(self):
        hora = datetime.now().hour
        saudacao = "Bom dia" if 5 <= hora < 12 else "Boa tarde" if 12 <= hora < 18 else "Boa noite"
        self.cab.subtitulo.configure(text=f"{saudacao}. Acompanhe seus leads e suas buscas.")
        r = leads.resumo()
        total = r["leads"]
        for k, card in self.cards.items():
            card.definir(r[k], f"{round(100 * r[k] / total)}% do total" if total and k != "leads" else "")
        for k, barras in self.barras.items():
            barras.definir(r[k])
        self.tv.delete(*self.tv.get_children())
        for n, b in enumerate(leads.buscas()[:20]):
            self.tv.insert("", "end", iid=str(b["id"]), tags=("impar" if n % 2 else "par",), values=(
                data_br(b["criada_em"]), b["tipo"], f"{b['cidade']} - {b['uf']}", b["situacao"], b["encontrados"], b["novos"]))

    def _abrir(self, ev):
        iid = self.tv.identify_row(ev.y)
        if iid and self.tv.identify_region(ev.x, ev.y) == "cell":
            historico = self.app.tela("historico")
            historico.ao_mostrar()
            historico.tv.selection_set(iid)
            historico.ver()
