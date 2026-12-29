"""Tela WhatsApp Connect (Evolution API) e envio de mensagem a um lead.

As chamadas ao servidor rodam em segundo plano. Nada é enviado sem um clique e uma confirmação.
"""
import tkinter as tk
from datetime import datetime
from tkinter import ttk

import cofre
import emitente
import estilo as E
import marketing_dados
import painel_ui as U
import permissoes
import ui_icons as UI
import vendas_dados
import whatsapp_api as W
import whatsapp_dados as D
from componentes import CampoFiltro, cabecalho, data_br, painel, secao
from fila import transmitir
from tarefa import Tarefa

TITULO = "WhatsApp Connect"
COMPARTILHADA = "\n\nSe outro programa, como o AtivaLICITEI, usa esta instância, ele também será afetado."


def texto_erro(exc) -> str:
    return str(exc) if isinstance(exc, (W.ErroEvolution, cofre.ErroCofre)) else f"Falha inesperada: {exc}"


def _pdf(m):
    """O PDF do pedido, como está agora, ou None quando a mensagem não leva documento."""
    if not m["documento"]:
        return None
    try:
        import pedido_pdf
        return pedido_pdf.conteudo(vendas_dados.obter(m["pedido_id"]))
    except ImportError:
        raise W.ErroEvolution("Falta uma biblioteca para gerar o PDF. Execute instalar.bat e tente de novo.") from None
    except (ValueError, OSError) as exc:
        raise W.ErroEvolution(f"Não foi possível gerar o PDF do pedido. {exc}") from None


def enviar(widget, m, ao_terminar):
    """Envia em segundo plano a mensagem já registrada. ao_terminar(texto do erro, ou vazio)."""
    try:
        cliente, pdf = D.cliente(), _pdf(m)
    except W.ErroEvolution as exc:
        D.concluir_envio(m["id"], erro=exc)
        return ao_terminar(str(exc))

    def fim(mensagem_id="", erro=None):
        D.concluir_envio(m["id"], mensagem_id, erro)
        if m["pedido_id"] and erro is None:
            vendas_dados.registrar_envio(m["pedido_id"], W.formatar_numero(m["numero"]))
        ao_terminar(D.mensagem(m["id"])["erro"])

    Tarefa(widget, lambda c, p: transmitir(cliente, m, pdf), None,
           lambda mid: fim(mid), lambda exc: fim(erro=exc))


class TelaWhatsApp(ttk.Frame):
    def __init__(self, pai, app):
        super().__init__(pai)
        self.app, self.ocupado, self._qr, self._consulta = app, False, None, None
        D.recuperar_interrompidas()
        topo = ttk.Frame(self)
        topo.pack(fill="x", pady=(0, 8))
        cabecalho(topo, TITULO, "Integração com Evolution API").pack(side="left")
        self.selo = U.Selo(topo)
        self.selo.pack(side="right")

        self.rodape = U.Rodape(self)
        self.rodape.pack(side="bottom", fill="x", pady=(8, 8))
        self.bt_ativar = ttk.Button(self.rodape, command=self.alternar)
        self.bt_ativar.pack(side="right", padx=6, pady=3)
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True)
        area = U.AreaRolavel(self.nb)
        self.nb.add(area, text="Conexão")
        self._montar_conexao(area.corpo)
        for titulo, montar in (("Instâncias", self._montar_instancias), ("Números autorizados", self._montar_autorizados),
                               ("Mensagens", self._montar_mensagens)):
            f = ttk.Frame(self.nb, padding=(0, 10, 0, 0))
            self.nb.add(f, text=titulo)
            montar(f)
        self.en_url.definir(D.obter("url"))
        self.en_inst.definir(D.obter("instancia"))
        self._mostrar_qr("", "Conecte uma instância para gerar o QR Code")

    def ao_mostrar(self):
        self._estado()
        self._listar_instancias()
        self._listar_autorizados()
        self.listar_mensagens()

    # ------------------------------------------------------------ aba Conexão
    def _montar_conexao(self, c):
        c.configure(pady=10)
        for i in (0, 1):
            c.columnconfigure(i, weight=1, uniform="col")
        cartao, b = secao(c, "Configuração do servidor", "servidor")
        cartao.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        U.rotulo(b, "URL da Evolution API").pack(anchor="w")
        self.en_url = U.CampoIcone(b, "https://evolution.seudominio.com.br", "link")
        self.en_url.pack(fill="x", pady=(4, 10))
        U.rotulo(b, "API Key").pack(anchor="w")
        self.en_chave = U.CampoIcone(b, "Informe a chave de API", "cadeado", senha=True)
        self.en_chave.pack(fill="x", pady=(4, 2))
        self.lb_chave = tk.Label(b, bg=E.BRANCO, fg=E.TEXTO_SUAVE, font=E.F_PEQUENA)
        self.lb_chave.pack(anchor="w", pady=(0, 8))
        U.rotulo(b, "Nome da instância").pack(anchor="w")
        self.en_inst = U.CampoIcone(b, "AtivaBuscaLEADs")
        self.en_inst.pack(fill="x", pady=(4, 4))
        tk.Label(b, text="Compatível com a Evolution API v2.", bg=E.BRANCO, fg=E.TEXTO_SUAVE, font=E.F_PEQUENA).pack(anchor="w")
        f = tk.Frame(b, bg=E.BRANCO)
        f.pack(fill="x", pady=(12, 0))
        for i, (texto, estilo, acao) in enumerate((("Salvar configuração", "Accent.TButton", self.salvar),
                                                   ("Testar conexão", "Contorno.TButton", self.testar))):
            f.columnconfigure(i, weight=1, uniform="bt")
            ttk.Button(f, text=texto, style=estilo, command=acao).grid(row=0, column=i, sticky="ew", padx=(0, 6) if i == 0 else (6, 0))

        cartao, b = secao(c, "Conexão WhatsApp", "whatsapp")
        cartao.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        f = tk.Frame(b, bg=E.BRANCO)
        f.pack(fill="x")
        self.st = {}
        for i, (k, titulo, ic) in enumerate((("servidor", "Status do servidor", "servidor"),
                                             ("instancia", "Status da instância", "camadas"))):
            f.columnconfigure(i, weight=1, uniform="st")
            q = painel(f)
            q.grid(row=0, column=i, sticky="ew", padx=(0, 6) if i == 0 else (6, 0))
            UI.icone(q, ic, E.TERRACOTA, E.BRANCO, 24).grid(row=0, column=0, rowspan=2, padx=12, pady=8)
            tk.Label(q, text=titulo, bg=E.BRANCO, fg=E.TEXTO, font=E.F_PEQUENA).grid(row=0, column=1, columnspan=2, sticky="sw")
            ponto = tk.Label(q, text="●", bg=E.BRANCO, font=E.F_NORMAL)
            ponto.grid(row=1, column=1)
            texto = tk.Label(q, bg=E.BRANCO, fg=E.TEXTO, font=E.F_NEGRITO)
            texto.grid(row=1, column=2, sticky="w")
            self.st[k] = (ponto, texto)
        q = ttk.Frame(b, style="Coluna.TFrame", padding=E.FOLGA_CARTAO)
        q.pack(fill="both", expand=True, pady=10)
        self.cv_qr = tk.Canvas(q, bg=E.MARFIM_ESCURO, highlightthickness=0)
        self.cv_qr.pack(pady=(12, 0))
        self.lb_qr = tk.Label(q, bg=E.MARFIM_ESCURO, fg=E.TEXTO_SUAVE, font=E.F_NORMAL)
        self.lb_qr.pack(pady=(4, 12))
        ttk.Button(b, text="Conectar instância", style="Contorno.TButton", command=self.conectar).pack(fill="x")
        f = tk.Frame(b, bg=E.BRANCO)
        f.pack(fill="x", pady=(8, 0))
        for texto, acao in (("Verificar status", self.verificar), ("Reiniciar", self.reiniciar), ("Desconectar", self.desconectar),
                            ("Enviar teste", self.enviar_teste)):
            ttk.Button(f, text=texto, style="Mini.TButton", command=acao).pack(side="left", padx=(0, 6))

    def _estado(self):
        self.selo.definir(*D.situacao())
        tem_chave, ativo = bool(cofre.obter(cofre.EVOLUTION)), D.ativo()
        self.lb_chave.configure(text="Chave salva e protegida pelo Windows. Deixe em branco para manter." if tem_chave
                                else "A chave fica protegida pelo Windows, neste computador.")
        servidor, estado = D.obter("servidor"), D.obter("estado")
        for k, texto, cor in (
                ("servidor", {"ok": f"Online · {D.obter('versao')}", "erro": "Falha na conexão"}.get(servidor, "Não verificado"),
                 {"ok": U.VERDE, "erro": E.NEGATIVO}.get(servidor, U.CINZA)),
                ("instancia", W.nome_estado(estado),
                 {"open": U.VERDE, "connecting": U.AMARELO, "": U.CINZA}.get(estado, E.NEGATIVO))):
            self.st[k][0].configure(fg=cor)
            self.st[k][1].configure(text=texto)
        self.bt_ativar.configure(text="Desativar integração" if ativo else "Ativar integração",
                                 style="Branco.TButton" if ativo else "Branco.Accent.TButton")
        if not D.configurado():
            texto = "Integração desativada · Configure o servidor para começar"
        elif not ativo:
            texto = "Integração desativada · Teste a conexão e clique em Ativar integração"
        else:
            n = sum(a["ativo"] for a in D.autorizados())
            texto = f"Integração ativa · {n} número(s) autorizado(s) · {D.enviadas_hoje()} enviada(s) hoje"
        self.rodape.definir(texto)

    def _mostrar_qr(self, png, texto):
        cv, self._qr = self.cv_qr, None
        cv.delete("all")
        if png:
            try:
                img = tk.PhotoImage(master=self, data=png)
                fator = -(-img.width() // 260)
                self._qr = img.subsample(fator) if fator > 1 else img
            except tk.TclError:
                texto = "O servidor não devolveu um QR Code válido. Tente de novo."
        if self._qr:
            cv.configure(width=self._qr.width(), height=self._qr.height())
            cv.create_image(0, 0, image=self._qr, anchor="nw")
        else:
            lado = round(96 * UI.escala(self))
            cv.configure(width=lado + 4, height=lado + 4)
            UI.desenhar(cv, "celular", U.CINZA, lado)
        self.lb_qr.configure(text=texto)

    # ------------------------------------------------------------ chamadas ao servidor
    def _rodar(self, chamada, ao_concluir, texto):
        """chamada(cliente) em segundo plano; ao_concluir(resultado) na tela. Uma por vez."""
        if self.ocupado:
            return
        try:
            cliente = D.cliente()
        except W.ErroEvolution as exc:
            return E.erro(self, str(exc), TITULO)
        self.ocupado = True
        self.rodape.definir(texto)

        def ok(valor):
            self.ocupado = False
            ao_concluir(valor)
            self._estado()
            self._listar_instancias()

        def falha(exc):
            self.ocupado = False
            self._estado()
            E.erro(self, texto_erro(exc), TITULO)

        Tarefa(self, lambda c, p: chamada(cliente), None, ok, falha)

    def salvar(self, avisar=True) -> bool:
        try:
            D.salvar_configuracao(self.en_url.valor(), self.en_inst.valor(), self.en_chave.valor())
        except (W.ErroEvolution, cofre.ErroCofre) as exc:
            E.erro(self, str(exc), TITULO)
            return False
        self.en_url.definir(D.obter("url"))
        self.en_chave.definir("")
        self.ao_mostrar()
        if avisar:
            self.app.avisar("Configuração do WhatsApp salva")
        return True

    def testar(self):
        if self.ocupado or not self.salvar(False):
            return

        def chamada(cliente):
            try:
                return cliente.verificar(), cliente.instancias(), None
            except W.ErroEvolution as exc:
                return "", [], exc

        def ok(r):
            versao, lista, erro = r
            D.salvar(servidor="erro" if erro else "ok", versao=versao)
            if erro:
                return E.erro(self, str(erro), "Teste de conexão")
            D.sincronizar_instancias(lista)
            nome = D.obter("instancia")
            i = next((i for i in lista if i["nome"] == nome), None)
            E.info(self, f"Servidor online, versão {versao}.\nInstâncias no servidor: {len(lista)}.\n\n"
                   + (f"Instância {nome}: {W.nome_estado(i['estado'])}." if i else
                      f"A instância {nome} ainda não existe. Use Conectar instância para criar."), "Teste de conexão")

        self._rodar(chamada, ok, "Testando a conexão…")

    def alternar(self):
        if not D.ativo() and not D.configurado():
            return E.erro(self, "Salve a URL e a API Key antes de ativar.", TITULO)
        D.salvar(ativo="0" if D.ativo() else "1")
        self._estado()

    def conectar(self, nome=None):
        nome = nome or D.obter("instancia")

        def listou(lista):
            D.sincronizar_instancias(lista)
            i = next((i for i in lista if i["nome"] == nome), None)
            if i and i["estado"] == "open":
                self.nb.select(0)
                return self._mostrar_qr("", "Instância já conectada ao WhatsApp.")
            if not i and not E.confirmar(self, "Criar instância", f"A instância {nome} não existe no servidor.\n\nCriar agora?"):
                return
            E.agendar(self, 1, lambda: self._gerar_qr(nome, criar=not i))

        self._rodar(lambda c: c.instancias(), listou, "Consultando as instâncias…")

    def _gerar_qr(self, nome, criar):
        def chamada(cliente):
            if criar:
                cliente.criar_instancia(nome)
            return cliente.conectar(nome), cliente.instancias()

        def ok(r):
            qr, lista = r
            D.sincronizar_instancias(lista)
            self.nb.select(0)
            if qr["conectado"]:
                D.registrar_estado(nome, "open")
                return self._mostrar_qr("", "Instância já conectada ao WhatsApp.")
            if not qr["png"]:
                return self._mostrar_qr("", "O servidor ainda não gerou o QR Code. Tente de novo em alguns segundos.")
            self._mostrar_qr(qr["png"], "No WhatsApp, abra Aparelhos conectados e leia o QR Code."
                             + (f"\nCódigo de pareamento: {qr['pareamento']}" if qr["pareamento"] else ""))
            self._acompanhar(nome)

        self._rodar(chamada, ok, "Gerando o QR Code…")

    def _acompanhar(self, nome):
        """Consulta o estado a cada 5 s, por até 2 min, enquanto o QR Code está na tela."""
        rodada = self._consulta = object()
        cliente, restantes = D.cliente(), [24]

        def consultar():
            if self._consulta is rodada:
                Tarefa(self, lambda c, p: cliente.estado(nome), None, ver, lambda exc: ver(""))

        def ver(estado):
            if self._consulta is not rodada:
                return
            restantes[0] -= 1
            if estado == "open":
                D.registrar_estado(nome, estado)
                self._mostrar_qr("", "WhatsApp conectado.")
                self._estado()
                self._listar_instancias()
            elif restantes[0]:
                E.agendar(self, 5000, consultar)
            else:
                self._mostrar_qr("", "O QR Code venceu. Clique em Conectar instância para gerar outro.")

        E.agendar(self, 5000, consultar)

    def verificar(self):
        nome = D.obter("instancia")
        self._rodar(lambda c: c.estado(nome), lambda estado: D.registrar_estado(nome, estado), "Verificando o status…")

    def _afetar(self, nome, titulo, pergunta, chamada, ao_concluir):
        """Ações que derrubam a conexão: sempre com confirmação."""
        nome = nome or D.obter("instancia")
        if E.confirmar(self, titulo, pergunta.format(nome) + COMPARTILHADA):
            self._consulta = None
            self._rodar(lambda c: chamada(c, nome), lambda r: ao_concluir(nome, r), f"{titulo}…")

    def reiniciar(self, nome=None):
        def chamada(cliente, n):
            cliente.reiniciar(n)
            return cliente.estado(n)
        self._afetar(nome, "Reiniciar instância", "Reiniciar a instância {}?", chamada, D.registrar_estado)

    def desconectar(self, nome=None):
        def ok(n, _):
            D.registrar_estado(n, "close")
            self._mostrar_qr("", "Instância desconectada.")
        self._afetar(nome, "Desconectar", "Desconectar o WhatsApp da instância {}?\nSerá preciso ler o QR Code de novo.",
                     lambda c, n: c.desconectar(n), ok)

    def enviar_teste(self):
        lista = [a for a in D.autorizados() if a["ativo"]]
        sel = self.tv_aut.selection()
        alvo = next((a for a in lista if str(a["id"]) in sel), lista[0] if lista else None)
        if alvo is None:
            return E.erro(self, "Cadastre um número na aba Números autorizados.", TITULO)
        texto = f"AtivaBuscaLEADs: teste do WhatsApp Connect ({datetime.now():%d/%m/%Y %H:%M})."
        if E.confirmar(self, "Enviar teste", f"Enviar uma mensagem de teste para {alvo['nome']} "
                                             f"{W.formatar_numero(alvo['numero'])}?"):
            self._enviar(lambda: D.registrar_envio(alvo["numero"], texto))

    def _enviar(self, registrar):
        if self.ocupado:
            return
        try:
            m = registrar()
        except W.ErroEvolution as exc:
            return E.erro(self, str(exc), TITULO)
        self.ocupado = True

        def fim(erro):
            self.ocupado = False
            self._estado()
            self.listar_mensagens()
            if erro:
                E.erro(self, erro, "Mensagem não enviada")
            else:
                self.app.avisar("Mensagem enviada")

        self.rodape.definir("Enviando a mensagem…")
        enviar(self, m, fim)

    # ------------------------------------------------------------ aba Instâncias
    def _montar_instancias(self, f):
        barra = ttk.Frame(f)
        barra.pack(fill="x", pady=(0, 8))
        for texto, acao, estilo in (("Atualizar do servidor", self.atualizar_instancias, "Accent.TButton"),
                                    ("Criar instância", self.criar_instancia, "TButton"),
                                    ("Usar como padrão", lambda: self._com_instancia(self.usar_instancia), "TButton"),
                                    ("Conectar (QR Code)", lambda: self._com_instancia(self.conectar), "TButton"),
                                    ("Reiniciar", lambda: self._com_instancia(self.reiniciar), "TButton"),
                                    ("Desconectar", lambda: self._com_instancia(self.desconectar), "TButton"),
                                    ("Excluir", lambda: self._com_instancia(self.excluir_instancia), "Perigo.TButton")):
            ttk.Button(barra, text=texto, style=estilo, command=acao).pack(side="left", padx=(0, 4))
        q, self.tv_inst = E.tabela_com_rolagem(f, (
            ("nome", "Instância", 240, "w"), ("estado", "Estado", 130, "center"), ("numero", "Número", 170, "center"),
            ("perfil", "Perfil", 220, "w"), ("integracao", "Integração", 170, "center"), ("em", "Verificada em", 140, "center")),
            selectmode="browse")
        q.pack(fill="both", expand=True)

    def _listar_instancias(self):
        sel, padrao = self.tv_inst.selection(), D.obter("instancia")
        self.tv_inst.delete(*self.tv_inst.get_children())
        for n, i in enumerate(D.instancias()):
            self.tv_inst.insert("", "end", iid=i["nome"], tags=("impar" if n % 2 else "par",), values=(
                i["nome"] + (" (padrão)" if i["nome"] == padrao else ""), W.nome_estado(i["estado"]),
                W.formatar_numero(i["numero"]), i["perfil"], i["integracao"], data_br(i["verificada_em"])))
        self.tv_inst.selection_set([s for s in sel if self.tv_inst.exists(s)])

    def _com_instancia(self, acao):
        sel = self.tv_inst.selection()
        if sel:
            acao(sel[0])
        else:
            E.erro(self, "Selecione uma instância na lista.", "Instâncias")

    def atualizar_instancias(self):
        self._rodar(lambda c: c.instancias(), D.sincronizar_instancias, "Atualizando as instâncias…")

    def criar_instancia(self):
        nome = E.pedir_texto("Criar instância", "Nome da nova instância, sem espaços", parent=self)
        if not nome:
            return

        def chamada(cliente):
            cliente.criar_instancia(nome)
            return cliente.instancias()
        self._rodar(chamada, D.sincronizar_instancias, "Criando a instância…")

    def usar_instancia(self, nome):
        D.salvar(instancia=nome, estado=next(i["estado"] for i in D.instancias() if i["nome"] == nome))
        self.en_inst.definir(nome)
        self.ao_mostrar()

    def excluir_instancia(self, nome):
        def chamada(cliente, n):
            cliente.excluir_instancia(n)
            return cliente.instancias()
        self._afetar(nome, "Excluir instância", "Excluir a instância {} do servidor?\nEsta ação não pode ser desfeita.",
                     chamada, lambda n, lista: D.sincronizar_instancias(lista))

    # ------------------------------------------------------------ aba Números autorizados
    def _montar_autorizados(self, f):
        ttk.Label(f, text="Números seus ou da equipe, usados nas mensagens de teste. Os leads não precisam ser cadastrados aqui.",
                  style="Suave.TLabel").pack(anchor="w", pady=(0, 6))
        barra = ttk.Frame(f)
        barra.pack(fill="x", pady=(0, 8))
        self.v_num, self.v_nome, self.v_ativo, self._aut = tk.StringVar(), tk.StringVar(), tk.BooleanVar(value=True), None
        ttk.Label(barra, text="Número com DDD").pack(side="left")
        ttk.Entry(barra, textvariable=self.v_num, width=17).pack(side="left", padx=(6, 12))
        ttk.Label(barra, text="Nome").pack(side="left")
        ttk.Entry(barra, textvariable=self.v_nome, width=17).pack(side="left", padx=(6, 12))
        ttk.Checkbutton(barra, text="Ativo", variable=self.v_ativo).pack(side="left", padx=(0, 12))
        for texto, acao, estilo in (("Salvar número", self.salvar_autorizado, "Accent.TButton"), ("Novo", self._limpar, "TButton"),
                                    ("Excluir", self.excluir_autorizado, "Perigo.TButton"),
                                    ("Enviar teste", self.enviar_teste, "TButton")):
            ttk.Button(barra, text=texto, style=estilo, command=acao).pack(side="left", padx=(0, 4))
        q, self.tv_aut = E.tabela_com_rolagem(f, (
            ("nome", "Nome", 260, "w"), ("numero", "Número", 200, "center"), ("ativo", "Situação", 110, "center"),
            ("em", "Cadastrado em", 150, "center")), selectmode="browse")
        q.pack(fill="both", expand=True)
        self.tv_aut.bind("<<TreeviewSelect>>", self._escolheu)

    def _listar_autorizados(self):
        self.tv_aut.delete(*self.tv_aut.get_children())
        for n, a in enumerate(D.autorizados()):
            self.tv_aut.insert("", "end", iid=str(a["id"]), tags=("impar" if n % 2 else "par",), values=(
                a["nome"], W.formatar_numero(a["numero"]), "Ativo" if a["ativo"] else "Inativo", data_br(a["criado_em"])))

    def _escolheu(self, _):
        a = next((a for a in D.autorizados() if str(a["id"]) in self.tv_aut.selection()), None)
        if a:
            self._aut = a["id"]
            self.v_num.set(a["numero"])
            self.v_nome.set(a["nome"])
            self.v_ativo.set(bool(a["ativo"]))

    def _limpar(self):
        self._aut = None
        self.v_num.set("")
        self.v_nome.set("")
        self.v_ativo.set(True)
        self._listar_autorizados()
        self._estado()

    def salvar_autorizado(self):
        try:
            D.salvar_autorizado(self.v_num.get(), self.v_nome.get(), self.v_ativo.get(), self._aut)
        except W.ErroEvolution as exc:
            return E.erro(self, str(exc), "Números autorizados")
        self._limpar()

    def excluir_autorizado(self):
        if self._aut and E.confirmar(self, "Excluir número", "Remover este número da lista?"):
            D.excluir_autorizado(self._aut)
            self._limpar()

    # ------------------------------------------------------------ aba Mensagens
    def _montar_mensagens(self, f):
        barra = ttk.Frame(f)
        barra.pack(fill="x", pady=(0, 8))
        self.v_texto, self.v_status = tk.StringVar(), tk.StringVar(value="Todas")
        CampoFiltro(barra, self.v_texto, "Filtrar por lead, número ou texto", 34).pack(side="left", padx=(0, 6))
        self.status = {"Todas": "", **{v: k for k, v in D.NOME_STATUS.items()}}
        ttk.Combobox(barra, textvariable=self.v_status, values=list(self.status), state="readonly", width=12).pack(side="left")
        for v in (self.v_texto, self.v_status):
            v.trace_add("write", lambda *_: self.listar_mensagens())
        ttk.Button(barra, text="Reenviar", command=self.reenviar).pack(side="right")
        q, self.tv_msg = E.tabela_com_rolagem(f, (
            ("em", "Data", 145, "center"), ("lead", "Lead", 220, "w"), ("numero", "Número", 160, "center"),
            ("status", "Situação", 90, "center"), ("texto", "Mensagem", 300, "w"), ("erro", "Detalhe", 300, "w")), selectmode="browse")
        q.pack(fill="both", expand=True)

    def listar_mensagens(self):
        self.tv_msg.delete(*self.tv_msg.get_children())
        for n, m in enumerate(D.historico(self.status[self.v_status.get()], self.v_texto.get().strip())):
            self.tv_msg.insert("", "end", iid=str(m["id"]), tags=("impar" if n % 2 else "par",), values=(
                data_br(m["enviada_em"] or m["criada_em"]), m["lead"], W.formatar_numero(m["numero"]), D.NOME_STATUS[m["status"]],
                " ".join(m["conteudo"].split()), m["erro"]))

    def reenviar(self):
        sel = self.tv_msg.selection()
        if not sel:
            return E.erro(self, "Selecione uma mensagem com falha.", "Mensagens")
        m = D.mensagem(int(sel[0]))
        if E.confirmar(self, "Reenviar", f"Enviar de novo para {W.formatar_numero(m['numero'])}?\n\n{m['conteudo']}\n\n{m['erro']}"):
            self._enviar(lambda: D.registrar_reenvio(m["id"]))


class JanelaMensagem(tk.Toplevel):
    """Mensagem para um único lead, com confirmação antes do envio."""

    def __init__(self, pai, app, lead, convite=False):
        """convite: primeiro contato, que pede permissão. Tem texto próprio, guardado à parte."""
        super().__init__(pai, bg=E.FUNDO)
        self.app, self.lead, self.enviando = app, lead, False
        self.chave_modelo = "modelo_convite" if convite else "modelo"
        self.title("Enviar WhatsApp")
        self.transient(pai.winfo_toplevel())
        self.resizable(False, False)
        f = ttk.Frame(self, padding=16)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text=lead["nome"], style="Titulo.TLabel", wraplength=480).pack(anchor="w")
        linha = ttk.Frame(f)
        linha.pack(fill="x", pady=8)
        ttk.Label(linha, text="Número").pack(side="left")
        self.v_num = tk.StringVar(self, value=lead["telefone"])
        ttk.Entry(linha, textvariable=self.v_num, width=26).pack(side="left", padx=8)
        anteriores = [m for m in D.historico("enviada", lead_id=lead["id"])]
        if anteriores:
            ttk.Label(f, text=f"Este lead já recebeu {len(anteriores)} mensagem(ns). A última foi em "
                              f"{data_br(anteriores[0]['enviada_em'])}.", foreground=E.AMBAR).pack(anchor="w", pady=(0, 6))
        self.saudacoes = {m["nome"]: m["texto"] for m in marketing_dados.listar(marketing_dados.SAUDACAO)}
        ttk.Label(linha, text="Saudação").pack(side="left", padx=(8, 0))
        self.cb = ttk.Combobox(linha, values=list(self.saudacoes), state="readonly", width=30)
        self.cb.pack(side="left", padx=(8, 0))
        self.cb.bind("<<ComboboxSelected>>", lambda e: self._usar_saudacao())
        self.tx = E.area_texto(f, width=64, height=9)
        self.tx.pack(fill="x")
        empresa = emitente.obter()
        nome = empresa["nome_fantasia"] or empresa["razao_social"]
        padrao = permissoes.convite(nome) if convite else "Olá, {nome}! Tudo bem?" + (f" Aqui é da {nome}." if nome else "")
        self._inicial = D.obter(self.chave_modelo) or padrao
        self.tx.insert("1.0", self._inicial)
        self.lb = ttk.Label(f, text="{nome} vira o nome do lead. O texto fica guardado para o próximo envio. As saudações ficam em Marketing.", style="Suave.TLabel",
                            wraplength=600)
        self.lb.pack(anchor="w", pady=(6, 10))
        self.bt = ttk.Button(f, text="Enviar…", style="Accent.TButton", command=self.enviar)
        self.bt.pack(side="right")
        ttk.Button(f, text="Fechar", command=self.fechar).pack(side="right", padx=6)
        self.protocol("WM_DELETE_WINDOW", self.fechar)
        self.bind("<Escape>", lambda e: self.fechar())
        E.centralizar(self, pai.winfo_toplevel())
        self.grab_set()
        self.tx.focus_set()

    def _usar_saudacao(self):
        texto = self.tx.get("1.0", "end").strip()
        if texto not in ("", self._inicial.strip(), *self.saudacoes.values()) and not E.confirmar(
                self, "Usar saudação", "Trocar o texto escrito pelo da saudação?"):
            return self.cb.set("")
        self.tx.delete("1.0", "end")
        self.tx.insert("1.0", self.saudacoes[self.cb.get()])

    def fechar(self):
        if not self.enviando:
            self.destroy()

    def enviar(self):
        modelo = self.tx.get("1.0", "end").strip()
        try:
            texto = marketing_dados.montar_saudacao(modelo, self.lead)
            numero = W.normalizar_numero(self.v_num.get())
            permissoes.conferir(numero)
        except (W.ErroEvolution, ValueError) as exc:
            return E.erro(self, str(exc), "Enviar WhatsApp")
        if not modelo:
            return E.erro(self, "Escreva a mensagem.", "Enviar WhatsApp")
        if not E.confirmar(self, "Confirmar envio", f"Enviar esta mensagem para {self.lead['nome']}, "
                                                    f"{W.formatar_numero(numero)}?\n\n{texto}"):
            return
        try:
            m = D.registrar_envio(numero, texto, self.lead["id"])
        except W.ErroEvolution as exc:
            return E.erro(self, str(exc), "Enviar WhatsApp")
        D.salvar(**{self.chave_modelo: modelo})
        self.enviando = True
        self.bt.state(["disabled"])
        self.lb.configure(text="Enviando…")
        enviar(self, m, self._fim)

    def _fim(self, erro):
        self.enviando = False
        if erro:
            self.bt.state(["!disabled"])
            self.lb.configure(text="")
            return E.erro(self, erro, "Mensagem não enviada")
        self.app.avisar(f"Mensagem enviada para {self.lead['nome']}")
        self.destroy()
