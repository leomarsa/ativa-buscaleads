"""Dashboard: saudação, indicadores dos leads, clima, hora, dólar, rankings e buscas recentes."""
import math
import os
import time
import tkinter as tk
from datetime import datetime
from tkinter import ttk
from zoneinfo import ZoneInfo

import acesso
import busca
import cofre
import database
import emitente
import estilo as E
import indicadores
import leads
import ui_icons as UI
from componentes import Card, cabecalho, data_br, painel, simplificar
from painel_ui import AreaRolavel
from responsive_layout import tooltip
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
def desenhar_relogio(cv, agora):
    from PIL import Image, ImageDraw, ImageTk
    n = cv.winfo_reqwidth()
    k = n * 4 / 28
    img = Image.new("RGB", (n * 4, n * 4), E.BRANCO)
    d = ImageDraw.Draw(img)
    d.ellipse((2 * k, 2 * k, 26 * k, 26 * k), outline=E.TERRACOTA, width=round(1.7 * k))
    h, m, s = agora.hour, agora.minute, agora.second
    for volta, comp, larg, cor in (((h % 12 + m / 60) / 12, 5.5, 1.8, E.TERRACOTA), ((m + s / 60) / 60, 8.5, 1.8, E.TERRACOTA),
                                   (s / 60, 9, .9, E.TEXTO_SUAVE)):
        a = volta * 2 * math.pi
        d.line((14 * k, 14 * k, (14 + math.sin(a) * comp) * k, (14 - math.cos(a) * comp) * k), fill=cor, width=round(larg * k))
    cv._icone_ui = ImageTk.PhotoImage(img.resize((n, n), Image.Resampling.LANCZOS), master=cv)
    cv.delete("all")
    cv.create_image(0, 0, image=cv._icone_ui, anchor="nw")


class Ranking(tk.Canvas):
    """Lista com nome, barra e quantidade. Mostra de 5 a 10 itens, conforme a altura da janela."""

    LINHA = 21

    def __init__(self, pai, titulo, rotulo):
        self.escala = max(1.0, pai.winfo_fpixels("1i") / 96)
        super().__init__(pai, bg=E.BRANCO, highlightthickness=0, bd=0, height=round(self.LINHA * self.escala) * 5)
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
        itens = max(5, min(10, int(alt / (self.LINHA * self.escala))))
        linha = min(alt / itens, 30 * self.escala)
        self.titulo.configure(text=f"Top {itens} por {self.rotulo}")
        if not self.dados:
            self.create_text(larg / 2, 60, text="Faça uma busca para ver os números.", fill=E.TEXTO_SUAVE, font=E.F_NORMAL)
            return
        self._barras = []               # o Tk apaga a imagem sem referência
        x0, x1, grossura = max(150 * self.escala, larg * .36), larg - 50 * self.escala, round(6 * self.escala)
        for i, (nome, n) in enumerate(self.dados[:itens]):
            y = linha * (i + .5)
            t = self.create_text(0, y, text=nome, anchor="w", fill=E.TEXTO, font=E.F_NORMAL)
            while self.bbox(t)[2] > x0 - 14 and len(nome) > 4:
                nome = nome[:-2].rstrip("…") + "…"
                self.itemconfigure(t, text=nome)
            self._barras.append(UI.trilha(self, round(x1 - x0), grossura, n / self.dados[0][1], E.LARANJA_ATIVA, E.MARFIM_ESCURO))
            self.create_image(x0, y, image=self._barras[-1], anchor="w")
            self.create_text(larg - 2, y, text=milhar(n), anchor="e", fill=E.TEXTO, font=E.F_NEGRITO)


def milhar(n: int) -> str:
    return f"{n:,}".replace(",", ".")


# ------------------------------------------------------------ tela
class TelaDashboard(ttk.Frame):
    COLUNAS = (("data", "Data", 140, "center"), ("tipo", "Tipo ou nome", 230, "w"), ("local", "Local", 240, "w"),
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
        topo.pack(fill="x", pady=(0, 10))
        titulo = cabecalho(topo, "Painel de leads", "")
        titulo.pack(side="left")
        self.lb_saudacao = titulo.subtitulo
        for texto, icone, estilo, acao in (("Buscar leads", "buscar", "Accent.TButton", lambda: self.app.mostrar("buscar")),
                                           ("Configurar", "config", "TButton", lambda: self.app.configurar("dashboard")),
                                           ("Apoie o projeto", "apoio", "TButton", lambda: self.app.mostrar("info"))):
            if icone in acesso.TELAS and not acesso.pode_tela(icone):
                continue
            bt = ttk.Button(topo, text=texto, style=estilo, command=acao)
            UI.botao(bt, icone, E.BRANCO if estilo.startswith("Accent") else E.TEXTO)
            bt.pack(side="right", padx=(8, 0))

    def _montar_cards(self, corpo):
        f = ttk.Frame(corpo)
        f.pack(fill="x", pady=(0, 10))
        self.cards = {}
        for i, (k, titulo, icone) in enumerate(self.CARDS):
            f.columnconfigure(i, weight=1, uniform="card")
            self.cards[k] = Card(f, titulo, icone, empilhado=True)
            self.cards[k].grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 5, 0 if i == len(self.CARDS) - 1 else 5))

    def _montar_faixa(self, corpo):
        self.faixa = painel(corpo)
        self.faixa.pack(fill="x", pady=(0, 10))
        self.blocos, lado = {}, round(28 * UI.escala(self))
        for k in ("clima", "hora", "dolar"):
            b = tk.Frame(self.faixa, bg=E.BRANCO, padx=11, pady=5)
            b.columnconfigure(1, weight=1)
            cv = tk.Canvas(b, width=lado, height=lado, bg=E.BRANCO, highlightthickness=0)
            cv.grid(row=0, column=0, rowspan=2, sticky="n", padx=(0, 11), pady=(3, 0))
            partes = {"quadro": b, "canvas": cv}
            for linha, (nome, cor, fonte) in enumerate((("titulo", E.TEXTO_SUAVE, E.F_NORMAL), ("valor", E.TEXTO, E.fonte_titulo(16)),
                                                        ("detalhe", E.TEXTO_SUAVE, E.F_PEQUENA), ("fonte", E.TEXTO_SUAVE, E.fonte(8)))):
                partes[nome] = tk.Label(b, bg=E.BRANCO, fg=cor, font=fonte, anchor="w", justify="left", pady=0)
                partes[nome].grid(row=linha, column=1, sticky="w")
            partes["detalhe"].grid(columnspan=2)
            if k != "hora":
                bt = ttk.Button(b, style="Mini.TButton", command=lambda k=k: self._consultar(k))
                UI.botao(bt, "atualizar", E.TEXTO_SUAVE)
                bt.grid(row=0, column=2, sticky="e")
                tooltip(bt, "Atualizar agora")
            self.blocos[k] = partes
        b = self.blocos["dolar"]
        UI.desenhar(b["canvas"], "dolar", E.TERRACOTA, lado - 4)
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
            self.blocos[k]["quadro"].grid(row=0, column=i, sticky="nsew")
        if visiveis:
            self.faixa.pack(fill="x", pady=(0, 10), before=self.panorama)
        else:
            self.faixa.pack_forget()

    def _montar_panorama(self, corpo):
        c = self.panorama = painel(corpo)
        c.pack(fill="both", expand=True, pady=(0, 10))
        cab = tk.Frame(c, bg=E.BRANCO)
        cab.pack(fill="x", padx=12, pady=(5, 4))
        tk.Label(cab, text="Panorama de leads", bg=E.BRANCO, fg=E.TEXTO, font=E.F_TITULO).pack(side="left", padx=(0, 18))
        self.v_origem = tk.StringVar(self, value="todos")
        for valor, nome in (("todos", "Todos os leads"), ("ultima", "Última busca")):
            ttk.Radiobutton(cab, text=nome, value=valor, variable=self.v_origem, command=self._mostrar_panorama).pack(side="left", padx=(0, 12))
        self.lb_recorte = tk.Label(cab, bg=E.BRANCO, fg=E.TEXTO_SUAVE, font=E.F_PEQUENA)
        self.lb_recorte.pack(side="right")
        grade = tk.Frame(c, bg=E.BRANCO)
        grade.pack(fill="both", expand=True, padx=12, pady=(0, 8))
        grade.rowconfigure(1, weight=1)
        self.rankings = {}
        for i, (k, titulo, icone) in enumerate((("cidades", "cidade", "local"), ("categorias", "categoria", "relatorios"))):
            grade.columnconfigure(i, weight=1, uniform="ranking")
            folga = (0, 18) if i == 0 else (18, 0)
            t = tk.Frame(grade, bg=E.BRANCO)
            t.grid(row=0, column=i, sticky="w", padx=folga, pady=(2, 3))
            UI.icone(t, icone, E.TERRACOTA, E.BRANCO, 15).pack(side="left", padx=(0, 7))
            lb = tk.Label(t, bg=E.BRANCO, fg=E.TEXTO, font=E.F_NEGRITO)
            lb.pack(side="left")
            self.rankings[k] = Ranking(grade, lb, titulo)
            self.rankings[k].grid(row=1, column=i, sticky="nsew", padx=folga)

    def _montar_recentes(self, corpo):
        ttk.Label(corpo, text="Buscas recentes", style="Titulo.TLabel").pack(anchor="w", pady=(0, 4))
        quadro, self.tv = E.tabela_com_rolagem(corpo, self.COLUNAS, 3, selectmode="browse")
        quadro.pack(fill="both", expand=True, pady=(0, 10))
        self.tv.bind("<Double-1>", self._abrir)
        self.tv.bind("<Configure>", lambda e: self._mostrar_recentes(), add="+")

    # ------------------------------------------------------------ dados do banco
    def ao_mostrar(self):
        self.empresa, self.pref = emitente.obter(), preferencias()
        self._distribuir_faixa()
        r = leads.resumo()
        total = r["leads"]
        for k, card in self.cards.items():
            card.definir(r[k], "Empresas sem repetição" if k == "leads" else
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
            acesso.exigir("leads.usar")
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
        u = acesso.usuario()
        nome = u["nome"].split()[0] if u else self.pref["nome"] or os.environ.get("USERNAME", "")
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
            nome = "lua" if d["desenho"] == "sol" and not d["dia"] else d["desenho"]
            UI.desenhar(b["canvas"], nome, E.TERRACOTA, b["canvas"].winfo_reqwidth() - 4)
        else:
            v = d["variacao"]
            self.lb_variacao.configure(text="" if v is None else f"{'▲' if v > 0 else '▼' if v < 0 else '■'} {indicadores.num(abs(v))} %",
                                       fg=E.POSITIVO if (v or 0) > 0 else E.NEGATIVO if (v or 0) < 0 else E.TEXTO_SUAVE)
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
        cor, fundo = (E.POSITIVO, E.FUNDO_POSITIVO) if serie[-1] >= serie[0] else (E.NEGATIVO, E.FUNDO_NEGATIVO)
        cv.create_polygon(*xy, xy[-2], alt, xy[0], alt, fill=fundo, outline="")
        cv.create_line(*xy, fill=cor, width=2)
        cv.create_oval(xy[-2] - 3, xy[-1] - 3, xy[-2] + 3, xy[-1] + 3, fill=cor, outline=cor)
