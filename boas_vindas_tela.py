"""Aba Para aprovar do Copiloto IA: a pessoa confere, edita, recusa ou aprova as boas-vindas. Regras em boas_vindas.py; envio em fila.py."""
import tkinter as tk
from datetime import datetime, timedelta
from tkinter import ttk

import acesso
import boas_vindas as B
import estilo as E
import whatsapp_dados as D
from campanhas import Janela, qtd
from componentes import dia_hora, quebrar, secao
from whatsapp import enviar
from whatsapp_api import ErroEvolution, formatar_numero

SIM, NAO = "☑", "☐"
VAZIO = {"Para aprovar": "Nada para aprovar. As boas-vindas chegam aqui quando uma tarefa encontra empresas novas.",
         "Na fila": "Nenhuma mensagem na fila.", "Enviadas": "Nenhuma boas-vinda enviada ainda.", "Não enviadas": "Nenhuma mensagem recusada ou com falha."}
RESPOSTAS = {"": "", "respondeu": "Respondeu", "sim": "SIM", "saiu": "SAIR"}


def texto_previsao(horarios: list, agora: datetime) -> str:
    """10 hoje, das 14:05 às 14:50. Um dia por linha."""
    dias, linhas = {}, []
    for h in horarios:
        dias.setdefault(h.date(), []).append(h)
    for dia, hs in dias.items():
        nome = {agora.date(): "hoje", (agora + timedelta(days=1)).date(): "amanhã"}.get(dia, f"em {dia:%d/%m}")
        linhas.append(f"{len(hs)} {nome}, " + (f"às {hs[0]:%H:%M}" if len(hs) == 1 else f"das {hs[0]:%H:%M} às {hs[-1]:%H:%M}"))
    return "\n".join(linhas)


class JanelaEditar(Janela):
    def __init__(self, pai, b):
        super().__init__(pai, f"Mensagem para {b['empresa']}"[:80], "Salvar mensagem")
        self.b, self.salvou = b, False
        self.unbind("<Return>")
        self.corpo.columnconfigure(0, weight=1)
        self.tx = E.area_texto(self.corpo, width=66, height=11)
        self.tx.grid(row=0, column=0, sticky="ew")
        self.tx.insert("1.0", b["texto"])
        ttk.Label(self.corpo, style="Suave.TLabel", wraplength=560, text="Muda só a mensagem desta empresa. {saudacao} vira Bom dia, Boa tarde ou Boa noite na hora "
                  "do envio. Para mudar o texto das próximas, use Marketing > Saudações.").grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.abrir(self.tx)

    def confirmar(self):
        try:
            B.editar(self.b["id"], self.tx.get("1.0", "end"))
        except ValueError as exc:
            return E.erro(self, str(exc), "Editar mensagem")
        self.salvou = True
        self.destroy()


class JanelaTeste(Janela):
    """Envia a mensagem para um número da própria equipe. Só vale depois que a pessoa confirma que chegou."""

    def __init__(self, pai, texto):
        super().__init__(pai, "Enviar teste", "Enviar teste")
        self.texto, self.enviando, self.chegou = texto, False, False
        self.numeros = {f"{a['nome'] or 'Sem nome'} · {formatar_numero(a['numero'])}": a["numero"] for a in D.autorizados() if a["ativo"]}
        self.cb = self.campo(0, "Enviar para", ttk.Combobox(self.corpo, values=list(self.numeros), state="readonly", width=44))
        if self.numeros:
            self.cb.current(0)
        self.lb = ttk.Label(self.corpo, style="Suave.TLabel", wraplength=470, justify="left",
                            text="A mensagem vai só para este número, que é da sua equipe. Os números ficam em WhatsApp Connect, na lista de autorizados.")
        self.lb.grid(row=1, column=0, columnspan=2, sticky="w", pady=(6, 0))
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.abrir(self.cb)

    def destroy(self):
        if not self.enviando:
            super().destroy()

    def confirmar(self):
        if self.enviando:
            return
        if not self.numeros:
            return E.erro(self, "Cadastre o seu número na lista de autorizados da tela WhatsApp Connect.", "Enviar teste")
        try:
            m = D.registrar_envio(self.numeros[self.cb.get()], self.texto)
        except ErroEvolution as exc:
            return E.erro(self, str(exc), "Enviar teste")
        self.enviando = True
        self.bt.state(["disabled"])
        self.lb.configure(text="Enviando…")
        enviar(self, m, lambda erro: self._fim(m["id"], erro))

    def _fim(self, mid, erro):
        self.enviando = False
        self.bt.state(["!disabled"])
        self.lb.configure(text="")
        if erro:
            return E.erro(self, erro, "Teste não enviado")
        if E.confirmar(self, "Confira o seu celular", "O servidor aceitou a mensagem.\n\nEla chegou no seu WhatsApp?"):
            B.registrar_teste(mid)
            self.chegou = True
            return self.destroy()
        E.info(self, "Sem essa confirmação o Copiloto não envia nada às empresas.\n\nEspere um minuto. Se não chegar, use Testar conexão na tela "
                     "WhatsApp Connect e envie outro teste.", "Enviar teste")


class AbaAprovar(ttk.Frame):
    COLUNAS = (("marca", SIM, 42, "center"), ("empresa", "Empresa", 240, "w"), ("numero", "WhatsApp", 125, "center"), ("site", "Site", 85, "center"),
               ("detalhe", "Tarefa", 150, "w"))

    def __init__(self, pai, app, ao_mudar):
        super().__init__(pai)
        self.app, self.ao_mudar, self.linhas, self.marcadas, self._marcar_de_novo, self._ocupada = app, ao_mudar, {}, set(), True, False
        self.columnconfigure(0, weight=5, uniform="metade")
        self.columnconfigure(1, weight=4, uniform="metade")
        self.rowconfigure(1, weight=1)
        barra = ttk.Frame(self)
        barra.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 6))
        ttk.Label(barra, text="Mostrar").pack(side="left", padx=(0, 6))
        self.cb = ttk.Combobox(barra, values=list(B.FILTROS), state="readonly", width=15)
        self.cb.current(0)
        self.cb.pack(side="left")
        self.cb.bind("<<ComboboxSelected>>", lambda e: self.atualizar())
        self.bt_marcar = ttk.Button(barra, text=f"Marcar {B.LIMITE_DIA}", command=self._marcar_primeiras)
        self.bt_nenhuma = ttk.Button(barra, text="Desmarcar todas", command=self._desmarcar)
        self.bt_marcar.pack(side="left", padx=(8, 4))
        self.bt_nenhuma.pack(side="left")
        self.lb_total = ttk.Label(barra, style="Suave.TLabel")
        self.lb_total.pack(side="left", padx=10)

        q, self.tv = E.tabela_com_rolagem(self, self.COLUNAS, 6, ("site",), selectmode="browse")
        q.grid(row=1, column=0, sticky="nsew", padx=(0, 4))
        self.tv.bind("<<TreeviewSelect>>", lambda e: self._mostrar())
        self.tv.bind("<Button-1>", self._clicou)
        self.tv.bind("<space>", lambda e: self._alternar(self.tv.selection()))
        self.tv.tag_configure("bom", foreground=E.POSITIVO)
        self.tv.tag_configure("ruim", foreground=E.NEGATIVO)
        self.lb_vazio = tk.Label(self.tv, bg=E.BRANCO, fg=E.TEXTO_SUAVE, font=E.F_NORMAL, wraplength=340)
        self._montar_mensagem()
        self._montar_acoes()
        app.fila.ouvintes.append(self._mudou_fila)

    def _montar_mensagem(self):
        c, f = secao(self, "Mensagem", "whatsapp")
        c.grid(row=1, column=1, sticky="nsew", padx=(4, 0))
        c.grid_propagate(False)
        c.pack_propagate(False)
        # de baixo para cima: em tela baixa quem encolhe é o texto, que tem rolagem
        self.lb_aviso = tk.Label(f, bg=E.BRANCO, fg=E.AMBAR, font=E.F_NORMAL, justify="left", anchor="w")
        self.lb_previsao = tk.Label(f, bg=E.BRANCO, fg=E.TEXTO_SUAVE, font=E.F_NORMAL, justify="left", anchor="w")
        self.lb_titulo = tk.Label(f, bg=E.BRANCO, fg=E.TEXTO, font=E.F_NEGRITO, anchor="w")
        quebrar(self.lb_aviso).pack(side="bottom", fill="x", pady=(4, 0))
        quebrar(self.lb_previsao).pack(side="bottom", fill="x")
        self.lb_titulo.pack(side="bottom", fill="x", pady=(8, 0))
        linha = tk.Frame(f, bg=E.BRANCO)
        linha.pack(side="bottom", fill="x", pady=(6, 0))
        self.bt_editar = ttk.Button(linha, text="Editar mensagem", command=self.editar)
        self.bt_editar.pack(side="left")
        self.bt_teste = ttk.Button(linha, text="Enviar teste", command=self.testar)
        self.bt_teste.pack(side="left", padx=(6, 0))
        self.lb_para = tk.Label(f, bg=E.BRANCO, fg=E.TEXTO, font=E.F_NEGRITO, anchor="w", width=1)
        self.lb_para.pack(fill="x", pady=(0, 4))
        self.tx = tk.Text(f, bg=E.FUNDO_POSITIVO, fg=E.TEXTO, font=E.F_NORMAL, wrap="word", relief="flat", bd=0, padx=10, pady=8, height=1, width=1,
                          highlightthickness=0, cursor="arrow", state="disabled")
        self.tx.pack(fill="both", expand=True)

    def _montar_acoes(self):
        pe = ttk.Frame(self)
        pe.grid(row=2, column=0, columnspan=2, sticky="ew", pady=6)
        self.bt_recusar = ttk.Button(pe, text="Recusar as marcadas", command=self.recusar)
        self.bt_recusar.pack(side="left")
        self.bt_devolver = ttk.Button(pe, text="Voltar para aprovar", command=self.devolver)
        self.bt_aprovar = ttk.Button(pe, text="Aprovar", style="Accent.TButton", command=self.aprovar)
        self.bt_aprovar.pack(side="right")
        self.bt_parar = ttk.Button(pe, text="Parar envio", style="Perigo.TButton", command=self.parar)
        self.bt_parar.pack(side="right", padx=6)

    # ------------------------------------------------------------ dados
    def _mudou_fila(self):
        if self.winfo_ismapped():
            self.atualizar()
        self.ao_mudar()

    def _filtro(self) -> str:
        return self.cb.get()

    def _vagas(self) -> int:
        return max(0, B.LIMITE_DIA - B.na_fila())

    def atualizar(self):
        B.revisar()
        filtro, sel = self._filtro(), self.tv.selection()
        self.linhas = {str(b["id"]): b for b in B.listar(filtro)}
        aprovando = filtro == "Para aprovar"
        if aprovando:
            self.marcadas &= set(self.linhas)
            if self._marcar_de_novo and self.linhas:        # sugere o lote do dia; depois valem as marcas da pessoa
                self.marcadas, self._marcar_de_novo = set(list(self.linhas)[:self._vagas()]), False
        self.tv.heading("marca", text=SIM if aprovando else "")
        self.tv.heading("detalhe", text={"Para aprovar": "Tarefa", "Na fila": "Tarefa", "Enviadas": "Envio"}.get(filtro, "Motivo"))
        self.tv.delete(*self.tv.get_children())
        for n, (iid, b) in enumerate(self.linhas.items()):
            cor = {"sim": "bom", "saiu": "ruim"}.get(b["resposta"], "")
            self.tv.insert("", "end", iid=iid, tags=("impar" if n % 2 else "par", cor), values=(
                (SIM if iid in self.marcadas else NAO) if aprovando else "", b["empresa"], formatar_numero(b["numero"]).removeprefix("+55 "),
                "" if b["lead_id"] is None else "Com site" if b["site"] else "Sem site", self._detalhe(b)))
        ids = list(self.linhas)
        self.tv.selection_set([i for i in sel if i in self.linhas] or ids[:1])
        if ids:
            self.lb_vazio.place_forget()
        else:
            self.lb_vazio.configure(text=VAZIO[filtro])
            self.lb_vazio.place(relx=.5, rely=.5, anchor="center")
        self._mostrar()

    @staticmethod
    def _detalhe(b) -> str:
        if b["situacao"] in (B.ENVIADA, B.INCERTA):
            partes = (RESPOSTAS[b["resposta"]], "Conferir" if b["situacao"] == B.INCERTA else "", dia_hora(b["enviada_em"]))
            return " · ".join(p for p in partes if p)
        if b["situacao"] == B.ENVIANDO:
            return "Enviando agora"
        return b["tarefa"] if b["situacao"] in (B.PENDENTE, B.APROVADA) else " ".join((b["motivo"] or b["erro"] or B.NOMES[b["situacao"]]).split())

    def _atual(self):
        return next((self.linhas[i] for i in self.tv.selection() if i in self.linhas), None)

    # ------------------------------------------------------------ marcas
    def _clicou(self, ev):
        if self._filtro() != "Para aprovar" or self.tv.identify_column(ev.x) != "#1":
            return None
        regiao = self.tv.identify_region(ev.x, ev.y)
        if regiao == "heading":
            self.marcadas = set() if self.marcadas else set(self.linhas)
            self._remarcar()
        elif regiao == "cell":
            self._alternar([self.tv.identify_row(ev.y)])
        return None

    def _alternar(self, ids):
        if self._filtro() == "Para aprovar":
            self.marcadas ^= {i for i in ids if i in self.linhas}
            self._remarcar()

    def _marcar_primeiras(self):
        self.marcadas = set(list(self.linhas)[:self._vagas()])
        self._remarcar()

    def _desmarcar(self):
        self.marcadas = set()
        self._remarcar()

    def _remarcar(self):
        for i in self.linhas:
            self.tv.set(i, "marca", SIM if i in self.marcadas else NAO)
        self._mostrar()

    # ------------------------------------------------------------ mensagem e botões
    def _mostrar(self):
        agora, b, aprovando = datetime.now(), self._atual(), self._filtro() == "Para aprovar"
        n, vagas, na_fila = len(self.marcadas) if aprovando else 0, self._vagas(), B.na_fila()
        previstos = B.previsao(n, agora) if 0 < n <= vagas else []
        self.lb_para.configure(text=f"Para {b['empresa']}" if b else "")
        quando = previstos[0] if previstos else B.proximo_horario(agora)
        self.tx.configure(state="normal")
        self.tx.delete("1.0", "end")
        self.tx.insert("1.0", B.texto_final(b["texto"], quando) if b else "")
        self.tx.configure(state="disabled")
        total = qtd(len(self.linhas), "empresa", "empresas")
        self.lb_total.configure(text=f"{total}, {qtd(n, 'marcada', 'marcadas')}" if aprovando and self.linhas else total if self.linhas else "")
        titulo, texto = "", ""
        if n > vagas:
            titulo = f"Cada aprovação libera até {B.LIMITE_DIA}"
            texto = (f"Já há {na_fila} na fila. " if na_fila else "") + (f"Desmarque {n - vagas} para aprovar." if vagas else "Espere a fila andar para aprovar mais.")
        elif previstos:
            titulo = "Envio previsto"
            texto = texto_previsao(previstos, agora) + "\nUma a cada 5 minutos ou mais. Você pode parar a qualquer momento."
        elif na_fila:
            titulo = f"{qtd(na_fila, 'mensagem', 'mensagens')} na fila"
            texto = f"A próxima sai {self._quando(B.proximo_horario(agora), agora)}."
        self.lb_titulo.configure(text=titulo)
        self.lb_previsao.configure(text=texto)
        aviso = "" if na_fila else B.aviso() and f"O último envio parou: {B.aviso()}"
        if aprovando and self.linhas and not B.teste():
            aviso = "Antes do primeiro lote, envie um teste para o seu próprio número."
        self.lb_aviso.configure(text=aviso)
        for bt, vale in ((self.bt_editar, b and b["situacao"] == B.PENDENTE), (self.bt_teste, b), (self.bt_recusar, n),
                         (self.bt_devolver, b and b["situacao"] == B.RECUSADA), (self.bt_aprovar, 0 < n <= vagas and not self._ocupada),
                         (self.bt_marcar, aprovando and self.linhas), (self.bt_nenhuma, n)):
            bt.state(["!disabled" if vale else "disabled"])
        self.bt_aprovar.configure(text="Conferindo…" if self._ocupada else f"Aprovar {qtd(n, 'mensagem', 'mensagens')}" if n else "Aprovar")
        for bt, vale, lado in ((self.bt_recusar, aprovando, "left"), (self.bt_devolver, self._filtro() == "Não enviadas", "left"), (self.bt_parar, na_fila, "right")):
            if vale and not bt.winfo_manager():
                bt.pack(side=lado, padx=6 if lado == "right" else 0)
            elif not vale:
                bt.pack_forget()

    @staticmethod
    def _quando(h, agora) -> str:
        dia = {agora.date(): "hoje", (agora + timedelta(days=1)).date(): "amanhã"}.get(h.date(), f"em {h:%d/%m}")
        return "em instantes" if h <= agora + timedelta(seconds=30) else f"{dia}, às {h:%H:%M}"

    # ------------------------------------------------------------ ações
    def editar(self):
        b = self._atual()
        if b:
            j = JanelaEditar(self, b)
            self.wait_window(j)
            if j.salvou and self.winfo_exists():
                self.atualizar()

    def testar(self):
        b = self._atual()
        if not b:
            return
        if not D.configurado() or not D.ativo():
            return E.erro(self, "Configure e ative a integração na tela WhatsApp Connect.", "Enviar teste")
        j = JanelaTeste(self, B.texto_final(b["texto"], datetime.now()))
        self.wait_window(j)
        if self.winfo_exists():
            self.atualizar()

    def recusar(self):
        n = len(self.marcadas)
        if E.confirmar(self, "Recusar", f"Recusar {qtd(n, 'mensagem', 'mensagens')}?\n\nEssas empresas não recebem boas-vindas, nem se aparecerem em outra "
                                        "busca. Você pode voltar atrás em Mostrar > Não enviadas."):
            B.recusar(map(int, self.marcadas))
            self._refazer()

    def devolver(self):
        b = self._atual()
        if b:
            B.devolver([b["id"]])
            self._refazer()

    def parar(self):
        n = B.parar("Você parou.")
        self.app.avisar(f"Envio parado: {qtd(n, 'mensagem voltou', 'mensagens voltaram')} para aprovar")
        self._refazer()

    def _refazer(self):
        self._marcar_de_novo = True
        self.atualizar()
        self.ao_mudar()

    def aprovar(self):
        acesso.exigir("envios.liberar")
        ids, agora = [int(i) for i in self.linhas if i in self.marcadas], datetime.now()
        try:
            B.conferir_aprovacao(ids)
        except (ValueError, ErroEvolution) as exc:
            self.atualizar()
            return E.erro(self, str(exc), "Aprovar mensagens")
        if not E.confirmar(self, "Aprovar mensagens", f"Enviar boas-vindas para {qtd(len(ids), 'empresa', 'empresas')}?\n\n"
                           f"{texto_previsao(B.previsao(len(ids), agora), agora)}\n\nEstas empresas ainda não autorizaram receber mensagens. "
                           "Se muitas reclamarem, o WhatsApp pode bloquear o seu número."):
            return
        self._ocupada = True
        self._mostrar()

        def fim(r, erro):
            self._ocupada = False
            if not self.winfo_exists():
                return
            self._marcar_de_novo = r is not None
            self.atualizar()
            self.ao_mudar()
            if erro:
                return E.erro(self, erro, "Aprovar mensagens")
            texto = f"{qtd(r['aprovadas'], 'mensagem aprovada', 'mensagens aprovadas')}"
            if r["sem_whatsapp"]:
                texto += f" · {qtd(r['sem_whatsapp'], 'número sem WhatsApp saiu', 'números sem WhatsApp saíram')} da lista"
            self.app.avisar(texto)
        self.app.fila.aprovar_boas_vindas(ids, fim)
