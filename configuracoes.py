"""Tela Configurações: abas Geral, Emitente, Dashboard e Backup e migração."""
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, ttk
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import acesso
import backup
import busca
import cofre
import dashboard
import database
import emitente
import estilo as E
import paths
from componentes import cabecalho, data_br, quebrar, secao
from painel_ui import AreaRolavel
from responsive_layout import MODOS
from tarefa import Tarefa
from telas import CaixaSugestoes

FUSOS = ("America/Noronha", "America/Sao_Paulo", "America/Bahia", "America/Fortaleza", "America/Recife", "America/Maceio",
         "America/Belem", "America/Araguaina", "America/Cuiaba", "America/Campo_Grande", "America/Manaus", "America/Porto_Velho",
         "America/Boa_Vista", "America/Rio_Branco")
FUSO_PC = "Fuso do computador"


def campo(pai, linha, coluna, rotulo, var, largura=20, span=1):
    ttk.Label(pai, text=rotulo).grid(row=linha, column=coluna, sticky="w", padx=(0, 8), pady=3)
    e = ttk.Entry(pai, textvariable=var, width=largura)
    e.grid(row=linha, column=coluna + 1, columnspan=span, sticky="ew", padx=(0, 12), pady=3)
    return e


class TelaConfig(ttk.Frame):
    def __init__(self, pai, app):
        super().__init__(pai)
        cabecalho(self, "Configurações", "Dados da empresa, Dashboard, exportação e cópias de segurança.").pack(fill="x", pady=(0, 8))
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, pady=(0, 8))
        self.abas = {}
        for chave, titulo, classe in (("geral", "Geral", AbaGeral), ("emitente", "Emitente", AbaEmitente),
                                      ("dashboard", "Dashboard", AbaDashboard), ("backup", "Backup e migração", AbaBackup)):
            if chave == "backup" and not acesso.pode("sistema.backup"):
                continue
            area = AreaRolavel(self.nb)
            self.nb.add(area, text=titulo)
            self.abas[chave] = classe(area.corpo, app)
            self.abas[chave].pack(fill="both", expand=True)

    def abrir(self, chave):
        self.nb.select(list(self.abas).index(chave))


class AbaGeral(ttk.Frame):
    def __init__(self, pai, app):
        super().__init__(pai, padding=(0, 10, 0, 0))
        self.v_pasta = tk.StringVar(value=database.obter_config("pasta_exportacao") or str(paths.subpasta("exports")))
        f = self._secao("Pasta de exportação", "Pasta sugerida ao exportar CSV e Excel.")
        ttk.Entry(f, textvariable=self.v_pasta, state="readonly", width=60).pack(side="left", fill="x", expand=True)
        ttk.Button(f, text="Escolher…", command=self._pasta).pack(side="left", padx=4)
        ttk.Button(f, text="Abrir", command=lambda: E.abrir_no_sistema(self.v_pasta.get())).pack(side="left")
        if acesso.pode("sistema.backup"):
            f = self._secao("Cópia rápida do banco", "Salva uma cópia do banco de dados na pasta data\\backups.")
            ttk.Button(f, text="Fazer cópia agora", style="Accent.TButton", command=app.backup).pack(side="left")
            ttk.Button(f, text="Abrir pasta de backups", command=lambda: E.abrir_no_sistema(str(paths.subpasta("backups")))).pack(
                side="left", padx=4)
        lado = ttk.Frame(self)
        lado.pack(fill="x")
        lado.columnconfigure((0, 1), weight=1, uniform="lado")
        f = self._secao("Densidade visual", "Tamanho de textos, botões e linhas das tabelas.", lado, 0)
        v = tk.StringVar(value=app.layout.modo)
        cb = ttk.Combobox(f, textvariable=v, values=MODOS, state="readonly", width=16)
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda e: app.layout.escolher(v.get()))
        f = self._secao("Robô do Copiloto IA", "Fica no menu e avisa quando uma busca ou uma tarefa termina.", lado, 1)
        self.v_mascote = tk.BooleanVar(self, app.mascote.visivel())
        ttk.Checkbutton(f, text="Mostrar o robô no menu", variable=self.v_mascote, command=lambda: (
            database.salvar_config("mascote", int(self.v_mascote.get())), app.mascote.atualizar())).pack(side="left")
        self.bind("<Map>", lambda e: self.v_mascote.set(app.mascote.visivel()))     # também pode ser ocultado pelo menu dele

    def _secao(self, titulo, texto, pai=None, coluna=0):
        """pai e coluna: para pôr duas seções lado a lado."""
        c, corpo = secao(pai or self, titulo)
        if pai:
            c.grid(row=0, column=coluna, sticky="nsew", padx=(0, 5) if coluna == 0 else (5, 0), pady=(0, 10))
        else:
            c.pack(fill="x", pady=(0, 10))
        tk.Label(corpo, text=texto, font=E.F_PEQUENA, bg=E.BRANCO, fg=E.TEXTO_SUAVE).pack(anchor="w")
        f = tk.Frame(corpo, bg=E.BRANCO)
        f.pack(fill="x", pady=(6, 0))
        return f

    def _pasta(self):
        pasta = filedialog.askdirectory(parent=self, initialdir=self.v_pasta.get(), title="Pasta de exportação")
        if pasta:
            self.v_pasta.set(pasta)
            database.salvar_config("pasta_exportacao", pasta)


class AbaEmitente(ttk.Frame):
    def __init__(self, pai, app):
        super().__init__(pai, padding=(0, 10, 0, 0))
        self.app = app
        self.v = {c: tk.StringVar(self, value=v) for c, v in emitente.obter().items()}
        c, f = secao(self, "Identificação e contato")
        c.pack(fill="x")
        f.columnconfigure((1, 3), weight=1)
        self.bt_cnpj, self.lb_cnpj = self._consulta(f, "CNPJ", "cnpj", "Buscar CNPJ", emitente.consultar_cnpj)
        campo(f, 1, 0, "Razão social", self.v["razao_social"], span=3)
        campo(f, 2, 0, "Nome fantasia", self.v["nome_fantasia"], span=3)
        for linha, (a, rot_a, b, rot_b) in enumerate((
                ("email", "E-mail", "telefone", "Telefone"),
                ("inscricao_estadual", "Inscrição estadual", "inscricao_municipal", "Inscrição municipal"),
                ("site", "Site", "cnae_fiscal", "CNAE principal")), 3):
            campo(f, linha, 0, rot_a, self.v[a])
            campo(f, linha, 2, rot_b, self.v[b])
        c, f = secao(self, "Endereço da sede")
        c.pack(fill="x", pady=(10, 0))
        f.columnconfigure((1, 3), weight=1)
        self.bt_cep, self.lb_cep = self._consulta(f, "CEP", "cep", "Buscar CEP", emitente.consultar_cep)
        for linha, (a, rot_a, b, rot_b) in enumerate((
                ("logradouro", "Logradouro", "numero", "Número"), ("complemento", "Complemento", "bairro", "Bairro"),
                ("municipio", "Município", "uf", "UF"), ("latitude", "Latitude", "longitude", "Longitude")), 1):
            campo(f, linha, 0, rot_a, self.v[a])
            campo(f, linha, 2, rot_b, self.v[b])
        ttk.Label(f, text="Coordenadas opcionais (ex.: -15.6010). Elas deixam o clima do Dashboard mais preciso.",
                  style="Suave.TLabel").grid(row=5, column=0, columnspan=4, sticky="w", pady=(4, 0))
        ttk.Button(self, text="Salvar", style="Accent.TButton", command=self.salvar).pack(anchor="e", pady=10)

    def _consulta(self, f, rotulo, chave, texto, funcao):
        ttk.Label(f, text=rotulo).grid(row=0, column=0, sticky="w")
        linha = ttk.Frame(f)
        linha.grid(row=0, column=1, columnspan=3, sticky="w", pady=(0, 3))
        ttk.Entry(linha, textvariable=self.v[chave], width=22).pack(side="left")
        bt = ttk.Button(linha, text=texto, command=lambda: self._buscar(chave, funcao, bt, lb))
        bt.pack(side="left", padx=6)
        lb = ttk.Label(linha, style="Suave.TLabel")
        lb.pack(side="left")
        return bt, lb

    def _buscar(self, chave, funcao, bt, lb):
        valor, antes = self.v[chave].get(), {c: v.get() for c, v in self.v.items()}
        bt.state(["disabled"])
        lb.configure(text="Consultando…")

        def ok(dados):
            bt.state(["!disabled"])
            if self.v[chave].get() != valor:
                return lb.configure(text="O número mudou durante a consulta. Consulte de novo.")
            for c, novo in dados.items():
                if self.v[c].get() == antes[c]:         # não troca o que foi digitado durante a consulta
                    self.v[c].set(novo)
            if any(dados.get(c, antes[c]) != antes[c] for c in ("cep", "logradouro", "municipio")):
                self.v["latitude"].set("")              # as coordenadas eram do endereço anterior
                self.v["longitude"].set("")
            lb.configure(text="Dados encontrados. Confira antes de salvar.")

        def falha(exc):
            bt.state(["!disabled"])
            lb.configure(text=str(exc))

        Tarefa(self, lambda c, p: funcao(valor), None, ok, falha)

    def salvar(self):
        try:
            dados = emitente.salvar({c: v.get() for c, v in self.v.items()})
        except ValueError as exc:
            return E.erro(self, str(exc), "Emitente")
        for c, valor in dados.items():
            self.v[c].set(valor)
        self.app.avisar("Dados do emitente salvos")


class AbaDashboard(ttk.Frame):
    FONTES = {"awesomeapi": "AwesomeAPI, comercial de mercado (alternativa: PTAX)",
              "ptax": "PTAX, taxa oficial do Banco Central (alternativa: AwesomeAPI)"}
    LIMITES = (("int_hora", "Relógio (segundos)", 1, 60), ("int_clima", "Clima (minutos)", 10, 1440),
               ("int_dolar", "Dólar (minutos)", 5, 1440), ("linhas", "Buscas recentes (linhas)", 3, 50))

    def __init__(self, pai, app):
        super().__init__(pai, padding=(0, 10, 0, 0))
        self.app = app
        self.v = {k: tk.StringVar(self) for k in dashboard.PADROES}
        c, f = secao(self, "Exibição")
        c.pack(fill="x")
        for k, texto in (("clima", "Clima"), ("hora", "Relógio"), ("dolar", "Dólar")):
            ttk.Checkbutton(f, text=texto, variable=self.v[k], onvalue="1", offvalue="0").pack(side="left", padx=(0, 24))

        c, f = secao(self, "Saudação, local e fuso horário")
        c.pack(fill="x", pady=(7, 0))
        campo(f, 0, 0, "Nome na saudação", self.v["nome"], 30)
        ttk.Label(f, text="Vazio usa o usuário do Windows.", style="Suave.TLabel").grid(row=0, column=2, sticky="w")
        ttk.Label(f, text="UF").grid(row=1, column=0, sticky="w")
        cb = ttk.Combobox(f, textvariable=self.v["uf"], values=["", *busca.municipios()], state="readonly", width=6)
        cb.grid(row=1, column=1, sticky="w", pady=3)
        ttk.Label(f, text="Cidade").grid(row=2, column=0, sticky="w")
        self.cb_cidade = CaixaSugestoes(f, self.v["cidade"], width=28)
        self.cb_cidade.grid(row=2, column=1, sticky="w", pady=3)
        cb.bind("<<ComboboxSelected>>", lambda e: (self.v["cidade"].set(""), self._cidades()))
        ttk.Label(f, text="Vazio usa o endereço do emitente. Sem ele, Cuiabá/MT.", style="Suave.TLabel").grid(
            row=2, column=2, sticky="w")
        ttk.Label(f, text="Fuso horário").grid(row=3, column=0, sticky="w")
        ttk.Combobox(f, textvariable=self.v["fuso"], values=(FUSO_PC, *FUSOS), state="readonly", width=28).grid(
            row=3, column=1, sticky="w", pady=3)

        c, f = secao(self, "Fontes de dados (clima: Open-Meteo, gratuito e sem chave)")
        c.pack(fill="x", pady=(7, 0))
        ttk.Label(f, text="Dólar").grid(row=0, column=0, sticky="w")
        ttk.Combobox(f, textvariable=self.v["fonte_dolar"], values=list(self.FONTES.values()), state="readonly", width=58).grid(
            row=0, column=1, sticky="w", pady=3)
        self.v_chave, self.v_apagar = tk.StringVar(self), tk.BooleanVar(self)
        campo(f, 1, 0, "Chave AwesomeAPI (opcional)", self.v_chave, 40).configure(show="•")
        self.ck_apagar = ttk.Checkbutton(f, text="Apagar a chave salva", variable=self.v_apagar)
        self.ck_apagar.grid(row=1, column=2, sticky="w")
        self.lb_chave = ttk.Label(f, style="Suave.TLabel")
        self.lb_chave.grid(row=2, column=1, columnspan=2, sticky="w")

        c, f = secao(self, "Intervalos de atualização")
        c.pack(fill="x", pady=(7, 0))
        for i, (k, texto, minimo, maximo) in enumerate(self.LIMITES):
            campo(f, i // 2, i % 2 * 2, f"{texto}, de {minimo} a {maximo}", self.v[k], 8)

        b = ttk.Frame(self)
        b.pack(fill="x", pady=(8, 4))
        ttk.Button(b, text="Restaurar padrões", command=lambda: self._preencher(dashboard.PADROES)).pack(side="left")
        ttk.Button(b, text="Salvar", style="Accent.TButton", command=self.salvar).pack(side="right")
        ttk.Button(b, text="Cancelar", command=self._cancelar).pack(side="right", padx=6)
        self._preencher(dashboard.preferencias())

    def _cidades(self):
        uf = self.v["uf"].get()
        self.cb_cidade.definir(busca.cidades(uf) if uf else [])

    def _preencher(self, valores):
        for k, v in valores.items():
            self.v[k].set({"fuso": v or FUSO_PC, "fonte_dolar": self.FONTES.get(v, "")}.get(k, v))
        self._cidades()
        self.v_chave.set("")
        self.v_apagar.set(False)
        tem = bool(cofre.obter(cofre.AWESOMEAPI))
        self.lb_chave.configure(text="Chave salva e protegida pelo Windows. Deixe em branco para manter." if tem else
                                "Sem chave, o limite gratuito é menor. A chave fica protegida pelo Windows.")
        self.ck_apagar.state(["!disabled" if tem else "disabled"])

    def _cancelar(self):
        self._preencher(dashboard.preferencias())
        self.app.mostrar("dashboard")

    def salvar(self):
        d = {k: v.get().strip() for k, v in self.v.items()}
        d["fuso"] = "" if d["fuso"] == FUSO_PC else d["fuso"]
        d["fonte_dolar"] = next(k for k, v in self.FONTES.items() if v == d["fonte_dolar"])
        erros = [f"{texto}: use um número de {minimo} a {maximo}." for k, texto, minimo, maximo in self.LIMITES
                 if not (d[k].isdecimal() and minimo <= int(d[k]) <= maximo)]
        if d["cidade"]:
            d["cidade"] = self.cb_cidade.exata()
            if d["cidade"] not in (busca.cidades(d["uf"]) if d["uf"] else []):
                erros.append("Escolha a UF e uma cidade da lista.")
        if d["fuso"]:
            try:
                ZoneInfo(d["fuso"])
            except ZoneInfoNotFoundError:
                erros.append("Falta a lista de fusos horários. Execute instalar.bat ou use o fuso do computador.")
        if erros:
            return E.erro(self, "\n".join(erros), "Dashboard")
        try:
            if self.v_chave.get().strip():
                cofre.salvar(cofre.AWESOMEAPI, self.v_chave.get().strip())
            elif self.v_apagar.get():
                cofre.excluir(cofre.AWESOMEAPI)
        except cofre.ErroCofre as exc:
            return E.erro(self, str(exc), "Dashboard")
        dashboard.salvar_preferencias(d)
        self._preencher(d)
        self.app.mostrar("dashboard")
        self.app.avisar("Configurações do Dashboard salvas")


class AbaBackup(ttk.Frame):
    COLUNAS = (("arquivo", "Arquivo", 340, "w"), ("tipo", "Tipo", 190, "w"), ("data", "Data", 145, "center"),
               ("tamanho", "Tamanho", 100, "e"), ("pasta", "Pasta", 380, "w"))

    def __init__(self, pai, app):
        super().__init__(pai, padding=(0, 10, 0, 0))
        self.app, self.ocupada, self.achados = app, False, []

        def texto(f, t):
            quebrar(ttk.Label(f, text=t, style="Suave.TLabel", justify="left")).pack(fill="x", pady=(0, 6))

        texto(self, "Para usar o AtivaBuscaLEADs em outro computador: exporte aqui, instale o programa lá e importe o arquivo. "
                    "Também serve como cópia de segurança.")
        c, f = secao(self, "1. Exportar (neste computador)")
        c.pack(fill="x")
        texto(f, "Gera um único arquivo com leads, buscas, emitente, WhatsApp e configurações.")
        linha = ttk.Frame(f)
        linha.pack(fill="x")
        ttk.Label(linha, text="Salvar em").pack(side="left")
        self.v_pasta = tk.StringVar(self, value=str(paths.subpasta("backups")))
        ttk.Entry(linha, textvariable=self.v_pasta).pack(side="left", fill="x", expand=True, padx=8)
        ttk.Button(linha, text="Escolher pasta…", command=self._pasta).pack(side="left")
        self.v_planilhas, self.v_proteger = tk.BooleanVar(self, value=True), tk.BooleanVar(self, value=True)
        ttk.Checkbutton(f, text="Incluir as planilhas da pasta data\\exports", variable=self.v_planilhas).pack(anchor="w", pady=(6, 0))
        ttk.Checkbutton(f, text="Proteger com senha e levar as credenciais (recomendado)", variable=self.v_proteger,
                        command=self._estado_senha).pack(anchor="w")
        texto(f, "As chaves de API ficam protegidas pelo Windows e não funcionam em outro computador. Com senha, elas vão no "
                 "arquivo, que fica cifrado por inteiro (AES-256-GCM). Guarde a senha: sem ela o arquivo não pode ser aberto. "
                 "Mínimo de 12 caracteres, com letras e números.")
        linha = ttk.Frame(f)
        linha.pack(anchor="w")
        self.v_senha, self.v_senha2, self.en_senhas = tk.StringVar(self), tk.StringVar(self), []
        for rotulo, v in (("Senha", self.v_senha), ("Confirmar", self.v_senha2)):
            ttk.Label(linha, text=rotulo).pack(side="left")
            e = ttk.Entry(linha, textvariable=v, show="•", width=26)
            e.pack(side="left", padx=(6, 14))
            self.en_senhas.append(e)
        self.bt_exportar = ttk.Button(linha, text="Exportar backup agora", style="Accent.TButton", command=self.exportar)
        self.bt_exportar.pack(side="left")

        c, f = secao(self, "2. Importar (no computador novo)")
        c.pack(fill="both", expand=True, pady=(10, 0))
        texto(f, "Escolha um backup e clique em Importar. Os dados atuais são substituídos pelos do arquivo. Antes, uma cópia do "
                 "banco atual fica guardada na pasta de backups. A lista mostra a pasta de backups, a pasta do programa, Área de Trabalho, Downloads, Documentos e pendrives.")
        q, self.tv = E.tabela_com_rolagem(f, self.COLUNAS, 3, moldura=False, selectmode="browse")
        q.pack(fill="both", expand=True)
        linha = ttk.Frame(f)
        linha.pack(anchor="w", pady=(8, 0))
        self.bt_acoes = [self.bt_exportar]
        for rotulo, acao, estilo in (("Importar selecionado", self._selecionado, "Accent.TButton"),
                                     ("Só verificar", lambda: self._selecionado(True), "TButton"),
                                     ("Procurar arquivo…", self._procurar_arquivo, "TButton"),
                                     ("Atualizar lista", self.listar, "TButton")):
            b = ttk.Button(linha, text=rotulo, style=estilo, command=acao)
            b.pack(side="left", padx=(0, 6))
            self.bt_acoes.append(b)
        self.lb = ttk.Label(self, style="Suave.TLabel")
        self.lb.pack(anchor="w", pady=8)
        self.listar()

    def _estado_senha(self):
        for e in self.en_senhas:
            e.state(["!disabled" if self.v_proteger.get() else "disabled"])

    def _pasta(self):
        pasta = filedialog.askdirectory(parent=self, initialdir=self.v_pasta.get(), title="Onde salvar o backup")
        if pasta:
            self.v_pasta.set(pasta)

    def listar(self):
        def ok(achados):
            self.achados = achados
            self.tv.delete(*self.tv.get_children())
            for n, a in enumerate(achados):
                self.tv.insert("", "end", iid=str(n), tags=("impar" if n % 2 else "par",), values=(
                    a["arquivo"], a["tipo"], f"{datetime.fromtimestamp(a['data']):%d/%m/%Y %H:%M}", backup.tamanho(a["tamanho"]),
                    a["pasta"]))
        Tarefa(self, lambda c, p: backup.procurar(), None, ok, self._falha)

    def _rodar(self, trabalho, ok, texto):
        self.ocupada = True
        for b in self.bt_acoes:
            b.state(["disabled"])
        self.lb.configure(text=texto)

        def fim(depois):
            def f(valor):
                self.ocupada = False
                for b in self.bt_acoes:
                    b.state(["!disabled"])
                self.lb.configure(text="")
                depois(valor)
            return f
        Tarefa(self, lambda c, p: trabalho(), None, fim(ok), fim(self._falha))

    def _falha(self, exc):
        if not isinstance(exc, (backup.ErroBackup, OSError)):
            self.app.registrar_erro(exc)
        E.erro(self, str(exc) or type(exc).__name__, "Backup e migração")

    # ------------------------------------------------------------ exportar
    def exportar(self):
        senha = self.v_senha.get() if self.v_proteger.get() else ""
        try:
            if self.v_proteger.get():
                backup.validar_senha(senha)
                if senha != self.v_senha2.get():
                    raise backup.ErroBackup("A senha e a confirmação não conferem.")
            foto = backup.fotografar()
        except Exception as exc:  # noqa: BLE001
            return self._falha(exc)
        pasta, planilhas = self.v_pasta.get().strip(), self.v_planilhas.get()

        def ok(r):
            self.v_senha.set("")
            self.v_senha2.set("")
            self.listar()
            E.info(self, f"Backup gerado e conferido:\n{r['caminho']}\n\nTamanho: {backup.tamanho(r['tamanho'])}\n"
                         f"Planilhas: {r['planilhas']}\nCredenciais: {r['credenciais']}", "Backup concluído")
        self._rodar(lambda: backup.exportar(foto, pasta, senha, planilhas), ok, "Gerando e conferindo o backup…")

    # ------------------------------------------------------------ importar
    def _selecionado(self, so_verificar=False):
        sel = self.tv.selection()
        if sel:
            self.abrir(self.achados[int(sel[0])]["caminho"], so_verificar)
        else:
            E.erro(self, "Selecione um backup na lista.", "Backup e migração")

    def _procurar_arquivo(self):
        caminho = filedialog.askopenfilename(parent=self, title="Escolha o backup", filetypes=[
            ("Backup do AtivaBuscaLEADs", "*.zip *.aes *.db"), ("Todos os arquivos", "*.*")])
        if caminho:
            self.abrir(caminho)

    def abrir(self, caminho, so_verificar=False):
        senha = ""
        if backup.protegido(caminho):
            senha = E.pedir_texto("Backup protegido", "Senha usada na exportação", parent=self, oculto=True)
            if not senha:
                return
        self._rodar(lambda: backup.abrir(caminho, senha), lambda p: self._aberto(p, so_verificar), "Conferindo o backup…")

    def _aberto(self, p, so_verificar):
        m = p.manifesto
        resumo = (f"{Path(p.caminho).name}\nCriado em {data_br(m['criado_em'])}"
                  + (f" no computador {m['computador']}" if m["computador"] else "") + "\n\n"
                  + "\n".join(f"{k}: {v}" for k, v in m["conteudo"].items())
                  + f"\nPlanilhas: {len(p.planilhas)}\nCredenciais: {len(p.credenciais)}")
        if so_verificar:
            return E.info(self, f"O backup está íntegro. Nada foi alterado.\n\n{resumo}", "Backup verificado")
        if self.app.ocupado():
            return E.erro(self, "Há uma busca, uma campanha ou uma operação do WhatsApp em andamento. Espere terminar e importe de novo.",
                          "Backup e migração")
        if not E.confirmar(self, "Importar backup", f"{resumo}\n\nTODOS os dados atuais serão substituídos pelos deste arquivo, inclusive usuários e senhas, se houver. "
                                                    "Importar agora?"):
            return
        try:
            r = backup.importar(p)
        except Exception as exc:  # noqa: BLE001 - os dados anteriores já voltaram
            self.app.registrar_erro(exc)
            return E.erro(self, f"A importação falhou e os dados anteriores foram mantidos.\n\n{exc}", "Backup e migração")
        texto = (f"Backup importado.\n\nPlanilhas copiadas: {r['planilhas']}\nCredenciais: {r['credenciais']}\n"
                 f"Cópia dos dados anteriores:\n{r['copia_anterior']}")
        if r["falhas"]:
            texto += f"\n\n{r['falhas']} planilha(s) não puderam ser gravadas."
        if not cofre.obter(cofre.EVOLUTION):
            texto += "\n\nPara usar o WhatsApp, informe a API Key em WhatsApp Connect."
        self.app.recarregar()                   # fecha esta tela e refaz todas com os dados novos
        E.info(self.app, texto, "Importação concluída")
