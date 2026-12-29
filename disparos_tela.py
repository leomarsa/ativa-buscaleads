"""Abas Campanhas e Respostas da tela Campanhas, e a janela que cria uma campanha em três passos."""
import re
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, ttk

import acesso
import campanhas_dados
import disparos as C
import estilo as E
import imagens
import permissoes as P
import ui_icons as UI
import whatsapp_dados as D
from campanhas import JanelaAutorizacao, qtd
from componentes import data_br, restringir
from whatsapp_api import ErroEvolution, formatar_numero

CORES = {C.ANDAMENTO: E.POSITIVO, C.PAUSADA: E.AMBAR, C.CANCELADA: E.TEXTO_SUAVE}
CORES_DESTINO = {"enviada": E.POSITIVO, "falha": E.NEGATIVO, "incerta": E.AMBAR, "fora": E.TEXTO_SUAVE}
RESPOSTAS = {"": "", "respondeu": "Respondeu", "saiu": "Pediu para sair"}
FUNDO_CONVERSA = "#E9E2D8"
MARCAS = re.compile(r"(?<!\w)([*_~])(?=\S)(.+?)(?<=\S)\1(?!\w)")


def quando(t: datetime) -> str:
    return f"{t:%d/%m} às {t:%H:%M}" if t.date() != datetime.now().date() else f"hoje às {t:%H:%M}"


class AbaCampanhas(ttk.Frame):
    def __init__(self, pai, app):
        super().__init__(pai)
        self.app, self._id = app, None
        barra = ttk.Frame(self)
        barra.pack(fill="x", pady=(0, 6))
        UI.botao(ttk.Button(barra, text="Nova campanha", style="Accent.TButton", command=self.nova), "novo", E.BRANCO).pack(side="left", padx=(0, 4))
        self.bt_abrir = ttk.Button(barra, text="Abrir", command=self.abrir)
        self.bt_enviar = ttk.Button(barra, text="Pausar", command=self.pausar_ou_retomar)
        self.bt_duplicar = ttk.Button(barra, text="Duplicar", command=self.duplicar)
        self.bt_fim = ttk.Button(barra, text="Excluir", style="Perigo.TButton", command=self.excluir_ou_encerrar)
        for b in (self.bt_abrir, self.bt_enviar, self.bt_duplicar, self.bt_fim):
            b.pack(side="left", padx=(0, 4))
        restringir("envios.liberar", self.bt_enviar)
        q, self.tv = E.tabela_com_rolagem(self, (
            ("nome", "Campanha", 240, "w"), ("lista", "Lista", 180, "w"), ("situacao", "Situação", 120, "center"),
            ("enviadas", "Enviadas", 90, "center"), ("falhas", "Falhas", 75, "center"), ("respostas", "Respostas", 90, "center"),
            ("saidas", "Saídas", 75, "center"), ("detalhe", "Andamento", 280, "w")), alturas=5, selectmode="browse")
        q.pack(fill="x")
        for k, cor in CORES.items():
            self.tv.tag_configure(k, foreground=cor)
        self.tv.bind("<<TreeviewSelect>>", self._escolheu)
        self.tv.bind("<Double-1>", lambda e: self.abrir() if self.tv.identify_region(e.x, e.y) == "cell" else None)
        f = ttk.Frame(self)
        f.pack(fill="x", pady=(8, 7))
        self.lb_nome = ttk.Label(f, style="Titulo.TLabel")
        self.lb_nome.pack(side="left", padx=(0, 14))
        self.lb = ttk.Label(f, style="Suave.TLabel")
        self.lb.pack(side="left")
        self.barra = ttk.Progressbar(self, style="Progresso.Horizontal.TProgressbar", maximum=1)
        q, self.tv_dest = E.tabela_com_rolagem(self, (
            ("empresa", "Empresa", 240, "w"), ("numero", "Número", 160, "center"), ("situacao", "Envio", 110, "center"),
            ("em", "Data", 145, "center"), ("resposta", "Resposta", 120, "center"), ("detalhe", "Detalhe", 340, "w")),
            alturas=4, selectmode="browse")
        q.pack(fill="both", expand=True)
        for k, cor in CORES_DESTINO.items():
            self.tv_dest.tag_configure(k, foreground=cor)
        app.fila.ouvintes.append(self.atualizar)

    # ------------------------------------------------------------ tabelas
    def atualizar(self):
        self.campanhas = {str(c["id"]): c for c in C.campanhas()}
        if str(self._id) not in self.campanhas:
            self._id = int(next(iter(self.campanhas))) if self.campanhas else None
        self.tv.delete(*self.tv.get_children())
        for n, (iid, c) in enumerate(self.campanhas.items()):
            self.tv.insert("", "end", iid=iid, tags=("impar" if n % 2 else "par", c["situacao"]), values=(
                c["nome"], c["lista"], C.NOMES[c["situacao"]], f"{c['enviadas']} de {c['total']}" if c["total"] else "",
                c["falhas"] or "", c["respostas"] or "", c["saidas"] or "", self._andamento(c)))
        if self._id:
            self.tv.selection_set(str(self._id))
        self._detalhes()

    @staticmethod
    def _andamento(c):
        if c["situacao"] == C.ANDAMENTO:
            return "Próximo envio " + quando(C.proximo_horario(c, datetime.now(), *C.ritmo())) if c["na_fila"] else "Terminando"
        if c["situacao"] == C.RASCUNHO:
            return "Pronta para iniciar" if C.teste_valido(c) else "Falta enviar o teste"
        return c["motivo"] if c["situacao"] == C.PAUSADA else f"Terminou em {data_br(c['concluida_em'])}"

    def _escolheu(self, _):
        sel = self.tv.selection()
        if sel and int(sel[0]) != self._id:
            self._id = int(sel[0])
            self._detalhes()

    def _atual(self):
        return self.campanhas.get(str(self._id))

    def _detalhes(self):
        c = self._atual()
        s = c["situacao"] if c else ""
        self.bt_enviar.configure(text={C.ANDAMENTO: "Pausar", C.PAUSADA: "Retomar"}.get(s, "Iniciar"))
        self.bt_fim.configure(text="Excluir" if s in ("", C.RASCUNHO) else "Encerrar")
        for b, ativo in ((self.bt_abrir, c), (self.bt_duplicar, c), (self.bt_enviar, s in (C.ANDAMENTO, C.PAUSADA, C.RASCUNHO)),
                         (self.bt_fim, s in (C.RASCUNHO, C.PAUSADA, C.ANDAMENTO))):
            b.state(["!disabled" if ativo else "disabled"])
        self.tv_dest.delete(*self.tv_dest.get_children())
        destinos = C.destinatarios(c["id"]) if c else []
        for n, d in enumerate(destinos):
            self.tv_dest.insert("", "end", tags=("impar" if n % 2 else "par", d["situacao"]), values=(
                d["empresa"], formatar_numero(d["numero"]), C.NOMES_DESTINO[d["situacao"]], data_br(d["enviada_em"]) if d["enviada_em"] else "",
                RESPOSTAS[d["resposta"]], d["motivo"] or d["erro"]))
        fila = self.app.fila
        if not c:
            texto = "Crie uma campanha para começar. Ela só vai para empresas com autorização registrada."
        elif s == C.RASCUNHO:
            texto = "As empresas aparecem aqui quando a campanha começar."
        else:
            texto = "Os envios só andam com o programa aberto."
            if fila.erro_leitura:
                texto += f" Última consulta de respostas falhou: {fila.erro_leitura}"
            elif fila.ultima_leitura:
                texto += f" Respostas lidas às {fila.ultima_leitura:%H:%M}."
            texto = f"{c['enviadas']} de {qtd(c['total'], 'enviada', 'enviadas')} · {texto}"
        self.lb.configure(text=texto)
        self.lb_nome.configure(text=c["nome"] if c else "Nenhuma campanha")
        if c and c["total"]:
            self.barra.configure(maximum=c["total"], value=c["enviadas"])
            self.barra.pack(fill="x", pady=(0, 8), after=self.lb.master)
        else:
            self.barra.pack_forget()

    # ------------------------------------------------------------ ações
    def _janela(self, c, passo=0):
        j = JanelaCampanha(self, self.app, c, passo)
        self.wait_window(j)
        if self.winfo_exists():
            self._id = j.c["id"] or self._id
            self.atualizar()

    def nova(self):
        self._janela(C.nova())

    def abrir(self):
        if self._atual():
            self._janela(self._atual())

    def pausar_ou_retomar(self):
        acesso.exigir("envios.liberar")
        c = self._atual()
        if c["situacao"] == C.RASCUNHO:
            return self._janela(c, 2)
        if c["situacao"] == C.ANDAMENTO:
            C.pausar(c["id"])
            return self.atualizar()
        if E.confirmar(self, "Retomar campanha", f'Retomar "{c["nome"]}"?\n\nFaltam {qtd(c["na_fila"], "empresa", "empresas")}. '
                                                 "Quem já recebeu não recebe de novo."):
            self.app.avisar("Conferindo o servidor…")
            self.app.fila.iniciar(c["id"], self._retomou)

    def _retomou(self, erro):
        self.atualizar()
        if erro:
            return E.erro(self, erro, "Retomar campanha")
        self.app.avisar("Campanha em andamento")

    def duplicar(self):
        self._id = C.duplicar(self._id)
        self.atualizar()

    def excluir_ou_encerrar(self):
        c = self._atual()
        if c["situacao"] == C.RASCUNHO:
            if E.confirmar(self, "Excluir campanha", f'Excluir o rascunho "{c["nome"]}"?'):
                C.excluir(c["id"])
                self.atualizar()
        elif E.confirmar(self, "Encerrar campanha", f'Encerrar "{c["nome"]}"?\n\n{qtd(c["na_fila"], "empresa que falta", "empresas que faltam")} '
                                                    "não vai receber. Não dá para retomar depois." if c["na_fila"] == 1 else
                         f'Encerrar "{c["nome"]}"?\n\n{c["na_fila"]} empresas ainda na fila não vão receber. Não dá para retomar depois.'):
            C.encerrar(c["id"])
            self.atualizar()


class AbaRespostas(ttk.Frame):
    def __init__(self, pai, app, ao_mudar, boas_vindas=False):
        """boas_vindas: só as respostas às mensagens do Copiloto."""
        super().__init__(pai)
        self.app, self.ao_mudar, self.boas_vindas = app, ao_mudar, boas_vindas
        ttk.Label(self, text="Quem responde só SIM fica autorizado; quem responde SAIR é bloqueado. As outras respostas esperam a sua decisão." if boas_vindas else
                  "Respostas de quem recebeu mensagem do programa. Quem responde SAIR é bloqueado sozinho.",
                  style="Suave.TLabel").pack(anchor="w", pady=(0, 6))
        barra = ttk.Frame(self)
        barra.pack(fill="x", pady=(0, 6))
        self.bt_ler = ttk.Button(barra, text="Ler respostas agora", style="Accent.TButton", command=self.ler)
        self.bt_autorizou = ttk.Button(barra, text="Registrar autorização", command=self.autorizou)
        self.bt_nao_quer = ttk.Button(barra, text="Não quer receber", command=self.nao_quer)
        for b in (self.bt_ler, self.bt_autorizou, self.bt_nao_quer):
            b.pack(side="left", padx=(0, 4))
        self.lb = ttk.Label(barra, style="Suave.TLabel")
        self.lb.pack(side="left", padx=8)
        q, self.tv = E.tabela_com_rolagem(self, (
            ("em", "Data", 145, "center"), ("empresa", "Empresa", 220, "w"), ("numero", "Número", 160, "center"),
            ("texto", "Resposta", 380, "w"), ("campanha", "Campanha", 180, "w"), ("situacao", "Situação", 135, "center")),
            ocultaveis=("campanha",) if boas_vindas else (), selectmode="browse")
        q.pack(fill="both", expand=True)
        for k, cor in ((P.AUTORIZOU, E.POSITIVO), (P.NAO_QUER, E.NEGATIVO)):
            self.tv.tag_configure(k, foreground=cor)
        self.tv.bind("<<TreeviewSelect>>", lambda e: self._estado())
        app.fila.ouvintes.append(self.atualizar)

    def atualizar(self):
        sel = self.tv.selection()
        self.tv.delete(*self.tv.get_children())
        self.respostas = {str(r["id"]): r for r in C.respostas() if r["boas_vinda_id"] or not self.boas_vindas}
        for n, (iid, r) in enumerate(self.respostas.items()):
            self.tv.insert("", "end", iid=iid, tags=("impar" if n % 2 else "par", r["situacao"]), values=(
                data_br(r["recebida_em"]), r["empresa"], formatar_numero(r["numero"]), " ".join(r["texto"].split()), r["campanha"],
                P.NOMES[r["situacao"]]))
        self.tv.selection_set([i for i in sel if i in self.respostas])
        f = self.app.fila
        texto = f"Lidas às {f.ultima_leitura:%H:%M}." if f.ultima_leitura else ""
        if f.sem_numero:
            texto += " " + qtd(f.sem_numero, "conversa veio", "conversas vieram") + " sem o número: confira no WhatsApp se alguém pediu SAIR."
        self.lb.configure(text=texto, foreground=E.AMBAR if f.sem_numero else E.TEXTO_SUAVE)
        self._estado()

    def _atual(self):
        return next((self.respostas[i] for i in self.tv.selection()), None)

    def _estado(self):
        r = self._atual()
        self.bt_autorizou.state(["!disabled" if r and r["situacao"] != P.AUTORIZOU else "disabled"])
        self.bt_nao_quer.state(["!disabled" if r and r["situacao"] != P.NAO_QUER else "disabled"])

    def ler(self):
        if not D.ativo():
            return E.erro(self, "Configure e ative a integração na tela WhatsApp Connect.", "Respostas")
        self.bt_ler.state(["disabled"])
        self.lb.configure(text="Lendo…")

        def fim(r, erro):
            self.bt_ler.state(["!disabled"])
            self.atualizar()
            if erro:
                return E.erro(self, erro, "Respostas")
            self.app.avisar(qtd(r["novas"], "resposta nova", "respostas novas") if r["novas"] else "Nenhuma resposta nova")
            self.ao_mudar()
        self.app.fila.ler(fim)

    def autorizou(self):
        r = self._atual()
        if r["situacao"] == P.NAO_QUER and not E.confirmar(self, "Registrar autorização", "Este número pediu para não receber mensagens.\n\n"
                                                           "Continue só se a própria empresa voltou a autorizar."):
            return
        j = JanelaAutorizacao(self, [{"_numero": r["numero"], "nome": r["empresa"] or formatar_numero(r["numero"])}])
        j.cb.set("Resposta no WhatsApp")
        j.en_data.delete(0, "end")
        j.en_data.insert(0, data_br(r["recebida_em"])[:10])
        j.en_obs.insert(0, f"Respondeu: {' '.join(r['texto'].split())[:80]}")
        self.wait_window(j)
        if j.registrou:
            self.atualizar()
            self.ao_mudar()

    def nao_quer(self):
        r = self._atual()
        nome = r["empresa"] or formatar_numero(r["numero"])
        if E.confirmar(self, "Não quer receber", f'Marcar "{nome}" como não quer receber?\n\nO programa deixa de enviar mensagens para o número.'):
            P.registrar([r["numero"]], P.NAO_QUER, "Resposta no WhatsApp", observacao=f"Respondeu: {' '.join(r['texto'].split())[:80]}")
            self.atualizar()
            self.ao_mudar()


class Previa(tk.Frame):
    """A mensagem como aparece na conversa do celular: imagem, texto com negrito e itálico, e horário."""

    LARGURA = 270

    def __init__(self, pai):
        super().__init__(pai, bg=E.NOITE, padx=6, pady=8)
        topo = tk.Frame(self, bg=E.NOITE)
        topo.pack(fill="x", pady=(0, 6))
        self.lb_nome = tk.Label(topo, bg=E.NOITE, fg=E.BRANCO, font=E.F_NEGRITO, anchor="w")
        self.lb_nome.pack(fill="x", padx=6)
        fundo = tk.Frame(self, bg=FUNDO_CONVERSA, padx=8, pady=8)
        fundo.pack(fill="both", expand=True)
        largura = round(self.LARGURA * max(1.0, self.winfo_fpixels("1i") / 96))
        self._px = largura - 28
        quadro = tk.Frame(fundo, bg=FUNDO_CONVERSA, width=largura)
        quadro.pack(fill="both", expand=True)
        quadro.pack_propagate(False)
        self.tx = tk.Text(quadro, bg=E.BRANCO, fg=E.TEXTO, font=E.F_NORMAL, wrap="word", relief="flat", bd=0, padx=8, pady=8,
                          highlightthickness=0, cursor="arrow", state="disabled")
        self.tx.pack(fill="both", expand=True)
        for marca, fonte in (("*", E.F_NEGRITO), ("_", E.fonte(10, "italic")), ("~", E.fonte(10, "overstrike"))):
            self.tx.tag_configure(marca, font=fonte)
        self.tx.tag_configure("imagem", justify="center")
        self.tx.tag_configure("hora", font=E.F_PEQUENA, foreground=E.TEXTO_SUAVE, justify="right")
        self._img, self._nome_img = None, ""

    def mostrar(self, empresa, texto, imagem):
        self.lb_nome.configure(text=empresa)
        if imagem != self._nome_img:
            self._nome_img, self._img = imagem, self._carregar(imagem) if imagem else None
        self.tx.configure(state="normal")
        self.tx.delete("1.0", "end")
        if self._img:
            self.tx.image_create("end", image=self._img)
            self.tx.insert("end", "\n")
            self.tx.tag_add("imagem", "1.0", "2.0")
        i = 0
        for m in MARCAS.finditer(texto):
            self.tx.insert("end", texto[i:m.start()])
            self.tx.insert("end", m[2], m[1])
            i = m.end()
        self.tx.insert("end", texto[i:] + "\n")
        self.tx.insert("end", f"{datetime.now():%H:%M}", "hora")
        self.tx.configure(state="disabled")

    def _carregar(self, nome):
        from PIL import Image, ImageTk
        try:
            with Image.open(imagens.caminho(nome)) as img:
                img.thumbnail((self._px, round(self._px * .68)))        # menor que no celular, para o texto aparecer inteiro
                return ImageTk.PhotoImage(img, master=self)
        except OSError:
            return None


class JanelaCampanha(tk.Toplevel):
    """Três passos: mensagem, disparo, teste e revisão. Nada é enviado às empresas sem a confirmação do último passo."""

    PASSOS = ("1. Mensagem", "2. Disparo", "3. Teste e revisão")

    def __init__(self, pai, app, c, passo=0):
        super().__init__(pai, bg=E.FUNDO)
        self.app, self.c, self.ocupada, self.imagem = app, dict(c), False, c["imagem"]
        self.fixa = c["situacao"] != C.RASCUNHO                             # mensagem e lista não mudam depois do início
        self.fechada = c["situacao"] not in (C.RASCUNHO, C.PAUSADA)
        self.title(c["nome"] or "Nova campanha")
        self.transient(pai.winfo_toplevel())
        self.resizable(False, False)
        f = ttk.Frame(self, padding=(14, 12))
        f.pack(fill="both", expand=True)
        pe = ttk.Frame(f)
        pe.pack(side="bottom", fill="x", pady=(10, 0))
        self.previa = Previa(f)
        self.previa.pack(side="right", fill="y", padx=(12, 0))
        self.nb = ttk.Notebook(f)
        self.nb.pack(side="left", fill="both", expand=True)
        for titulo, montar in zip(self.PASSOS, (self._montar_mensagem, self._montar_disparo, self._montar_revisao)):
            q = ttk.Frame(self.nb, padding=12)
            q.columnconfigure(1, weight=1)
            self.nb.add(q, text=titulo)
            montar(q)
        self.bt = ttk.Button(pe, style="Accent.TButton", command=self._avancar)
        self.bt.pack(side="right")
        self.bt_salvar = ttk.Button(pe, text="Salvar", command=self.salvar)
        self.bt_salvar.pack(side="right", padx=6)
        ttk.Button(pe, text="Fechar", command=self.fechar).pack(side="right")
        self.lb_pe = ttk.Label(pe, style="Suave.TLabel")
        self.lb_pe.pack(side="left")
        self.nb.bind("<<NotebookTabChanged>>", lambda e: self._mudou_passo())
        self.protocol("WM_DELETE_WINDOW", self.fechar)
        self.bind("<Escape>", lambda e: self.fechar())
        self._preencher()
        self._gravado = self._digitado()
        self.nb.select(passo)
        self._mudou_passo()
        E.centralizar(self, pai.winfo_toplevel())
        self.grab_set()
        self.en_nome.focus_set()

    @staticmethod
    def _linha(q, n, rotulo, widget, **kw):
        ttk.Label(q, text=rotulo).grid(row=n, column=0, sticky="nw", padx=(0, 12), pady=6)
        widget.grid(row=n, column=1, sticky="w", pady=4, **kw)
        return widget

    # ------------------------------------------------------------ passo 1
    def _montar_mensagem(self, q):
        self.en_nome = self._linha(q, 0, "Campanha", ttk.Entry(q, width=52))
        self.listas = campanhas_dados.listas()
        self.cb_lista = self._linha(q, 1, "Lista", ttk.Combobox(q, state="readonly", width=50,
                                                               values=[f"{l['nome']} ({l['total']})" for l in self.listas]))
        self.cb_lista.bind("<<ComboboxSelected>>", lambda e: self._previa())
        m = self._linha(q, 2, "Material", ttk.Frame(q))
        self.cb_modelo = ttk.Combobox(m, state="readonly", width=24)
        self.cb_modelo.pack(side="left")
        self.cb_modelo.bind("<<ComboboxSelected>>", lambda e: self._usar_modelo())
        self.bt_modelo = [ttk.Button(m, text="Salvar em Marketing", style="Mini.TButton", command=self._salvar_modelo),]
        for b in self.bt_modelo:
            b.pack(side="left", padx=(6, 0))
        self._listar_modelos()
        i = self._linha(q, 3, "Imagem", ttk.Frame(q))
        self.bt_imagem = [ttk.Button(i, text="Escolher imagem", style="Mini.TButton", command=self._escolher_imagem),
                          ttk.Button(i, text="Retirar", style="Mini.TButton", command=lambda: self._definir_imagem(""))]
        for b in self.bt_imagem:
            b.pack(side="left", padx=(0, 6))
        self.lb_imagem = ttk.Label(i, style="Suave.TLabel")
        self.lb_imagem.pack(side="left")
        t = self._linha(q, 4, "Mensagem", ttk.Frame(q))
        campos = ttk.Frame(t)
        campos.pack(fill="x", pady=(0, 4))
        self.bt_campos = [ttk.Button(campos, text=texto, style="Mini.TButton", command=acao) for texto, acao in (
            ("+ nome", lambda: self._inserir("{nome}")), ("+ cidade", lambda: self._inserir("{cidade}")),
            ("+ categoria", lambda: self._inserir("{categoria}")), ("Negrito", lambda: self._envolver("*")),
            ("Itálico", lambda: self._envolver("_")))]
        for b in self.bt_campos:
            b.pack(side="left", padx=(0, 4))
        self.tx = E.area_texto(t, width=54, height=9, undo=True)
        self.tx.pack(anchor="w")
        self.tx.bind("<<Modified>>", self._digitou)
        self.lb_tamanho = ttk.Label(t, style="Suave.TLabel")
        self.lb_tamanho.pack(anchor="w", pady=(4, 0))

    def _listar_modelos(self, escolher=""):
        self.modelos = {m["nome"]: m for m in C.modelos()}
        self.cb_modelo.configure(values=list(self.modelos))
        self.cb_modelo.set(escolher)

    def _usar_modelo(self):
        m = self.modelos[self.cb_modelo.get()]
        if self._texto() and self._texto() not in [C.nova()["texto"].strip(), *(x["texto"] for x in self.modelos.values())] and not \
                E.confirmar(self, "Usar material", "Trocar a mensagem escrita pela do material?"):
            return self.cb_modelo.set("")
        self.tx.delete("1.0", "end")
        self.tx.insert("1.0", m["texto"])
        self._definir_imagem(m["imagem"])

    def _salvar_modelo(self):
        nome = E.pedir_texto("Salvar em Marketing", "Nome do material", self.cb_modelo.get() or self.en_nome.get(), self)
        if nome is None:
            return
        nome = " ".join(nome.split())[:80]
        if nome in self.modelos and not E.confirmar(self, "Salvar em Marketing", f'Substituir o material "{nome}"?'):
            return
        try:
            C.salvar_modelo(nome, self._texto(), self.imagem)
        except ValueError as exc:
            return E.erro(self, str(exc), "Salvar em Marketing")
        self._listar_modelos(nome)

    def _escolher_imagem(self):
        arquivo = filedialog.askopenfilename(parent=self, title="Escolher imagem", filetypes=[("Imagens", "*.jpg *.jpeg *.png")])
        if arquivo:
            try:
                self._definir_imagem(imagens.guardar(arquivo))
            except ValueError as exc:
                E.erro(self, str(exc), "Imagem")

    def _definir_imagem(self, nome):
        self.imagem = nome
        self._previa()

    def _inserir(self, texto):
        self.tx.insert("insert", texto)
        self.tx.focus_set()

    def _envolver(self, marca):
        if self.tx.tag_ranges("sel"):
            inicio, fim = self.tx.index("sel.first"), self.tx.index("sel.last")
            self.tx.insert(fim, marca)
            self.tx.insert(inicio, marca)
        else:
            self.tx.insert("insert", marca * 2)
            self.tx.mark_set("insert", "insert-1c")
        self.tx.focus_set()

    def _digitou(self, _):
        if self.tx.edit_modified():
            self.tx.edit_modified(False)
            self._previa()

    def _texto(self):
        return self.tx.get("1.0", "end").strip()

    def _lista_id(self):
        i = self.cb_lista.current()
        return self.listas[i]["id"] if i >= 0 else None

    def _previa(self):
        texto, lista = self._texto(), self._lista_id()
        empresas = campanhas_dados.empresas(lista) if lista else []
        exemplo = next(iter(empresas), {"nome": "Farmácia Exemplo", "cidade": "Cuiabá", "categoria": "Farmácia"})
        self.exemplo = C.montar(texto, exemplo)
        self.previa.mostrar(exemplo["nome"], self.exemplo, self.imagem)
        self.lb_tamanho.configure(text=f"{len(self.exemplo)} de {C.limite(self.imagem)} caracteres. A identificação e o SAIR entram sozinhos.",
                                  foreground=E.NEGATIVO if len(self.exemplo) > C.limite(self.imagem) else E.TEXTO_SUAVE)
        self.lb_imagem.configure(text="Imagem escolhida" if self.imagem else "JPG ou PNG. Opcional.")

    # ------------------------------------------------------------ passo 2
    def _montar_disparo(self, q):
        self.en_inicio = self._linha(q, 0, "Começa em", ttk.Entry(q, width=12))
        d = self._linha(q, 1, "Dias da semana", ttk.Frame(q))
        self.v_dias = []
        for nome in C.DIAS:
            v = tk.BooleanVar(self)
            self.v_dias.append(v)
            ttk.Checkbutton(d, text=nome, variable=v).pack(side="left", padx=(0, 8))
        h = self._linha(q, 2, "Horário", ttk.Frame(q))
        self.en_de, self.en_ate = ttk.Entry(h, width=7), ttk.Entry(h, width=7)
        for w in (ttk.Label(h, text="das"), self.en_de, ttk.Label(h, text="às"), self.en_ate):
            w.pack(side="left", padx=(0, 6))
        n = self._linha(q, 3, "Limite por dia", ttk.Frame(q))
        self.sp_limite = ttk.Spinbox(n, from_=1, to=C.MAX_DIA, width=6)
        self.sp_limite.pack(side="left")
        ttk.Label(n, text="mensagens, somando todas as campanhas", style="Suave.TLabel").pack(side="left", padx=6)
        n = self._linha(q, 4, "Intervalo", ttk.Frame(q))
        self.sp_intervalo = ttk.Spinbox(n, from_=1, to=C.MAX_INTERVALO, width=6)
        self.sp_intervalo.pack(side="left")
        ttk.Label(n, text="minutos entre uma mensagem e outra", style="Suave.TLabel").pack(side="left", padx=6)
        ttk.Label(q, wraplength=430, style="Suave.TLabel", justify="left", text=(
            "Comece com até 30 por dia. Volume alto em pouco tempo aumenta o risco de o WhatsApp bloquear o número.\n\n"
            "A campanha pausa sozinha se o WhatsApp desconectar, se houver 3 falhas seguidas, se as respostas não puderem ser lidas "
            "ou se mais de 5% pedirem para sair, depois de 20 envios.")).grid(
            row=5, column=0, columnspan=2, sticky="w", pady=(14, 0))

    # ------------------------------------------------------------ passo 3
    def _montar_revisao(self, q):
        ttk.Label(q, text="Teste", style="Titulo.TLabel").grid(row=0, column=0, columnspan=2, sticky="w")
        t = self._linha(q, 1, "Enviar para", ttk.Frame(q))
        self.autorizados = [a for a in D.autorizados() if a["ativo"]]
        self.cb_teste = ttk.Combobox(t, state="readonly", width=32,
                                     values=[f"{a['nome']} {formatar_numero(a['numero'])}".strip() for a in self.autorizados])
        if self.autorizados:
            self.cb_teste.current(0)
        self.cb_teste.pack(side="left")
        self.bt_teste = ttk.Button(t, text="Enviar teste", command=self.enviar_teste)
        self.bt_teste.pack(side="left", padx=6)
        self.lb_teste = ttk.Label(q, wraplength=460, justify="left")
        self.lb_teste.grid(row=2, column=0, columnspan=2, sticky="w", pady=(2, 14))
        ttk.Label(q, text="Revisão", style="Titulo.TLabel").grid(row=3, column=0, columnspan=2, sticky="w")
        self.lb_recebem = ttk.Label(q, font=E.F_NEGRITO, wraplength=460, justify="left")
        self.lb_recebem.grid(row=4, column=0, columnspan=2, sticky="w", pady=(6, 2))
        self.lb_fora = ttk.Label(q, wraplength=460, justify="left")
        self.lb_fora.grid(row=5, column=0, columnspan=2, sticky="w")
        self.lb_prazo = ttk.Label(q, wraplength=460, justify="left")
        self.lb_prazo.grid(row=6, column=0, columnspan=2, sticky="w", pady=(10, 0))

    def _revisar(self):
        """Mostra o que vale para o conteúdo gravado."""
        c = self.c
        if not self.autorizados:
            texto, cor = "Cadastre um número seu em WhatsApp Connect, na aba Números autorizados, e volte aqui.", E.AMBAR
        elif c["id"] and C.teste_valido(c):
            texto, cor = "Teste enviado. Confira no celular se a mensagem chegou como na prévia.", E.POSITIVO
        else:
            texto, cor = "Envie o teste e confira no celular antes de iniciar.", E.TEXTO_SUAVE
        self.lb_teste.configure(text=texto, foreground=cor)
        self.bt_teste.state(["!disabled" if self.autorizados and not self.fechada else "disabled"])
        if self.fixa:
            n, fora, sem_verificar = c.get("na_fila", 0), {}, 0
            self.lb_recebem.configure(text=f"{qtd(c.get('enviadas', 0), 'enviada', 'enviadas')} e {n} na fila")
        else:
            p = C.publico(c)
            n, fora, sem_verificar = len(p["recebem"]), p["fora"], p["sem_verificar"]
            self.lb_recebem.configure(text=qtd(n, "empresa vai receber", "empresas vão receber") if n else "Nenhuma empresa pode receber ainda")
        partes = []
        if fora:
            partes.append("Ficam de fora: " + ", ".join(f"{m.lower().replace('whatsapp', 'WhatsApp')} ({k})" for m, k in fora.items()) + ".")
        if fora.get("Sem autorização"):
            partes.append("Registre a autorização de cada empresa na aba Listas.")
        if sem_verificar:
            partes.append(qtd(sem_verificar, "número ainda não foi verificado", "números ainda não foram verificados") + " no WhatsApp.")
        self.lb_fora.configure(text="\n".join(partes))
        prazo = C.previsao(c, n)
        self.lb_prazo.configure(text=f"Primeiro envio {quando(prazo[0])}, último {quando(prazo[1])}, com o programa aberto nesse período."
                                if prazo and not self.fechada else "")
        self._pode_iniciar = bool(n and c["id"] and C.teste_valido(c) and not self.fixa)

    # ------------------------------------------------------------ janela
    def _preencher(self):
        c = self.c
        self.en_nome.insert(0, c["nome"])
        i = next((i for i, l in enumerate(self.listas) if l["id"] == c["lista_id"]), 0 if self.listas and not c["id"] else -1)
        if i >= 0:
            self.cb_lista.current(i)
        self.tx.insert("1.0", c["texto"])
        self.en_inicio.insert(0, data_br(c["inicio"])[:10])
        for n, v in enumerate(self.v_dias):
            v.set(str(n) in c["dias"])
        self.en_de.insert(0, c["hora_inicio"])
        self.en_ate.insert(0, c["hora_fim"])
        self.sp_limite.insert(0, c["limite_dia"])
        self.sp_intervalo.insert(0, c["intervalo_min"])
        self._previa()
        if self.fixa:
            for w in (self.cb_lista, self.cb_modelo, *self.bt_modelo[1:], *self.bt_imagem, *self.bt_campos):
                w.state(["disabled"])
            self.tx.configure(state="disabled", fg=E.TEXTO_SUAVE)
            self.lb_pe.configure(text="A campanha terminou ou está em andamento: só leitura." if self.fechada else
                                 "A campanha já começou: só o disparo pode mudar.")
        if self.fechada:
            self.bt_salvar.state(["disabled"])

    def _digitado(self) -> tuple:
        return (self.en_nome.get(), self._lista_id(), self._texto(), self.imagem, self.en_inicio.get(), *(v.get() for v in self.v_dias),
                self.en_de.get(), self.en_ate.get(), self.sp_limite.get(), self.sp_intervalo.get())

    def _ler(self) -> dict:
        try:
            inicio = datetime.strptime(self.en_inicio.get().strip(), "%d/%m/%Y").date().isoformat()
        except ValueError:
            raise ValueError("Informe a data de início no formato dia/mês/ano.") from None
        try:
            limite, intervalo = int(self.sp_limite.get()), int(self.sp_intervalo.get())
        except ValueError:
            raise ValueError("Informe o limite por dia e o intervalo com números inteiros.") from None
        horas = [h.get().strip() for h in (self.en_de, self.en_ate)]
        return {**self.c, "nome": self.en_nome.get(), "lista_id": self._lista_id(), "texto": self._texto(), "imagem": self.imagem,
                "inicio": inicio, "dias": "".join(str(n) for n, v in enumerate(self.v_dias) if v.get()),
                "hora_inicio": horas[0].zfill(5), "hora_fim": horas[1].zfill(5), "limite_dia": limite, "intervalo_min": intervalo}

    def salvar(self) -> bool:
        if self.fechada or (self.c["id"] and self._digitado() == self._gravado):
            return True
        try:
            self.c = C.campanha(C.salvar(self._ler()))
        except ValueError as exc:
            E.erro(self, str(exc), "Campanha")
            return False
        self._gravado = self._digitado()
        self.title(self.c["nome"])
        self.app.avisar("Campanha salva")
        return True

    def _passo(self):
        return self.nb.index("current")

    def _mudou_passo(self):
        ultimo = self._passo() == 2
        self._pode_iniciar = False
        if ultimo:
            if not self.salvar():
                return self.nb.select(0 if not self.en_nome.get().strip() else 1)
            self._revisar()
        self.bt.configure(text="Iniciar campanha" if ultimo else "Continuar")
        self.bt.state(["!disabled" if not ultimo or self._pode_iniciar else "disabled"])

    def _avancar(self):
        if self._passo() < 2:
            return self.nb.select(self._passo() + 1)
        self.iniciar()

    def _ocupar(self, texto):
        self.ocupada = bool(texto)
        self.lb_pe.configure(text=texto)
        for b in (self.bt, self.bt_teste, self.bt_salvar):
            b.state(["disabled" if texto else "!disabled"])
        if not texto:
            self.c = C.campanha(self.c["id"])
            self._mudou_passo()

    def enviar_teste(self):
        from whatsapp import enviar
        alvo = self.autorizados[self.cb_teste.current()]
        try:
            C.validar_mensagem(self.c)
            if not E.confirmar(self, "Enviar teste", f"Enviar esta mensagem para {alvo['nome']} {formatar_numero(alvo['numero'])}?"):
                return
            m = D.registrar_envio(alvo["numero"], self.exemplo, imagem=self.c["imagem"])
        except (ValueError, ErroEvolution) as exc:
            return E.erro(self, str(exc), "Enviar teste")

        def fim(erro):
            if not erro:
                C.registrar_teste(self.c["id"], m["id"])
            self._ocupar("")
            if erro:
                E.erro(self, erro, "Teste não enviado")
        self._ocupar("Enviando o teste…")
        enviar(self, m, fim)

    def iniciar(self):
        acesso.exigir("envios.liberar")
        n = len(C.publico(self.c)["recebem"])
        if not E.confirmar(self, "Iniciar campanha", f'Iniciar "{self.c["nome"]}" para {qtd(n, "empresa", "empresas")}?\n\n{self.lb_prazo["text"]}'
                                                     "\n\nDepois do início, a mensagem e a lista não mudam."):
            return
        self._ocupar("Conferindo o servidor…")

        def fim(erro):
            self._ocupar("")
            if erro:
                return E.erro(self, erro, "Iniciar campanha")
            self.app.avisar("Campanha em andamento")
            self.destroy()
        self.app.fila.iniciar(self.c["id"], fim)

    def fechar(self):
        if self.ocupada:
            return
        if not self.fechada and self._digitado() != self._gravado:
            r = E.messagebox.askyesnocancel("Campanha", "Salvar as alterações antes de fechar?", parent=self)
            if r is None or r and not self.salvar():
                return
        self.destroy()
