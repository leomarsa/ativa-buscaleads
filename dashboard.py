"""Dashboard: saudação, indicadores dos leads, clima, hora, dólar, rankings e buscas recentes. Layout do AtivaLICITEI."""
import math
import os
import time
import tkinter as tk
from datetime import datetime
from tkinter import ttk
from zoneinfo import ZoneInfo

import busca
import cofre
import database
import emitente
import estilo as E
import indicadores
import leads
import ui_icons as UI
from componentes import data_br, painel, simplificar
from painel_ui import AMARELO, VERDE, VERDE_CLARO, AreaRolavel
from tarefa import Tarefa

DIAS = ("Segunda-feira", "Terça-feira", "Quarta-feira", "Quinta-feira", "Sexta-feira", "Sábado", "Domingo")
PADROES = {"clima": "1", "hora": "1", "dolar": "1", "nome": "", "cidade": "", "uf": "", "fuso": "", "fonte_dolar": "awesomeapi",
           "int_clima": "30", "int_dolar": "15", "int_hora": "1", "linhas": "8"}


def preferencias() -> dict:
    """Configurações do Dashboard. Intervalos: clima e dólar em minutos, relógio em segundos."""
    return {k: database.obter_config("dashboard_" + k, v) for k, v in PADROES.items()}


def salvar_preferencias(valores: dict):
    database.salvar_configs({"dashboard_" + k: v for k, v in valores.items()})


# ------------------------------------------------------------ desenhos
def desenhar_clima(cv, desenho, dia=True):
    cv.delete("all")
    if desenho in ("sol", "parcial"):
        cx, cy, r = (18, 18, 7) if desenho == "sol" else (22, 13, 6)
        if dia:
            for i in range(8):
                c, s = math.cos(i * math.pi / 4), math.sin(i * math.pi / 4)
                cv.create_line(cx + c * (r + 2), cy + s * (r + 2), cx + c * (r + 5), cy + s * (r + 5), fill=AMARELO, width=2)
            cv.create_oval(cx - r, cy - r, cx + r, cy + r, fill="#FBBF24", outline=AMARELO)
        else:
            cv.create_oval(cx - r, cy - r, cx + r, cy + r, fill="#FBBF24", outline="")
            cv.create_oval(cx - r + 5, cy - r - 3, cx + r + 4, cy + r - 3, fill=VERDE_CLARO, outline="")
    if desenho != "sol":
        cor, y = ("#CBD5E1", 18) if desenho == "parcial" else ("#94A3B8", 14)
        for x0, y0, x1, y1 in ((7, y + 2, 18, y + 12), (12, y - 3, 25, y + 10), (19, y + 2, 30, y + 12)):
            cv.create_oval(x0, y0, x1, y1, fill=cor, outline=cor)
        cv.create_rectangle(12, y + 6, 25, y + 12, fill=cor, outline=cor)
    if desenho == "chuva":
        for x in (12, 18, 24):
            cv.create_line(x, 29, x - 2, 34, fill="#2563EB", width=2)
    elif desenho == "tempestade":
        cv.create_line(19, 26, 15, 31, 20, 31, 16, 35, fill=AMARELO, width=2)
    elif desenho == "nevoa":
        for y in (29, 32):
            cv.create_line(8, y, 28, y, fill="#94A3B8", width=2)


def desenhar_relogio(cv, agora):
    cv.delete("all")
    cv.create_oval(5, 5, 31, 31, outline=VERDE, width=2, fill=E.BRANCO)
    h, m, s = agora.hour, agora.minute, agora.second
    for volta, comp, larg, cor in (((h % 12 + m / 60) / 12, 6, 2, VERDE), ((m + s / 60) / 60, 9, 2, VERDE),
                                   (s / 60, 10, 1, E.NEGATIVO)):
        a = volta * 2 * math.pi
        cv.create_line(18, 18, 18 + math.sin(a) * comp, 18 - math.cos(a) * comp, fill=cor, width=larg)


class Ranking(tk.Canvas):
    """Lista com nome, barra curta e quantidade. Mostra de 5 a 10 itens, conforme a altura da janela."""

    def __init__(self, pai, titulo, rotulo):
        self.escala = max(1.0, pai.winfo_fpixels("1i") / 96)
        super().__init__(pai, bg=E.BRANCO, highlightthickness=0, bd=0, height=round(18 * self.escala) * 5)
        self.dados, self.titulo, self.rotulo = [], titulo, rotulo
        self.bind("<Configure>", lambda e: self._desenhar())

    def definir(self, dados):
        self.dados = dados
        self._desenhar()

    def _desenhar(self):
        self.delete("all")
        larg, alt = self.winfo_width(), self.winfo_height()
        if larg < 50:
            return
        itens = max(5, min(10, int(alt / (18 * self.escala))))
        linha = min(alt / itens, 26 * self.escala)
        self.titulo.configure(text=f"Top {itens} por {self.rotulo}")
        if not self.dados:
            self.create_text(larg / 2, 60, text="Faça uma busca para ver os números.", fill=E.TEXTO_SUAVE, font=E.F_NORMAL)
            return
        barra = min(140, larg * .25)
        x1 = larg - 52
        x0 = x1 - barra
        for i, (nome, n) in enumerate(self.dados[:itens]):
            y = linha * (i + .5)
            t = self.create_text(2, y, text=nome, anchor="w", fill=E.TEXTO, font=E.F_PEQUENA)
            while self.bbox(t)[2] > x0 - 10 and len(nome) > 4:
                nome = nome[:-2].rstrip("…") + "…"
                self.itemconfigure(t, text=nome)
            self.create_rectangle(x0, y - 3, x1, y + 3, fill="#E2E8F0", outline="")
            self.create_rectangle(x0, y - 3, x0 + max(2, barra * n / self.dados[0][1]), y + 3, fill=VERDE, outline="")
            self.create_text(larg - 2, y, text=milhar(n), anchor="e", fill=E.TEXTO, font=(E.FONTE, 9, "bold"))


def milhar(n: int) -> str:
    return f"{n:,}".replace(",", ".")


# ------------------------------------------------------------ tela
class TelaDashboard(ttk.Frame):
    COLUNAS = (("data", "Data", 140, "center"), ("tipo", "Tipo de negócio", 230, "w"), ("local", "Local", 240, "w"),
               ("situacao", "Situação", 110, "center"), ("leads", "Leads", 80, "center"), ("novos", "Novos", 80, "center"))
    CARDS = (("leads", "Leads salvos", "fornecedores"), ("telefone", "Com telefone", "telefone"),
             ("email", "Com e-mail", "email"), ("sem_site", "Sem site", "site"), ("semana", "Novos em 7 dias", "lucro"))

    def __init__(self, pai, app):
        super().__init__(pai)
        self.app, self.recentes = app, []
        self.fontes = {k: {"dados": None, "erro": "", "quando": 0, "ocupada": False} for k in ("clima", "dolar")}
        area = AreaRolavel(self)
        area.pack(fill="both", expand=True)
        corpo = area.corpo
        self._montar_topo(corpo)
        self._montar_cards(corpo)
        self._montar_faixa(corpo)
        self._montar_panorama(corpo)
        self._montar_recentes(corpo)
        self._tique()

    def _montar_topo(self, corpo):
        topo = ttk.Frame(corpo)
        topo.pack(fill="x", pady=(0, 8))
        texto = ttk.Frame(topo)
        texto.pack(side="left")
        ttk.Label(texto, text="Painel de leads", font=(E.FONTE, 17, "bold")).pack(anchor="w")
        self.lb_saudacao = ttk.Label(texto, font=E.F_NORMAL)
        self.lb_saudacao.pack(anchor="w")
        bt = ttk.Button(topo, text=" Buscar leads", style="Accent.TButton", command=lambda: self.app.mostrar("buscar"))
        UI.botao(bt, "buscar", E.BRANCO)
        bt.pack(side="right")
        bt = ttk.Button(topo, width=3, command=lambda: self.app.configurar("dashboard"))
        UI.botao(bt, "config", E.TEXTO)
        bt.pack(side="right", padx=6)
        bt = ttk.Button(topo, command=lambda: self.app.mostrar("info"))
        UI.botao(bt, "apoio", E.TEXTO, " Apoie o projeto")
        bt.pack(side="right")

    def _montar_cards(self, corpo):
        f = ttk.Frame(corpo)
        f.pack(fill="x", pady=(0, 8))
        self.cards = {}
        for i, (k, titulo, icone) in enumerate(self.CARDS):
            f.columnconfigure(i, weight=1, uniform="card")
            c = painel(f)
            c.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 4, 0 if i == len(self.CARDS) - 1 else 4))
            cab = tk.Frame(c, bg=E.BRANCO)
            cab.pack(fill="x", padx=12, pady=(10, 2))
            UI.icone(cab, icone, VERDE, VERDE_CLARO, 20).pack(side="left", padx=(0, 8))
            tk.Label(cab, text=titulo, bg=E.BRANCO, fg=E.TEXTO, font=E.F_NORMAL).pack(side="left")
            valor = tk.Label(c, bg=E.BRANCO, fg=E.TEXTO, font=(E.FONTE, 16, "bold"))
            valor.pack(anchor="w", padx=12)
            sub = tk.Label(c, bg=E.BRANCO, fg=E.TEXTO_SUAVE, font=E.F_PEQUENA)
            sub.pack(anchor="w", padx=12, pady=(0, 10))
            self.cards[k] = (valor, sub)

    def _montar_faixa(self, corpo):
        self.faixa = tk.Frame(corpo, bg=E.BORDA)            # a cor do fundo faz a borda e as divisórias
        self.faixa.pack(fill="x", pady=(0, 8))
        self.blocos = {}
        for k in ("clima", "hora", "dolar"):
            b = tk.Frame(self.faixa, bg=E.BRANCO, padx=10, pady=8)
            b.columnconfigure(1, weight=1)
            cv = tk.Canvas(b, width=36, height=36, bg=VERDE_CLARO, highlightthickness=0)
            cv.grid(row=0, column=0, rowspan=2, sticky="nw", padx=(0, 10))
            partes = {"quadro": b, "canvas": cv}
            for linha, (nome, cor, fonte) in enumerate((("titulo", E.TEXTO, E.F_NORMAL), ("valor", E.TEXTO, (E.FONTE, 15, "bold")),
                                                        ("detalhe", E.TEXTO_SUAVE, E.F_PEQUENA), ("fonte", E.TEXTO_SUAVE, (E.FONTE, 8)))):
                partes[nome] = tk.Label(b, bg=E.BRANCO, fg=cor, font=fonte, anchor="w", justify="left")
                partes[nome].grid(row=linha, column=1, sticky="w")
            partes["detalhe"].grid(columnspan=2)
            if k != "hora":
                ttk.Button(b, text="↻", width=2, style="Mini.TButton", command=lambda k=k: self._consultar(k)).grid(
                    row=0, column=2, sticky="e")
            self.blocos[k] = partes
        b = self.blocos["dolar"]
        UI.desenhar(b["canvas"], "dolar", VERDE, 30)
        self.lb_variacao = tk.Label(b["quadro"], bg=E.BRANCO, font=E.F_NEGRITO)
        self.lb_variacao.grid(row=1, column=2, sticky="e")
        self.cv_serie = tk.Canvas(b["quadro"], height=20, width=100, bg=E.BRANCO, highlightthickness=0)
        self.cv_serie.grid(row=3, column=1, columnspan=2, sticky="ew", padx=(150, 0))
        self.cv_serie.bind("<Configure>", lambda e: self._desenhar_serie())

    def _distribuir_faixa(self):
        visiveis = [k for k in self.blocos if self.pref[k] == "1"]
        for i, (k, b) in enumerate(self.blocos.items()):
            b["quadro"].grid_forget()
            self.faixa.columnconfigure(i, weight=int(i < len(visiveis)), uniform="bloco" if i < len(visiveis) else "")
        for i, k in enumerate(visiveis):
            self.blocos[k]["quadro"].grid(row=0, column=i, sticky="nsew", padx=(1 if i == 0 else 0, 1), pady=1)
        if visiveis:
            self.faixa.pack(fill="x", pady=(0, 8), before=self.panorama)
        else:
            self.faixa.pack_forget()

    def _montar_panorama(self, corpo):
        c = self.panorama = painel(corpo)
        c.pack(fill="both", expand=True, pady=(0, 8))
        cab = tk.Frame(c, bg=E.BRANCO)
        cab.pack(fill="x", padx=14, pady=(8, 6))
        tk.Label(cab, text="Panorama de leads", bg=E.BRANCO, fg=E.TEXTO, font=E.F_TITULO).pack(side="left", padx=(0, 18))
        self.v_origem = tk.StringVar(self, value="todos")
        for valor, nome in (("todos", "Todos os leads"), ("ultima", "Última busca")):
            ttk.Radiobutton(cab, text=nome, value=valor, variable=self.v_origem, style="Branco.TRadiobutton",
                            command=self._mostrar_panorama).pack(side="left", padx=(0, 12))
        self.lb_recorte = tk.Label(cab, bg=E.BRANCO, fg=E.TEXTO_SUAVE, font=E.F_PEQUENA)
        self.lb_recorte.pack(side="right")
        grade = tk.Frame(c, bg=E.BRANCO)
        grade.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        grade.rowconfigure(0, weight=1)
        self.rankings = {}
        for i, (k, titulo, icone) in enumerate((("cidades", "cidade", "local"),
                                                ("categorias", "categoria", "relatorios"))):
            grade.columnconfigure(i, weight=1, uniform="ranking")
            q, lb = self._quadro(grade, "", icone)
            q.grid(row=0, column=i, sticky="nsew", padx=4)
            self.rankings[k] = Ranking(q, lb, titulo)
            self.rankings[k].pack(fill="both", expand=True, padx=12, pady=(0, 8))

    def _montar_recentes(self, corpo):
        c, _ = self._quadro(corpo, "Buscas recentes", "historico")
        c.pack(fill="both", expand=True, pady=(0, 8))
        quadro, self.tv = E.tabela_com_rolagem(c, self.COLUNAS, 3, selectmode="browse")
        quadro.pack(fill="both", expand=True, padx=12, pady=(2, 10))
        self.tv.bind("<Double-1>", self._abrir)
        self.tv.bind("<Configure>", lambda e: self._mostrar_recentes(), add="+")

    @staticmethod
    def _quadro(pai, titulo, icone):
        c = painel(pai)
        cab = tk.Frame(c, bg=E.BRANCO)
        cab.pack(fill="x", padx=12, pady=(8, 4))
        UI.icone(cab, icone, VERDE, E.BRANCO, 16).pack(side="left", padx=(0, 8))
        lb = tk.Label(cab, text=titulo, font=E.F_TITULO, fg=E.TEXTO, bg=E.BRANCO)
        lb.pack(side="left")
        return c, lb

    # ------------------------------------------------------------ dados do banco
    def ao_mostrar(self):
        self.empresa, self.pref = emitente.obter(), preferencias()
        self._distribuir_faixa()
        r = leads.resumo()
        total = r["leads"]
        for k, (valor, sub) in self.cards.items():
            valor.configure(text=milhar(r[k]))
            sub.configure(text="Empresas sem repetição" if k == "leads" else
                          f"{round(100 * r[k] / total)}% do total" if total else "Nenhum lead ainda")
        self._mostrar_panorama()
        self.recentes = leads.buscas()[:int(self.pref["linhas"])]
        self._mostrar_recentes()
        self._saudar()
        self._mostrar_hora()
        local = self._local()
        if self.fontes["clima"].get("origem") != local:      # a cidade mudou
            self.fontes["clima"].update(dados=None, erro="", quando=0, origem=local)
        if self.fontes["dolar"].get("origem") != self.pref["fonte_dolar"]:
            self.fontes["dolar"].update(quando=0, origem=self.pref["fonte_dolar"])
        for k in self.fontes:
            self._mostrar_fonte(k)
        self._consultar_vencidas()

    def _mostrar_recentes(self):
        """Só as linhas que cabem: a lista completa fica no Histórico."""
        altura = int(ttk.Style(self).lookup("Treeview", "rowheight"))
        cabem = max(3, (self.tv.winfo_height() - round(altura * 1.2)) // altura)
        self.tv.delete(*self.tv.get_children())
        for n, b in enumerate(self.recentes[:cabem]):
            self.tv.insert("", "end", iid=str(b["id"]), tags=("impar" if n % 2 else "par",), values=(
                data_br(b["criada_em"]), b["tipo"], f"{b['cidade']} - {b['uf']}", b["situacao"], b["encontrados"], b["novos"]))

    def _mostrar_panorama(self):
        ultima = next((b for b in leads.buscas() if b["encontrados"]), None)
        if self.v_origem.get() == "todos" or ultima is None:
            busca_id, texto = None, "Todos os leads salvos neste computador"
        else:
            busca_id = ultima["id"]
            texto = (f"{ultima['tipo']} em {ultima['cidade']} - {ultima['uf']} · {data_br(ultima['criada_em'])} · "
                     f"{milhar(ultima['encontrados'])} leads")
        self.lb_recorte.configure(text=texto)
        for k, dados in leads.ranking(busca_id).items():
            self.rankings[k].definir(dados)

    def _abrir(self, ev):
        iid = self.tv.identify_row(ev.y)
        if iid and self.tv.identify_region(ev.x, ev.y) == "cell":
            historico = self.app.tela("historico")
            historico.ao_mostrar()
            historico.tv.selection_set(iid)
            historico.ver()

    # ------------------------------------------------------------ hora, clima e dólar
    def _agora(self) -> datetime:
        fuso = self.pref["fuso"]
        return datetime.now(ZoneInfo(fuso)) if fuso else datetime.now().astimezone()

    def _saudar(self):
        hora = self._agora().hour
        texto = "Bom dia" if 5 <= hora < 12 else "Boa tarde" if 12 <= hora < 18 else "Boa noite"
        nome = self.pref["nome"] or os.environ.get("USERNAME", "")
        empresa = self.empresa["nome_fantasia"] or self.empresa["razao_social"]
        self.lb_saudacao.configure(text=f"{texto}{', ' + nome if nome else ''}. Acompanhe seus leads e suas buscas"
                                        f"{' na ' + empresa if empresa else ''}.")

    def _tique(self):
        passo = 1
        if self.winfo_ismapped():
            passo = int(self.pref["int_hora"])
            self._mostrar_hora()
            self._saudar()
            self._consultar_vencidas()
        E.agendar(self, passo * 1000 - datetime.now().microsecond // 1000, self._tique)

    def _mostrar_hora(self):
        agora, b = self._agora(), self.blocos["hora"]
        desenhar_relogio(b["canvas"], agora)
        fuso = agora.strftime("%z")
        for k, texto in (("titulo", "Hora local"), ("valor", f"{agora:%H:%M:%S}"),
                         ("detalhe", f"{DIAS[agora.weekday()]}, {agora:%d/%m/%Y}"), ("fonte", f"{self.pref['fuso'] or 'Fuso do computador'} · UTC{fuso[:3]}:{fuso[3:]}")):
            b[k].configure(text=texto)

    def _local(self) -> tuple:
        """(nome, latitude, longitude): cidade escolhida, sede do emitente ou Cuiabá."""
        e, p = self.empresa, self.pref
        if not p["cidade"] and e["municipio"] and e["uf"] and e["latitude"] and e["longitude"]:
            return f"{e['municipio']}/{e['uf']}", float(e["latitude"]), float(e["longitude"])
        for cidade, uf in ((p["cidade"], p["uf"]), (e["municipio"], e["uf"])):
            for nome, _, lat, lon in busca.municipios().get(uf, {"cidades": []})["cidades"]:
                if simplificar(nome) == simplificar(cidade) and lat is not None:
                    return f"{nome}/{uf}", lat, lon
        return "Cuiabá/MT", -15.596, -56.097

    def _consultar_vencidas(self):
        for k, f in self.fontes.items():
            if self.pref[k] == "1" and time.time() - f["quando"] > int(self.pref["int_" + k]) * 60:
                self._consultar(k)

    def _consultar(self, k):
        f = self.fontes[k]
        if f["ocupada"]:
            return
        origem = f["origem"]
        f.update(ocupada=True, quando=time.time())
        self.blocos[k]["fonte"].configure(text="Atualizando…")

        def fim(dados, erro):
            f["ocupada"] = False
            if f["origem"] != origem:                       # a configuração mudou durante a consulta
                return self._consultar(k)
            if dados:
                f["dados"] = {**dados, "hora": f"{datetime.now():%H:%M}"}
            f["erro"] = erro
            self._mostrar_fonte(k)

        if k == "clima":
            def trabalho(*_):
                return indicadores.clima(*origem[1:])
        else:
            chave = cofre.obter(cofre.AWESOMEAPI)

            def trabalho(*_):
                return indicadores.dolar(origem, chave)
        Tarefa(self, trabalho, None, lambda d: fim(d, ""), lambda exc: fim(None, str(exc)))

    def _mostrar_fonte(self, k):
        f, b = self.fontes[k], self.blocos[k]
        d = f["dados"] or {"valor": "Indisponível" if f["erro"] else "—", "detalhe": f["erro"], "fonte": "", "hora": "",
                           "desenho": "nuvem", "dia": True, "variacao": None}
        b["titulo"].configure(text=f"Clima em {self.fontes['clima']['origem'][0]}" if k == "clima"
                              else d.get("titulo", "Dólar (USD/BRL)"))
        b["valor"].configure(text=d["valor"])
        b["detalhe"].configure(text=d["detalhe"])
        b["fonte"].configure(text=" · ".join(t for t in (d["fonte"], d["hora"], "falha ao atualizar" if f["erro"] else "") if t))
        if k == "clima":
            desenhar_clima(b["canvas"], d["desenho"], d["dia"])
        else:
            v = d["variacao"]
            self.lb_variacao.configure(text="" if v is None else f"{'▲' if v > 0 else '▼' if v < 0 else '■'} {indicadores.num(abs(v))} %",
                                       fg=VERDE if (v or 0) > 0 else E.NEGATIVO if (v or 0) < 0 else E.TEXTO_SUAVE)
            self._desenhar_serie()

    def _desenhar_serie(self):
        cv = self.cv_serie
        cv.delete("all")
        serie = (self.fontes["dolar"]["dados"] or {}).get("serie") or []
        larg, alt = cv.winfo_width(), cv.winfo_height()
        if len(serie) < 2 or larg < 40:
            return
        menor, amplitude = min(serie), (max(serie) - min(serie)) or 1
        xy = []
        for i, v in enumerate(serie):
            xy += [4 + i * (larg - 10) / (len(serie) - 1), alt - 4 - (v - menor) / amplitude * (alt - 8)]
        cor, fundo = (VERDE, "#E7F6EC") if serie[-1] >= serie[0] else (E.NEGATIVO, "#FDECEC")
        cv.create_polygon(*xy, xy[-2], alt, xy[0], alt, fill=fundo, outline="")
        cv.create_line(*xy, fill=cor, width=2)
        cv.create_oval(xy[-2] - 3, xy[-1] - 3, xy[-2] + 3, xy[-1] + 3, fill=cor, outline=cor)
