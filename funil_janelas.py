"""Janelas do funil de vendas: adicionar, registrar contato, próxima ação, ganho, perdido e ficha da empresa."""
import tkinter as tk
from tkinter import ttk

import acesso
import clientes_dados
import estilo as E
import funil_dados as F
import permissoes
import vendas_dados
import whatsapp_dados
from campanhas import Janela, qtd
from componentes import ComWhatsApp, data_br, painel, quebrar, restringir
from painel_ui import AreaRolavel


def protegido(janela, acao):
    """Executa a gravação. Dado inválido vira aviso, e a janela continua aberta."""
    try:
        acao()
        return True
    except ValueError as exc:
        E.erro(janela, str(exc), janela.title())
        return False


class JanelaFunil(Janela):
    """Base: os widgets ficam em self.w, na ordem em que são criados. mudou fica True quando algo foi gravado."""

    def __init__(self, pai, titulo, acao, empresa="", detalhe=""):
        super().__init__(pai, titulo, acao)
        self.w, self.mudou, self._linha = {}, False, 0
        self.bind("<Return>", lambda e: None if isinstance(e.widget, tk.Text) else self.bt.invoke())
        if empresa:
            self.texto(empresa, "Titulo.TLabel")
        if detalhe:
            self.texto(detalhe)

    def texto(self, texto, estilo="Suave.TLabel"):
        lb = ttk.Label(self.corpo, text=texto, style=estilo, wraplength=470, justify="left")
        lb.grid(row=self._linha, column=0, columnspan=2, sticky="w", pady=(0, 4))
        self._linha += 1
        return lb

    def entrada(self, chave, rotulo, valor="", opcoes=None, livre=False):
        """opcoes: lista de escolha; livre deixa digitar outro texto."""
        if opcoes is None:
            w = ttk.Entry(self.corpo, width=46)
            w.insert(0, valor)
        else:
            w = ttk.Combobox(self.corpo, values=list(opcoes), width=44, state="normal" if livre else "readonly")
            w.set(valor)
        self.w[chave] = self.campo(self._linha, rotulo, w)
        self._linha += 1
        return w

    def area(self, chave, rotulo, altura=4):
        w = E.area_texto(self.corpo, width=46, height=altura, pady=4)
        w.bind("<Tab>", lambda e: (e.widget.tk_focusNext().focus_set(), "break")[1])
        self.w[chave] = self.campo(self._linha, rotulo, w)
        self._linha += 1
        return w

    def ajustar(self):
        """Refaz o tamanho depois que o conteúdo muda: a janela aberta tem tamanho fixo e cortaria os botões."""
        self.update_idletasks()
        if self.winfo_viewable() and (self.winfo_reqwidth() > self.winfo_width() or self.winfo_reqheight() != self.winfo_height()):
            E.centralizar(self, self.master.winfo_toplevel())

    def ler(self, chave) -> str:
        w = self.w[chave]
        return (w.get("1.0", "end") if isinstance(w, tk.Text) else w.get()).strip()

    def trocar(self, chave, valor):
        w = self.w[chave]
        if isinstance(w, ttk.Combobox):
            w.set(valor)
        else:
            w.delete(0, "end")
            w.insert(0, valor)

    def confirmar(self):
        if protegido(self, self.gravar):
            self.mudou = True
            self.destroy()

    def gravar(self):
        raise NotImplementedError

    # ------------------------------------------------------------ blocos comuns
    def proxima_acao(self, acao, data, hora="", opcoes=F.ACOES):
        self.entrada("acao", "Próxima ação", acao, opcoes, livre=True)
        self.entrada("data", "Data", F.mostrar_data(data))
        self.entrada("hora", "Hora (opcional)", hora)

    def ler_acao(self) -> tuple:
        return self.ler("acao"), F.ler_data(self.ler("data")), F.ler_hora(self.ler("hora"))

    def escolha_etapa(self, rotulo, etapa, etapas):
        cb = self.entrada("etapa", rotulo, F.ETAPAS[etapa], [F.ETAPAS[e] for e in etapas])
        cb.bind("<<ComboboxSelected>>", lambda e: self._mudou_etapa())

    def ler_etapa(self) -> str:
        return next(k for k, v in F.ETAPAS.items() if v == self.ler("etapa"))

    def campos_proposta(self, o):
        """Valor e validade, à vista só quando a etapa escolhida é Proposta."""
        self.o, antes = o, self.corpo.winfo_children()
        self.entrada("valor", "Valor da proposta", F.mostrar_valor(o["valor"]))
        self.entrada("validade", "Válida até", F.mostrar_data(o["validade"] or F.daqui_a(F.DIAS_VALIDADE)))
        self._proposta = [w for w in self.corpo.winfo_children() if w not in antes]

    def _mudou_etapa(self):
        acao, dias = F.SUGESTOES[self.ler_etapa()]
        self.trocar("acao", acao)
        self.trocar("data", F.mostrar_data(F.daqui_a(dias)))
        self.trocar("hora", "")
        for w in self._proposta:
            (w.grid if self.ler_etapa() == "proposta" else w.grid_remove)()
        self.ajustar()

    def ler_proposta(self) -> dict:
        if self.ler_etapa() != "proposta":
            return {}
        validade = self.ler("validade")
        return {"valor": F.ler_valor(self.ler("valor")), "validade": F.ler_data(validade) if validade else ""}


class JanelaContato(JanelaFunil):
    """O que aconteceu no contato e o que vem depois."""

    def __init__(self, pai, o, canal="", resultado=""):
        super().__init__(pai, "Registrar contato", "Salvar", o["nome"], f"{F.ETAPAS[o['etapa']]} · {o['acao']}, {F.quando(o)}")
        self.entrada("canal", "Canal", canal or "Telefone", F.CANAIS)
        self.entrada("resultado", "Resultado", resultado, F.RESULTADOS, livre=True)
        self.area("texto", "O que foi conversado")
        etapa = "contatado" if o["etapa"] == "a_contatar" else o["etapa"]
        self.escolha_etapa("Etapa", etapa, list(F.ETAPAS)[1:])
        self.proxima_acao("", "")
        self.campos_proposta(o)
        self._mudou_etapa()
        self.abrir(self.w["resultado"])

    def gravar(self):
        proposta = self.ler_proposta()
        F.registrar_contato(self.o["id"], self.ler("canal"), self.ler("resultado"), self.ler("texto"), self.ler_etapa(),
                            *self.ler_acao())
        F.editar(self.o["id"], **proposta)


class JanelaEtapa(JanelaFunil):
    """Muda a etapa e pede a próxima ação."""

    def __init__(self, pai, o, etapa):
        super().__init__(pai, "Mudar etapa", "Salvar", o["nome"], f"Etapa atual: {F.ETAPAS[o['etapa']]}")
        self.escolha_etapa("Nova etapa", etapa, F.ETAPAS)
        self.proxima_acao("", "")
        self.campos_proposta(o)
        self._mudou_etapa()
        self.abrir(self.w["etapa"])

    def gravar(self):
        proposta = self.ler_proposta()
        F.mudar_etapa(self.o["id"], self.ler_etapa(), *self.ler_acao())
        F.editar(self.o["id"], **proposta)


class JanelaAcao(JanelaFunil):
    """Troca ou adia a próxima ação, ou muda o retorno de uma negociação encerrada."""

    def __init__(self, pai, o):
        super().__init__(pai, "Mudar data de retorno" if o["desfecho"] else "Mudar próxima ação", "Salvar", o["nome"])
        self.o = o
        if o["desfecho"]:
            ganho = o["desfecho"] == F.GANHO
            self.entrada("acao", "Ação", o["acao"] or (F.ACOES_CLIENTE[0] if ganho else "Retomar o contato"),
                         F.ACOES_CLIENTE if ganho else ("Retomar o contato",), livre=True)
            self.entrada("data", "Data", F.mostrar_data(o["acao_data"] or F.daqui_a(F.DIAS_RETORNO_GANHO)))
        else:
            self.proxima_acao(o["acao"], o["acao_data"] if F.atraso(o) <= 0 else F.daqui_a(0), o["acao_hora"])
        self.abrir(self.w["data"])

    def gravar(self):
        if self.o["desfecho"]:
            F.mudar_retorno(self.o["id"], self.ler("acao"), F.ler_data(self.ler("data")))
        else:
            F.mudar_etapa(self.o["id"], self.o["etapa"], *self.ler_acao())


class JanelaGanho(JanelaFunil):
    def __init__(self, pai, o):
        super().__init__(pai, "Marcar como ganho", "Confirmar venda", o["nome"],
                         f"Proposta de {F.mostrar_valor(o['valor'])}" if o["valor"] else "")
        self.o = o
        self.entrada("servico", "Serviço vendido", o["servico"], F.servicos(), livre=True)
        self.entrada("valor", "Valor fechado", F.mostrar_valor(o["valor"]))
        self.entrada("venda", "Data da venda", F.mostrar_data(F.date.today().isoformat()))
        self.entrada("acao", "Depois da venda", F.ACOES_CLIENTE[0], F.ACOES_CLIENTE, livre=True)
        self.entrada("retorno", "Rever o cliente em", F.mostrar_data(F.daqui_a(F.DIAS_RETORNO_GANHO)))
        self.abrir(self.w["valor"])

    def gravar(self):
        F.ganhar(self.o["id"], self.ler("servico"), F.ler_valor(self.ler("valor")), F.ler_data(self.ler("venda")),
                 self.ler("acao"), F.ler_data(self.ler("retorno")))


class JanelaPerdido(JanelaFunil):
    def __init__(self, pai, o):
        super().__init__(pai, "Marcar como perdido", "Encerrar como perdido", o["nome"], f"Etapa: {F.ETAPAS[o['etapa']]}")
        self.o, self.v_motivo = o, tk.StringVar(self)
        q = ttk.Frame(self.corpo)
        for i, m in enumerate(F.MOTIVOS):
            ttk.Radiobutton(q, text=m, value=m, variable=self.v_motivo, command=self._mudou_motivo).grid(
                row=i // 2, column=i % 2, sticky="w", padx=(0, 18), pady=2)
        self.campo(self._linha, "Motivo", q)
        self._linha += 1
        self.area("texto", "Observação", 3)
        self.entrada("retorno", "Retomar em", F.mostrar_data(F.daqui_a(F.DIAS_RETORNO_PERDIDO)))
        self.lb = self.texto("Deixe a data em branco se não quiser retomar.")
        self.abrir(q.winfo_children()[0])

    def _mudou_motivo(self):
        nunca = self.v_motivo.get() == F.NAO_RECEBER
        self.w["retorno"].state(["disabled" if nunca else "!disabled"])
        self.lb.configure(text="O número fica bloqueado para mensagens, e a empresa não volta ao funil." if nunca
                          else "Deixe a data em branco se não quiser retomar.")
        self.ajustar()

    def gravar(self):
        motivo, retorno = self.v_motivo.get(), self.ler("retorno")
        F.perder(self.o["id"], motivo, self.ler("texto"), F.ler_data(retorno) if retorno and motivo != F.NAO_RECEBER else "")


class JanelaNota(JanelaFunil):
    def __init__(self, pai, o):
        super().__init__(pai, "Anotar", "Salvar", o["nome"])
        self.o = o
        self.abrir(self.area("texto", "Anotação", 6))

    def gravar(self):
        F.anotar(self.o["id"], self.ler("texto"))


class JanelaDados(JanelaFunil):
    def __init__(self, pai, o):
        super().__init__(pai, "Editar dados", "Salvar", o["nome"])
        self.o = o
        self.entrada("contato", "Contato", o["contato"])
        self.entrada("decisor", "Quem decide", o["decisor"])
        self.entrada("servico", "Serviço", o["servico"], F.servicos(), livre=True)
        self.entrada("valor", "Valor", F.mostrar_valor(o["valor"]))
        self.entrada("validade", "Proposta válida até", F.mostrar_data(o["validade"]))
        self.entrada("necessidade", "Necessidade", o["necessidade"])
        self.entrada("prazo", "Prazo do cliente", o["prazo"])
        self.abrir(self.w["contato"])

    def gravar(self):
        validade = self.ler("validade")
        F.editar(self.o["id"], valor=F.ler_valor(self.ler("valor")), validade=F.ler_data(validade) if validade else "",
                 **{k: self.ler(k) for k in ("contato", "decisor", "servico", "necessidade", "prazo")})


class JanelaAdicionar(JanelaFunil):
    """Leva os leads escolhidos para A contatar e distribui os primeiros contatos pelos dias úteis."""

    def __init__(self, pai, app, registros):
        super().__init__(pai, "Adicionar ao funil", "Adicionar")
        self.app, self.ids = app, [r["id"] for r in registros]
        self.lb = self.texto(" ", "Titulo.TLabel")
        self.lb_fora = self.texto(" ")
        self.entrada("servico", "Serviço a oferecer", F.servico_sugerido(), F.servicos(), livre=True)
        self.entrada("inicio", "Começar em", F.mostrar_data(F.daqui_a(0)))
        self.entrada("por_dia", "Contatos por dia útil", str(F.POR_DIA))
        self.lb_dias = self.texto(" ")
        for chave in ("inicio", "por_dia"):
            self.w[chave].bind("<KeyRelease>", lambda e: self._prever())
        self._prever()
        self.abrir(self.w["servico"])

    def _dados(self) -> tuple:
        por_dia = self.ler("por_dia")
        return F.ler_data(self.ler("inicio")), int(por_dia) if por_dia.isdecimal() else 0

    def _prever(self):
        try:
            p = F.prever(self.ids, *self._dados())
        except ValueError as exc:
            self.lb_dias.configure(text=str(exc))
            return self.bt.state(["disabled"])
        n = len(p["entram"])
        self.lb.configure(text=qtd(n, "empresa entra em A contatar", "empresas entram em A contatar") if n else "Nenhuma empresa para adicionar")
        fora = [qtd(p[c], um, varios) for c, um, varios in (("no_funil", "já está no funil", "já estão no funil"),
                                                            ("bloqueadas", "não quer receber contato", "não querem receber contato")) if p[c]]
        self.lb_fora.configure(text="Ficam de fora: " + " e ".join(fora) if fora else " ")
        dias = [f"{F.mostrar_data(d)[:5]}: {k}" for d, k in p["dias"].items()]
        self.lb_dias.configure(text="Primeiros contatos em " + ", ".join(dias[:6]) + (
            f" e mais {len(dias) - 6} dias" if len(dias) > 6 else "") if dias else " ")
        self.bt.state(["!disabled" if n else "disabled"])
        self.ajustar()

    def gravar(self):
        if not self.ler("servico"):
            raise F.ErroFunil("Escolha o serviço a oferecer.")
        self.entraram = len(F.adicionar(self.ids, self.ler("servico"), *self._dados())["entram"])

    def confirmar(self):
        app = self.app
        super().confirmar()
        if not self.mudou:
            return
        frase = qtd(self.entraram, "empresa adicionada ao funil", "empresas adicionadas ao funil")
        app.avisar(frase)
        app.dados_alterados()
        if E.messagebox.askyesno("Adicionar ao funil", f"{frase}.\n\nAbrir o funil agora?", parent=app):
            app.mostrar("funil")


# ------------------------------------------------------------ ações de uma negociação
class AcoesFunil(ComWhatsApp):
    """Ações iguais no quadro, nas encerradas e na ficha. A classe define app, ativando, atual() e recarregar()."""

    def _janela(self, classe, *args):
        o = self.atual()
        if o is None:
            return
        try:
            j = classe(self, F.obter(o["id"]), *args)
        except F.ErroFunil as exc:
            E.erro(self, str(exc), "Funil de vendas")
            return self.recarregar()
        self.wait_window(j)
        if j.mudou:
            self._mudou()

    def _mudou(self):
        self.app.dados_alterados()
        if self.winfo_exists():
            self.recarregar()

    def registrar_contato(self, canal="", resultado=""):
        self._janela(JanelaContato, canal, resultado)

    def mudar_acao(self):
        self._janela(JanelaAcao)

    def mover(self, passo):
        o = self.atual()
        etapas = list(F.ETAPAS)
        destino = etapas.index(o["etapa"]) + passo if o else -1
        if 0 <= destino < len(etapas):
            self._janela(JanelaEtapa, etapas[destino])

    def ganhar(self):
        """Depois da venda, oferece o cadastro do cliente, já com os dados da empresa."""
        o, app = self.atual(), self.app
        if o is None:
            return
        self._janela(JanelaGanho)
        vendida = any(e["id"] == o["id"] and e["desfecho"] == F.GANHO for e in F.encerradas())
        if vendida and clientes_dados.do_lead(o["lead_id"]) is None and E.messagebox.askyesno(
                "Venda registrada", f"Cadastrar {o['nome']} como cliente agora?", parent=app):
            self._cadastrar(app, o)

    def cadastrar_cliente(self):
        if self.atual():
            self._cadastrar(self, self.atual())

    def _cadastrar(self, pai, o):
        acesso.exigir("clientes.usar")
        from clientes import cadastrar_lead
        return cadastrar_lead(pai, self.app, {**o, "id": o["lead_id"]})

    def criar_pedido(self):
        """Orçamento com o serviço e o valor da negociação. Se já existe um, abre o que existe."""
        acesso.exigir("pedidos.criar")
        o = self.atual()
        if not o:
            return
        pedido = vendas_dados.da_oportunidade(o["id"])
        cliente = None if pedido else clientes_dados.do_lead(o["lead_id"]) or self._cadastrar(self, o)
        if pedido or cliente:
            self.app.mostrar("vendas")
            tela = self.app.tela("vendas")
            tela.abrir(pedido) if pedido else tela.criar(vendas_dados.novo_da_oportunidade(o, cliente))

    def perder(self):
        self._janela(JanelaPerdido)

    def anotar(self):
        self._janela(JanelaNota)

    def editar(self):
        self._janela(JanelaDados)

    def trazer_de_volta(self):
        o = self.atual()
        if o and E.confirmar(self, "Trazer de volta ao funil", f"Abrir uma nova negociação com {o['nome']}?\n\nEla volta para A contatar, "
                                                               "e a negociação anterior continua no histórico."):
            if protegido(self.winfo_toplevel(), lambda: F.trazer_de_volta(o["id"])):
                self.app.avisar(f"{o['nome']} voltou ao funil")
                self._mudou()
                return True

    def retirar(self):
        acesso.exigir("registros.excluir")
        o = self.atual()
        if o and E.confirmar(self, "Retirar do funil", f"Retirar {o['nome']} do funil?\n\nUse só se ela entrou por engano: a etapa, as "
                                                       "anotações e o histórico do funil são apagados. O lead continua salvo."):
            F.retirar(o["id"])
            self._mudou()

    def enviar_whatsapp(self):
        acesso.exigir("whatsapp.enviar")
        o = self.atual()
        if o and o["telefone"]:
            self._com_whatsapp("Enviar WhatsApp", lambda: self._escrever(o))

    def _escrever(self, o):
        """Depois de um envio, pede o registro do contato para a próxima ação não ficar esquecida."""
        from whatsapp import JanelaMensagem
        def enviadas():
            return len(whatsapp_dados.historico("enviada", lead_id=o["lead_id"]))
        numero = whatsapp_dados.numero_verificavel(o["telefone"])
        permissao = permissoes.atuais().get(permissoes.chave(numero), {}).get("situacao") if numero else ""
        antes = enviadas()
        self.wait_window(JanelaMensagem(self, self.app, {**o, "id": o["lead_id"]}, convite=permissao != permissoes.AUTORIZOU
                                        and o["etapa"] == "a_contatar"))
        if self.winfo_exists() and enviadas() > antes and not o["desfecho"]:
            self.registrar_contato("WhatsApp", "Mensagem enviada")


class Ficha(tk.Toplevel, AcoesFunil):
    """Tudo sobre uma negociação: etapa, próxima ação, dados e histórico."""

    def __init__(self, pai, app, o):
        super().__init__(pai, bg=E.FUNDO)
        self.app, self.ativando, self.o = app, False, o
        self.title(f"Ficha da empresa: {o['nome']}")
        self.transient(pai.winfo_toplevel())
        self.bind("<Escape>", lambda e: self.destroy())
        topo = ttk.Frame(self, padding=(16, 12, 16, 0))
        topo.pack(fill="x")
        ttk.Label(topo, text=o["nome"], font=E.fonte_titulo(18)).pack(anchor="w")
        ttk.Label(topo, text=f"{o['cidade']}, {o['uf']} · no funil desde {F.mostrar_data(o['criada_em'][:10])}", style="Suave.TLabel").pack(anchor="w")
        pe = ttk.Frame(self, padding=(16, 0, 16, 14))
        pe.pack(side="bottom", fill="x")
        self._montar_botoes(pe)
        self.corpo = ttk.Frame(self, padding=(16, 10, 16, 12))
        self.corpo.pack(fill="both", expand=True)
        self.corpo.columnconfigure(1, weight=1)
        self.corpo.rowconfigure(2, weight=1)
        self.faixa = ttk.Frame(self.corpo)
        self.faixa.grid(row=0, column=0, columnspan=2, sticky="ew")
        self.aviso = ttk.Frame(self.corpo, style="Cartao.TFrame", padding=(14, 8))
        self.aviso.grid(row=1, column=0, columnspan=2, sticky="ew", pady=10)
        lateral = AreaRolavel(self.corpo)
        lateral.canvas.configure(width=370, height=100)
        lateral.grid(row=2, column=0, sticky="nsew", padx=(0, 10))
        self.dados = lateral.corpo
        self.dados.columnconfigure(0, weight=1)
        self.dados.rowconfigure(1, weight=1)
        self._montar_historico()
        self.recarregar()
        E.centralizar(self, pai.winfo_toplevel(), 1040, 660)
        self.grab_set()
        self.focus_set()

    def _montar_botoes(self, pe):
        aberta = not self.o["desfecho"]
        ttk.Button(pe, text="Fechar", command=self.destroy).pack(side="right")
        if aberta:
            ttk.Button(pe, text="Marcar como ganho", command=self.ganhar).pack(side="right", padx=6)
            ttk.Button(pe, text="Marcar como perdido", style="Perigo.TButton", command=self.perder).pack(side="right")
        else:
            self.bt_volta = ttk.Button(pe, text="Trazer de volta ao funil", command=self.trazer_de_volta)
            self.bt_volta.pack(side="right", padx=6)
            self.bt_volta.state(["disabled" if self.o["motivo"] == F.NAO_RECEBER else "!disabled"])
        zap = ttk.Button(pe, text="Enviar WhatsApp", command=self.enviar_whatsapp)
        zap.state(["!disabled" if self.o["telefone"] else "disabled"])
        for b in (zap, ttk.Button(pe, text="Anotar", command=self.anotar), ttk.Button(pe, text="Editar dados", command=self.editar)):
            b.pack(side="left", padx=(0, 6))
        restringir("whatsapp.enviar", zap)

    def _montar_historico(self):
        q = painel(self.corpo)
        q.grid(row=2, column=1, sticky="nsew")
        tk.Label(q, text="Histórico", bg=E.BRANCO, fg=E.TEXTO, font=E.F_TITULO).grid(row=0, column=0, sticky="w", padx=12, pady=(8, 2))
        self.tx = tk.Text(q, wrap="word", bd=0, highlightthickness=0, bg=E.BRANCO, fg=E.TEXTO, font=E.F_NORMAL, padx=12, pady=2,
                          width=20, height=4, cursor="arrow", spacing3=2)
        barra = ttk.Scrollbar(q, orient="vertical", command=self.tx.yview)

        def rolou(inicio, fim):
            barra.set(inicio, fim)
            (barra.grid_remove if float(inicio) <= 0 and float(fim) >= 1 else barra.grid)()
        self.tx.configure(yscrollcommand=rolou)
        self.tx.grid(row=1, column=0, sticky="nsew", pady=(0, 6))
        barra.grid(row=1, column=1, sticky="ns")
        q.rowconfigure(1, weight=1)
        q.columnconfigure(0, weight=1)
        self.tx.tag_configure("data", foreground=E.TEXTO_SUAVE, font=E.F_PEQUENA, spacing1=8)
        self.tx.tag_configure("titulo", font=E.F_NEGRITO)

    # ------------------------------------------------------------ conteúdo
    def atual(self):
        return self.o

    def recarregar(self):
        try:
            novo = F.obter(self.o["id"])
        except F.ErroFunil:
            return self.destroy()
        if novo["desfecho"] != self.o["desfecho"]:      # acabou de ser encerrada: o resultado já aparece na tela de trás
            return self.destroy()
        self.o = novo
        self._mostrar_etapas()
        self._mostrar_aviso()
        self._mostrar_dados()
        self.tx.configure(state="normal")
        self.tx.delete("1.0", "end")
        for e in F.historico(self.o):
            self.tx.insert("end", data_br(e["em"]) + "  ", "data", e["titulo"] + "\n", "titulo")
            if e["texto"]:
                self.tx.insert("end", e["texto"] + "\n")
        self.tx.configure(state="disabled")

    def trazer_de_volta(self):
        if super().trazer_de_volta():
            self.destroy()              # a negociação nova está no quadro

    def _mostrar_etapas(self):
        for w in self.faixa.winfo_children():
            w.destroy()
        etapas = list(F.ETAPAS)
        atual = etapas.index(self.o["etapa"])
        for i, e in enumerate(etapas):
            self.faixa.columnconfigure(i, weight=1, uniform="etapa")
            ttk.Label(self.faixa, text=F.ETAPAS[e], style=f"Etapa{'Atual' if i == atual else 'Feita' if i < atual else 'Futura'}.TLabel",
                      anchor="center").grid(
                row=0, column=i, sticky="ew", padx=(0 if i == 0 else 6, 0))

    def _mostrar_aviso(self):
        for w in self.aviso.winfo_children():
            w.destroy()
        o = self.o
        ruim = o["desfecho"] == F.PERDIDO or not o["desfecho"] and F.atraso(o) > 0
        bom = o["desfecho"] == F.GANHO
        fundo = E.FUNDO_NEGATIVO if ruim else E.FUNDO_POSITIVO if bom else E.BRANCO
        self.aviso.configure(style="CartaoNegativo.TFrame" if ruim else "CartaoPositivo.TFrame" if bom else "Cartao.TFrame")
        if o["desfecho"]:
            titulo = f"{F.DESFECHOS[o['desfecho']]} em {F.mostrar_data(o['encerrada_em'])}" + (f": {o['motivo']}" if o["motivo"] else "")
            texto = f"{o['acao']} em {F.mostrar_data(o['acao_data'])}" if o["acao_data"] else "Sem data de retorno"
            botoes = () if o["motivo"] == F.NAO_RECEBER else (("Mudar retorno", self.mudar_acao, "TButton"),)
        else:
            titulo, texto = f"Próxima ação: {o['acao']}", F.quando(o)
            texto = texto[:1].upper() + texto[1:]
            botoes = (("Registrar contato", self.registrar_contato, "Accent.TButton"), ("Mudar próxima ação", self.mudar_acao, "TButton"))
        for rotulo, acao, estilo in botoes:
            ttk.Button(self.aviso, text=rotulo, style=estilo, command=acao).pack(side="right", padx=(6, 0))
        tk.Label(self.aviso, text=titulo, bg=fundo, fg=E.TEXTO, font=E.F_NEGRITO, anchor="w").pack(anchor="w")
        tk.Label(self.aviso, text=texto, bg=fundo, fg=E.NEGATIVO if ruim and not o["desfecho"] else E.TEXTO, font=E.F_NORMAL).pack(anchor="w")

    def _mostrar_dados(self):
        for w in self.dados.winfo_children():
            w.destroy()
        o = self.o
        numero = whatsapp_dados.numero_verificavel(o["telefone"])
        permissao = permissoes.atuais().get(permissoes.chave(numero), {}).get("situacao", "") if numero else ""
        nota = f"Nota {o['nota']:.1f} em {o['avaliacoes'] or 0} avaliações".replace(".", ",") if o["nota"] is not None else ""
        for n, (titulo, linhas) in enumerate((
                ("Negociação", (("Serviço", o["servico"]), ("Valor", F.mostrar_valor(o["valor"])), ("Válida até", F.mostrar_data(o["validade"])),
                                ("Necessidade", o["necessidade"]), ("Prazo", o["prazo"]))),
                ("Empresa", (("Contato", o["contato"]), ("Quem decide", o["decisor"]), ("Telefone", o["telefone"]), ("E-mail", o["email"]),
                             ("Site", o["site"]), ("Endereço", o["endereco"]), ("Google", nota),
                             ("Mensagens", permissoes.NOMES.get(permissao, "")))))):
            q = painel(self.dados)
            q.configure(padding=(14, 8))
            q.grid(row=n, column=0, sticky="nsew", pady=(0, 10 if n == 0 else 0))
            q.columnconfigure(1, weight=1)
            tk.Label(q, text=titulo, bg=E.BRANCO, fg=E.TEXTO, font=E.F_TITULO).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 3))
            cheias = [(r, v) for r, v in linhas if v]
            for i, (r, v) in enumerate(cheias or [("", "Use Editar dados para preencher.")], start=1):
                tk.Label(q, text=r, bg=E.BRANCO, fg=E.TEXTO_SUAVE, font=E.F_NORMAL, width=12 if r else 0, anchor="nw").grid(row=i, column=0, sticky="nw", pady=1)
                quebrar(tk.Label(q, text=v, bg=E.BRANCO, fg=E.TEXTO, font=E.F_NORMAL, anchor="w", justify="left")).grid(row=i, column=1, sticky="ew", pady=1)
