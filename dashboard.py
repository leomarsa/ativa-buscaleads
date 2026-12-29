"""Tela Início: o que fazer hoje, as vendas do mês, o caminho do lead à venda, os leads novos e as buscas recentes.

Os dados e as regras ficam em inicio_dados.py. Clima, hora e dólar vão no topo.
"""
import os
import time
import tkinter as tk
from datetime import date, datetime
from tkinter import font as tkfont
from tkinter import ttk
from zoneinfo import ZoneInfo

import acesso
import busca
import cofre
import database
import emitente
import estilo as E
import funil_dados
import indicadores
import inicio_dados
import leads
import ui_icons as UI
import vendas_dados
from campanhas import qtd
from componentes import dia_hora, painel, simplificar
from funil import encurtar
from funil_janelas import Ficha, JanelaContato
from painel_ui import AreaRolavel
from responsive_layout import tooltip
from sobre import Link
from tarefa import Tarefa
from vendas import inteiro
from vendas_janelas import JanelaReceber

DIAS = ("Segunda-feira", "Terça-feira", "Quarta-feira", "Quinta-feira", "Sexta-feira", "Sábado", "Domingo")
MESES = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro")
PADROES = {"clima": "1", "hora": "1", "dolar": "1", "nome": "", "cidade": "", "uf": "", "fuso": "", "fonte_dolar": "awesomeapi",
           "int_clima": "30", "int_dolar": "15", "linhas": "8"}
LINHA = "#ECEAE4"
MAX_PENDENCIAS = 40


def preferencias() -> dict:
    """Configurações da tela. Intervalos de clima e dólar em minutos."""
    return {k: database.obter_config("dashboard_" + k, v) for k, v in PADROES.items()}


def salvar_preferencias(valores: dict):
    database.salvar_configs({"dashboard_" + k: v for k, v in valores.items()})


def milhar(n: int) -> str:
    return f"{n:,}".replace(",", ".")


# ------------------------------------------------------------ peças
def texto(pai, conteudo="", fonte=E.F_NORMAL, cor=E.TEXTO, **kw):
    return tk.Label(pai, text=conteudo, font=fonte, fg=cor, bg=pai["bg"], bd=0, pady=0, anchor="w", justify="left", **kw)


class Cortado(tk.Label):
    """Rótulo de uma linha que termina em reticências quando falta largura."""

    def __init__(self, pai, conteudo, fonte, cor):
        super().__init__(pai, font=fonte, fg=cor, bg=pai["bg"], bd=0, pady=0, anchor="w", width=1)
        self._inteiro, self._fonte = conteudo, tkfont.Font(self, fonte)
        self.bind("<Configure>", lambda e: self._caber())

    def definir(self, conteudo, cor):
        self._inteiro = conteudo
        self.configure(fg=cor)
        self._caber()

    def _caber(self):
        self.configure(text=encurtar(self._inteiro, self._fonte, self.winfo_width() - 2))


def cartao(pai, titulo="", link="", acao=None):
    """(cartão, corpo, cabeçalho): título à esquerda e link à direita."""
    c = painel(pai)
    dentro = tk.Frame(c, bg=E.BRANCO)
    dentro.pack(fill="both", expand=True, padx=14, pady=(7, 8))
    cab = tk.Frame(dentro, bg=E.BRANCO)
    cab.pack(fill="x")
    if titulo:
        cab.titulo = texto(cab, titulo, E.F_TITULO)
        cab.titulo.pack(side="left")
    if link:
        Link(cab, link, acao, E.TERRACOTA, E.F_NEGRITO).pack(side="right")
    corpo = tk.Frame(dentro, bg=E.BRANCO)
    corpo.pack(fill="both", expand=True, pady=(4, 0))
    return c, corpo, cab


class Ranking(tk.Canvas):
    """Lista com nome, barra e quantidade. Mostra até 10 itens, em duas colunas quando falta altura e sobra largura."""

    ALTURA = 21

    def __init__(self, pai):
        self.escala = UI.escala(pai)
        super().__init__(pai, bg=E.BRANCO, highlightthickness=0, bd=0, height=round(self.ALTURA * self.escala) * 3, width=100)
        self.dados = []
        self.bind("<Configure>", lambda e: self._desenhar())

    def definir(self, dados):
        self.dados = dados
        self._desenhar()

    def _desenhar(self):
        self.delete("all")
        larg, alt, s = self.winfo_width(), self.winfo_height(), self.escala
        if larg < 50:
            return
        if not self.dados:
            self.create_text(larg / 2, alt / 2, text="Faça uma busca para ver os números.", fill=E.TEXTO_SUAVE, font=E.F_NORMAL)
            return
        linhas = max(1, int(alt / (self.ALTURA * s)))
        colunas = 2 if len(self.dados) > linhas and larg > 520 * s else 1
        itens = self.dados[:min(10, linhas * colunas)]
        linhas = min(linhas, 5 if colunas == 2 else 10)
        linha, vao = min(alt / linhas, 30 * s), 32 * s
        cada, fonte = (larg - vao * (colunas - 1)) / colunas, tkfont.Font(self, E.F_NORMAL)
        self._barras = []               # o Tk apaga a imagem sem referência
        for i, (nome, n) in enumerate(itens):
            x, y = (i // linhas) * (cada + vao), linha * (i % linhas + .5)
            x0, x1 = x + max(110 * s, cada * .42), x + cada - 48 * s
            self.create_text(x, y, text=encurtar(nome, fonte, x0 - x - 12 * s), anchor="w", fill=E.TEXTO, font=E.F_NORMAL)
            self._barras.append(UI.trilha(self, max(10, round(x1 - x0)), round(6 * s), n / self.dados[0][1], E.LARANJA_ATIVA, E.MARFIM_ESCURO))
            self.create_image(x0, y, image=self._barras[-1], anchor="w")
            self.create_text(x + cada - 2, y, text=milhar(n), anchor="e", fill=E.TEXTO, font=E.F_NEGRITO)


class Semanas(tk.Canvas):
    """Colunas com os leads novos de cada semana."""

    def __init__(self, pai):
        super().__init__(pai, bg=E.BRANCO, highlightthickness=0, bd=0, width=100, height=round(90 * UI.escala(pai)))
        self.dados = []
        self.bind("<Configure>", lambda e: self._desenhar())

    def definir(self, dados):
        self.dados = dados
        self._desenhar()

    def _desenhar(self):
        from PIL import Image, ImageDraw, ImageTk
        self.delete("all")
        larg, alt, s = self.winfo_width(), self.winfo_height(), UI.escala(self)
        if larg < 50 or not self.dados:
            return
        maior = max(n for _, n in self.dados)
        if not maior:
            self.create_text(larg / 2, alt / 2, text="Nenhum lead novo nas últimas semanas.", fill=E.TEXTO_SUAVE, font=E.F_NORMAL)
            return
        rotulo = tkfont.Font(self, E.F_PEQUENA).metrics("linespace")
        base, cada, coluna = alt - rotulo - 3, larg / len(self.dados), round(24 * s)
        espaco = base - rotulo - 6
        self.create_line(0, base, larg, base, fill=E.BORDA)
        self._barras = []               # o Tk apaga a imagem sem referência
        for i, (dia, n) in enumerate(self.dados):
            x, h = cada * (i + .5), max(2, round(espaco * n / maior)) if n else 0
            if h:
                img = Image.new("RGB", (coluna * 3, h * 3), E.BRANCO)
                ImageDraw.Draw(img).rounded_rectangle((0, 0, coluna * 3 - 1, h * 3 + 12 * s), 12 * s, fill=E.LARANJA_ATIVA)
                self._barras.append(ImageTk.PhotoImage(img.resize((coluna, h), Image.Resampling.LANCZOS), master=self))
                self.create_image(x, base, image=self._barras[-1], anchor="s")
            self.create_text(x, base - h - 1, text=milhar(n), anchor="s", fill=E.TEXTO, font=E.F_NEGRITO_PEQUENA)
            self.create_text(x, alt, text=dia, anchor="s", fill=E.TEXTO_SUAVE, font=E.F_PEQUENA)


class Abas(tk.Frame):
    """Abas para usar dentro de um cartão branco."""

    def __init__(self, pai, opcoes, ao_mudar):
        super().__init__(pai, bg=E.BRANCO)
        self.atual, self.ao_mudar, self.partes = opcoes[0][0], ao_mudar, {}
        for chave, nome in opcoes:
            f = tk.Frame(self, bg=E.BRANCO)
            f.pack(side="left", padx=(0, 18))
            lb = tk.Label(f, text=nome, bg=E.BRANCO, bd=0, cursor="hand2", takefocus=1, highlightthickness=1, highlightbackground=E.BRANCO, highlightcolor=E.TERRACOTA)
            lb.pack()
            traco = tk.Frame(f, height=2)
            traco.pack(fill="x", pady=(2, 0))
            self.partes[chave] = lb, traco
            for evento in ("<Button-1>", "<Return>", "<space>"):
                lb.bind(evento, lambda e, c=chave: self.escolher(c))
        self._pintar()

    def _pintar(self):
        for chave, (lb, traco) in self.partes.items():
            ativa = chave == self.atual
            lb.configure(font=E.F_NEGRITO if ativa else E.F_NORMAL, fg=E.TEXTO if ativa else E.TEXTO_SUAVE)
            traco.configure(bg=E.TERRACOTA if ativa else E.BRANCO)

    def escolher(self, chave):
        self.atual = chave
        self._pintar()
        self.ao_mudar()


class Ambiente(tk.Frame):
    """Clima ou dólar no topo: valor, uma linha de apoio e, ao passar o mouse, os detalhes. Um clique atualiza."""

    def __init__(self, pai, icone, atualizar):
        super().__init__(pai, bg=E.FUNDO, cursor="hand2")
        lado = round(24 * UI.escala(self))
        self.cv = tk.Canvas(self, width=lado + 4, height=lado + 4, bg=E.FUNDO, highlightthickness=0)
        self.cv.grid(row=0, column=0, rowspan=2, padx=(0, 6))
        self.icone(icone)
        self.valor, self.variacao = texto(self, "", E.fonte_titulo(13)), texto(self, "", E.F_PEQUENA)
        self.apoio = texto(self, "", E.F_PEQUENA, E.TEXTO_SUAVE)
        self.valor.grid(row=0, column=1, sticky="w")
        self.variacao.grid(row=0, column=2, sticky="w", padx=(5, 0))
        self.apoio.grid(row=1, column=1, columnspan=2, sticky="w")
        self.detalhe = ""
        for w in (self, *self.winfo_children()):
            w.bind("<Button-1>", lambda e: atualizar())
            tooltip(w, lambda: self.detalhe)

    def icone(self, nome):
        UI.desenhar(self.cv, nome, E.TEXTO_SUAVE, self.cv.winfo_reqwidth() - 4)


# ------------------------------------------------------------ tela
class TelaDashboard(ttk.Frame):
    COLUNAS = (("data", "Data", 120, "w"), ("tipo", "Tipo ou nome", 170, "w"), ("local", "Local", 160, "w"),
               ("situacao", "Situação", 90, "w"), ("leads", "Leads", 60, "e"), ("novos", "Novos", 60, "e"))

    def __init__(self, pai, app):
        super().__init__(pai)
        self.app, self.recentes, self._pendencias, self._dia, self.passos = app, [], None, None, []
        self.so_ultima = False
        self.fontes = {k: {"dados": None, "erro": "", "quando": 0, "ocupada": False} for k in ("clima", "dolar")}
        area = AreaRolavel(self)
        area.pack(fill="both", expand=True)
        c = self.corpo = area.corpo
        c.columnconfigure(0, weight=195, uniform="lado")
        c.columnconfigure(1, weight=100, uniform="lado")
        self._montar_topo()
        self._montar_guia()
        self._montar_hoje()
        self._montar_vendas()
        self._montar_caminho()
        self._montar_leads()
        self.q_vazio = painel(c)
        f = tk.Frame(self.q_vazio, bg=E.BRANCO)
        f.pack(expand=True, pady=14)
        texto(f, "Suas vendas e buscas recentes aparecem aqui", E.F_TITULO).pack()
        texto(f, "Assim que houver a primeira busca ou o primeiro orçamento.", E.F_NORMAL, E.TEXTO_SUAVE).pack()
        self._tique()

    # ------------------------------------------------------------ montagem
    def _montar_topo(self):
        topo = ttk.Frame(self.corpo)
        topo.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 10))
        f = ttk.Frame(topo)
        f.pack(side="left")
        self.lb_saudacao = ttk.Label(f, font=E.F_PAGINA)
        self.lb_saudacao.pack(anchor="w")
        self.lb_data = ttk.Label(f, style="Suave.TLabel")
        self.lb_data.pack(anchor="w")
        self.bt_buscar = UI.botao(ttk.Button(topo, text="Buscar leads", style="Accent.TButton", command=lambda: self.app.mostrar("buscar")), "buscar", E.BRANCO)
        self.bt_buscar.pack(side="right", padx=(8, 0))
        self.bt_config = UI.botao(ttk.Button(topo, width=0, command=lambda: self.app.configurar("dashboard")), "config", E.TEXTO)
        tooltip(self.bt_config, "Configurar esta tela")
        if acesso.pode_tela("config"):
            self.bt_config.pack(side="right", padx=(8, 0))
        self.ambiente = {"dolar": Ambiente(topo, "dolar", lambda: self._consultar("dolar")), "clima": Ambiente(topo, "nuvem", lambda: self._consultar("clima"))}

    def _montar_guia(self):
        self.q_guia, corpo, cab = cartao(self.corpo, "Comece por aqui", "Ocultar", self._ocultar_guia)
        self.lb_guia = texto(cab, "", E.F_NORMAL, E.TEXTO_SUAVE)
        self.lb_guia.pack(side="left", padx=(10, 0))
        self.f_guia = corpo

    def _montar_hoje(self):
        self.q_hoje, corpo, cab = cartao(self.corpo, "Para hoje")
        self.lb_total = texto(cab, "", E.F_NORMAL, E.TEXTO_SUAVE)
        self.lb_total.pack(side="left", padx=(10, 0))
        self.lb_amanha = texto(cab, "", E.F_NORMAL, E.TEXTO_SUAVE)
        self.lb_amanha.pack(side="right")
        self.lista = AreaRolavel(corpo, E.BRANCO)
        self.lista.canvas.configure(width=200, height=round(130 * UI.escala(self)))
        self.lista.pack(fill="both", expand=True)
        self.lista.corpo.columnconfigure(0, weight=1)

    def _montar_vendas(self):
        self.q_vendas, corpo, cab = cartao(self.corpo, "Vendas", "Abrir vendas", lambda: self.app.mostrar("vendas"))
        self.lb_vendas, self.numeros = cab.titulo, {}
        corpo.columnconfigure(0, weight=1)
        for i, (k, nome) in enumerate((("mes", "Vendido"), ("receber", "A receber"), ("orcamentos", "Orçamentos em aberto"))):
            corpo.rowconfigure(i, weight=1)
            f = tk.Frame(corpo, bg=E.BRANCO)
            f.grid(row=i, column=0, sticky="nsew")
            if i:
                tk.Frame(f, bg=LINHA, height=1).pack(fill="x")
            dentro = tk.Frame(f, bg=E.BRANCO)
            dentro.pack(fill="x", expand=True)
            texto(dentro, nome, E.F_NORMAL, E.TEXTO_SUAVE).pack(anchor="w")
            linha = tk.Frame(dentro, bg=E.BRANCO)
            linha.pack(fill="x")
            valor, apoio = texto(linha, "", E.F_NUMERO), Cortado(linha, "", E.F_PEQUENA, E.TEXTO_SUAVE)
            valor.pack(side="left")
            apoio.pack(side="left", fill="x", expand=True, padx=(9, 0), anchor="s", pady=(0, 3))
            self.numeros[k] = valor, apoio
            if k == "mes":
                self.barra_meta = ttk.Progressbar(dentro, style="Progresso.Horizontal.TProgressbar", maximum=100)

    def _montar_caminho(self):
        self.q_caminho, corpo, _ = cartao(self.corpo, "Do lead à venda", "Abrir funil", lambda: self.app.mostrar("funil"))
        self.etapas = []
        for i in range(len(funil_dados.ETAPAS) + 2):
            corpo.columnconfigure(i, weight=1, uniform="etapa")
            f = tk.Frame(corpo, bg=E.BRANCO)
            f.grid(row=0, column=i, sticky="nsew")
            if i:
                tk.Frame(f, bg=LINHA, width=1).pack(side="left", fill="y", padx=(0, 12))
            valor = texto(f, "", E.F_NUMERO)
            valor.pack(anchor="w")
            nome = texto(f, "", E.F_NORMAL, E.TEXTO_SUAVE)
            nome.pack(anchor="w")
            self.etapas.append((valor, nome))

    def _montar_leads(self):
        baixo = self.q_leads = ttk.Frame(self.corpo)
        baixo.columnconfigure(0, weight=100, uniform="baixo")
        baixo.columnconfigure(1, weight=195, uniform="baixo")
        baixo.rowconfigure(0, weight=1)
        c, corpo, cab = cartao(baixo, "Leads novos")
        c.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        texto(cab, "por semana", E.F_NORMAL, E.TEXTO_SUAVE).pack(side="right")
        self.semanas = Semanas(corpo)
        self.semanas.pack(fill="both", expand=True)
        c, corpo, cab = cartao(baixo)
        c.grid(row=0, column=1, sticky="nsew")
        self.abas = Abas(cab, (("buscas", "Buscas recentes"), ("cidades", "Leads por cidade"), ("categorias", "Leads por categoria")), self._mostrar_aba)
        self.abas.pack(side="left")
        self.lk_lado = Link(cab, "", self._lado, E.TERRACOTA, E.F_NEGRITO)
        self.lk_lado.pack(side="right", anchor="n")
        corpo.columnconfigure(0, weight=1)
        corpo.rowconfigure(0, weight=1)
        self.q_tabela, self.tv = E.tabela_com_rolagem(corpo, self.COLUNAS, 3, ("situacao",), moldura=False, selectmode="browse")
        self.tv.bind("<Double-1>", self._abrir_busca)
        self.tv.bind("<Configure>", lambda e: self._mostrar_recentes(), add="+")
        self.ranking = Ranking(corpo)

    def _distribuir(self):
        """Mostra os quadros que o perfil alcança. Os da mesma linha dividem a largura."""
        c, guia = self.corpo, bool(self.passos)
        agenda = not guia and any(acesso.pode_tela(t) for t in ("funil", "vendas", "agente"))
        vendas = not guia and acesso.pode_tela("vendas")
        funil = acesso.pode_tela("funil")
        captar = acesso.pode_tela("historico") and (not guia or leads.totais()["leads"] > 0)
        for q in (self.q_guia, self.q_hoje, self.q_vendas, self.q_caminho, self.q_leads, self.q_vazio):
            q.grid_forget()
        if guia:
            self.q_guia.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=(0, 10))
        if agenda:
            self.q_hoje.grid(row=1, column=0, columnspan=1 if vendas else 2, sticky="nsew", pady=(0, 10), padx=(0, 10 if vendas else 0))
        if vendas:
            self.q_vendas.grid(row=1, column=1, sticky="nsew", pady=(0, 10))
        if funil:
            self.q_caminho.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(0, 10))
        if captar or guia:
            (self.q_leads if captar else self.q_vazio).grid(row=3, column=0, columnspan=2, sticky="nsew", pady=(0, 10))
        c.rowconfigure(1, weight=2 if agenda else 0)
        c.rowconfigure(3, weight=1)
        # um botão principal por vez: no guia, ele fica no passo da vez
        if acesso.pode_tela("buscar") and not guia:
            if not self.bt_buscar.winfo_manager():
                self.bt_buscar.pack(side="right", padx=(8, 0), before=next((w for w in self.bt_buscar.master.pack_slaves() if w is not self.lb_saudacao.master), None))
        else:
            self.bt_buscar.pack_forget()
        for k in ("dolar", "clima"):
            self.ambiente[k].pack_forget()
        for k in ("dolar", "clima"):
            if self.pref[k] == "1":
                self.ambiente[k].pack(side="right", padx=(18, 6))

    # ------------------------------------------------------------ dados do banco
    def ao_mostrar(self):
        self.empresa, self.pref, self._dia = emitente.obter(), preferencias(), date.today()
        self.passos = inicio_dados.passos()
        self._distribuir()
        if self.passos:
            self._mostrar_guia()
        else:
            self._mostrar_pendencias()
        if acesso.pode_tela("vendas"):
            self._mostrar_vendas()
        if acesso.pode_tela("funil"):
            for (valor, nome), (rotulo, n, _) in zip(self.etapas, inicio_dados.caminho()):
                valor.configure(text=milhar(n), fg=E.POSITIVO if n and rotulo.startswith("Ganhas") else E.TEXTO)
                nome.configure(text=rotulo)
        if acesso.pode_tela("historico"):
            self.semanas.definir(inicio_dados.leads_por_semana())
            self.recentes = leads.buscas()
            self._mostrar_aba()
        self._saudar()
        local = self._local()
        if self.fontes["clima"].get("origem") != local:      # a cidade mudou
            self.fontes["clima"].update(dados=None, erro="", quando=0, origem=local)
        if self.fontes["dolar"].get("origem") != self.pref["fonte_dolar"]:
            self.fontes["dolar"].update(quando=0, origem=self.pref["fonte_dolar"])
        for k in self.fontes:
            self._mostrar_fonte(k)
        self._consultar_vencidas()

    def _mostrar_guia(self):
        for w in self.f_guia.winfo_children():
            w.destroy()
        feitos, da_vez = sum(p["feito"] for p in self.passos), next((p for p in self.passos if not p["feito"]), None)
        self.lb_guia.configure(text=f"{feitos} de {len(self.passos)} passos feitos")
        self.f_guia.columnconfigure(1, weight=1)
        lado = round(38 * UI.escala(self))
        for i, p in enumerate(self.passos):
            tk.Frame(self.f_guia, bg=LINHA, height=1).grid(row=2 * i, column=0, columnspan=3, sticky="ew")
            if p["feito"]:
                UI.icone(self.f_guia, "ok", E.POSITIVO, E.BRANCO, 21).grid(row=2 * i + 1, column=0)
            else:
                texto(self.f_guia, str(i + 1), E.fonte_titulo(16), E.TERRACOTA).grid(row=2 * i + 1, column=0)
            self.f_guia.columnconfigure(0, minsize=lado)
            f = tk.Frame(self.f_guia, bg=E.BRANCO)
            f.grid(row=2 * i + 1, column=1, sticky="ew", padx=(8, 12), pady=7)
            Cortado(f, p["titulo"], E.F_NEGRITO, E.TEXTO).pack(fill="x")
            Cortado(f, p["detalhe"], E.F_PEQUENA, E.TEXTO_SUAVE).pack(fill="x")
            abrir = lambda t=p["tipo"]: self._ir(t)     # noqa: E731
            if p["feito"]:
                w = texto(self.f_guia, "Feito", E.F_NORMAL, E.TEXTO_SUAVE)
            elif p is da_vez:
                w = ttk.Button(self.f_guia, text=p["botao"], style="Accent.TButton", command=abrir)
            else:
                w = Link(self.f_guia, p["botao"], abrir, E.TERRACOTA, E.F_NEGRITO)
            w.grid(row=2 * i + 1, column=2, sticky="e")

    def _ocultar_guia(self):
        inicio_dados.ocultar_passos()
        self.ao_mostrar()

    def _mostrar_pendencias(self):
        p = inicio_dados.pendencias()
        if p == self._pendencias:
            return
        self._pendencias = p
        self.lb_total.configure(text=qtd(p["total"], "pendência", "pendências") if p["total"] else "")
        self.lb_amanha.configure(text=f"Amanhã: {qtd(p['amanha'], 'ação', 'ações')}" if p["amanha"] else "")
        pai = self.lista.corpo
        for w in pai.winfo_children():
            w.destroy()
        for i in range(pai.grid_size()[1]):
            pai.rowconfigure(i, weight=0, uniform="")
        itens = p["itens"][:MAX_PENDENCIAS]
        for i, item in enumerate(itens):
            pai.rowconfigure(i, weight=1, uniform="linha")
            self._linha(pai, item).grid(row=i, column=0, sticky="nsew")
        fim = len(itens)
        if len(p["itens"]) > fim:
            texto(pai, f"Mais {len(p['itens']) - fim}. Resolva as primeiras para ver as próximas.", E.F_PEQUENA, E.TEXTO_SUAVE).grid(row=fim, column=0, sticky="w", pady=6)
        elif not itens:
            f = tk.Frame(pai, bg=E.BRANCO)
            f.grid(row=0, column=0)
            pai.rowconfigure(0, weight=1)
            texto(f, "Nada pendente para hoje", E.F_TITULO).pack()
            texto(f, "As próximas ações do funil, os recebimentos e as entregas aparecem aqui no dia certo.", E.F_NORMAL, E.TEXTO_SUAVE).pack()
        elif fim < 5:
            pai.rowconfigure(fim, weight=5 - fim)       # poucas linhas ficam no alto, sem se espalhar
        self.lista._agendar_ajuste()

    def _linha(self, pai, item):
        s, tarde = UI.escala(self), item["dias"] > 0
        f = tk.Frame(pai, bg=E.BRANCO)
        f.columnconfigure(2, weight=1)
        f.rowconfigure(1, weight=1)
        tk.Frame(f, bg=LINHA, height=1).grid(row=0, column=0, columnspan=4, sticky="ew")
        f.columnconfigure(0, minsize=round(112 * s))
        texto(f, item["quando"], E.fonte_titulo(11), E.NEGATIVO if tarde else E.TEXTO).grid(row=1, column=0, sticky="w")
        UI.icone(f, item["icone"], E.NEGATIVO if tarde else E.TERRACOTA, E.BRANCO, 18).grid(row=1, column=1, padx=(0, 12))
        meio = tk.Frame(f, bg=E.BRANCO)
        meio.grid(row=1, column=2, sticky="ew", pady=2)
        Cortado(meio, item["titulo"], E.F_NEGRITO, E.TEXTO).pack(fill="x")
        Cortado(meio, item["detalhe"], E.F_PEQUENA, E.TEXTO_SUAVE).pack(fill="x")
        f.link = Link(f, item["botao"], lambda: self._ir(item["tipo"], item["alvo"]), E.TERRACOTA, E.F_NEGRITO)
        f.link.grid(row=1, column=3, sticky="e", padx=(12, 2))
        return f

    def _mostrar_vendas(self):
        v = inicio_dados.vendas_do_mes()
        self.lb_vendas.configure(text=f"{'Vendas' if v['todos'] else 'Minhas vendas'} em {MESES[self._dia.month - 1]}")
        apoio = {"mes": qtd(v["mes"]["n"], "venda", "vendas"), "receber": f"{inteiro(v['atrasado'])} em atraso" if v["atrasado"] else "nada em atraso" if v["receber"]["valor"] else "",
                 "orcamentos": qtd(v["orcamentos"]["n"], "orçamento", "orçamentos")}
        if v["meta"]:
            pct = 100 * v["mes"]["valor"] / v["meta"]
            apoio["mes"] = f"{int(pct)}% da meta de {inteiro(v['meta'])}"
            self.barra_meta.configure(value=min(100, pct))
            self.barra_meta.pack(fill="x", pady=(3, 2))
        else:
            self.barra_meta.pack_forget()
        for k, (valor, lb) in self.numeros.items():
            valor.configure(text=inteiro(v[k]["valor"]))
            lb.definir(apoio[k], E.NEGATIVO if k == "receber" and v["atrasado"] else E.TEXTO_SUAVE)

    def _mostrar_aba(self):
        aba = self.abas.atual
        self.lk_lado.configure(text="Ver histórico" if aba == "buscas" else "Ver todos os leads" if self.so_ultima else "Ver só a última busca")
        if aba == "buscas":
            self.ranking.grid_remove()
            self.q_tabela.grid(row=0, column=0, sticky="nsew")
            return self._mostrar_recentes()
        self.q_tabela.grid_remove()
        self.ranking.grid(row=0, column=0, sticky="nsew")
        ultima = next((b["id"] for b in self.recentes if b["encontrados"]), None) if self.so_ultima else None
        self.ranking.definir(leads.ranking(ultima)[aba])

    def _lado(self):
        if self.abas.atual == "buscas":
            return self.app.mostrar("historico")
        self.so_ultima = not self.so_ultima
        self._mostrar_aba()

    def _mostrar_recentes(self):
        """Só as linhas que cabem: a lista completa fica no Histórico."""
        altura = int(ttk.Style(self).lookup("Treeview", "rowheight"))
        cabem = min(int(preferencias()["linhas"]), max(2, (self.tv.winfo_height() - round(altura * 1.1)) // altura))
        self.tv.delete(*self.tv.get_children())
        for n, b in enumerate(self.recentes[:cabem]):
            self.tv.insert("", "end", iid=str(b["id"]), tags=("impar" if n % 2 else "par",), values=(
                dia_hora(b["criada_em"]), b["tipo"], f"{b['cidade']} - {b['uf']}", b["situacao"], b["encontrados"], b["novos"]))

    def _abrir_busca(self, ev):
        iid = self.tv.identify_row(ev.y)
        if iid and self.tv.identify_region(ev.x, ev.y) == "cell":
            acesso.exigir("leads.usar")
            historico = self.app.tela("historico")
            historico.ao_mostrar()
            historico.tv.selection_set(iid)
            historico.ver()

    # ------------------------------------------------------------ atalhos
    def _ir(self, tipo, alvo=None):
        """Abre o que resolve a pendência. Contato, ficha e recebimento abrem aqui mesmo, sem trocar de tela."""
        try:
            if tipo == "contato":
                o = funil_dados.obter(alvo)
                if not o["desfecho"]:
                    return self._janela(JanelaContato, o)
            elif tipo == "ficha":
                return Ficha(self, self.app, funil_dados.obter(alvo))
            elif tipo == "receber":
                return self._janela(JanelaReceber, alvo, alvo["cliente"], alvo["numero_pedido"])
            elif tipo == "pedido":
                vendas_dados.obter(alvo)                    # avisa se ele não existe mais, antes de trocar de tela
                self.app.mostrar("vendas")
                return self.app.tela("vendas").abrir(alvo)
            elif tipo in ("aprovar", "respostas"):
                self.app.mostrar("agente")
                return self.app.tela("agente").nb.select(1 if tipo == "aprovar" else 2)
            elif tipo == "emitente":
                return self.app.configurar("emitente")
            else:
                return self.app.mostrar(tipo)
        except (funil_dados.ErroFunil, vendas_dados.ErroVenda) as exc:
            E.erro(self, str(exc), "Início")
        self.app.dados_alterados()

    def _janela(self, classe, *args):
        j = classe(self, *args)
        self.wait_window(j)
        if j.mudou:
            self.app.dados_alterados()

    # ------------------------------------------------------------ hora, clima e dólar
    def _agora(self) -> datetime:
        fuso = self.pref["fuso"]
        return datetime.now(ZoneInfo(fuso)) if fuso else datetime.now().astimezone()

    def _saudar(self):
        agora = self._agora()
        saudacao = "Bom dia" if 5 <= agora.hour < 12 else "Boa tarde" if 12 <= agora.hour < 18 else "Boa noite"
        u = acesso.usuario()
        nome = u["nome"].split()[0] if u else self.pref["nome"] or os.environ.get("USERNAME", "")
        self.lb_saudacao.configure(text=f"{saudacao}{', ' + nome if nome else ''}")
        hora = f", {agora:%H:%M}" if self.pref["hora"] == "1" else ""
        self.lb_data.configure(text=f"{DIAS[agora.weekday()]}, {agora.day} de {MESES[agora.month - 1]} de {agora.year}{hora}")

    def _tique(self):
        if self.winfo_ismapped():
            if self._dia != date.today():
                self.ao_mostrar()                           # virou o dia com o programa aberto
            self._saudar()
            self._consultar_vencidas()
        E.agendar(self, 5000, self._tique)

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
        self.ambiente[k].apoio.configure(text="Atualizando…")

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
        f, a = self.fontes[k], self.ambiente[k]
        d, cidade = f["dados"], self.fontes["clima"]["origem"][0]
        nome = f"Clima em {cidade}" if k == "clima" else d["titulo"] if d else "Dólar (USD/BRL)"
        a.valor.configure(text=d["valor"] if d else "—")
        apoio = cidade.split("/")[0] + (f", máx {d['maxima']}" if d else "") if k == "clima" else d["curto"] if d else "Dólar"
        a.apoio.configure(text=apoio + (" · sem conexão" if f["erro"] and not d else ""))
        a.detalhe = "\n".join(t for t in (nome, d and d["detalhe"], f["erro"] and f"Falha ao atualizar. {f['erro']}", d and f"{d['fonte']}, às {d['hora']}",
                                          "Clique para atualizar") if t)
        if k == "clima":
            a.icone("nuvem" if not d else "lua" if d["desenho"] == "sol" and not d["dia"] else d["desenho"])
        else:
            v = d and d["variacao"]
            a.variacao.configure(text="" if v is None else f"{'▲' if v > 0 else '▼' if v < 0 else '■'} {indicadores.num(abs(v))}%",
                                 fg=E.POSITIVO if (v or 0) > 0 else E.NEGATIVO if (v or 0) < 0 else E.TEXTO_SUAVE)
