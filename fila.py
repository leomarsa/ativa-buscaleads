"""Fila das campanhas: envia uma mensagem por vez, no horário permitido, e lê as respostas antes de cada envio.

Só anda com o programa aberto. Os dados ficam na thread principal; as chamadas ao servidor, em segundo plano.
"""
from datetime import datetime, timedelta

import disparos as C
import estilo as E
import imagens
import whatsapp_dados as D
from tarefa import Tarefa
from whatsapp_api import ErroEvolution

PASSO_MS = 5000
LER_A_CADA = timedelta(minutes=5)
TENTAR_DE_NOVO = timedelta(minutes=1)
MAX_FALHAS = 3


class Desconectado(ErroEvolution):
    pass


def transmitir(cliente, m: dict) -> str:
    """Envia a mensagem já registrada, com ou sem imagem. Roda em segundo plano."""
    if m["imagem"]:
        try:
            dados = imagens.caminho(m["imagem"]).read_bytes()
        except OSError:
            raise ErroEvolution("O arquivo da imagem não foi encontrado.") from None
        return cliente.enviar_imagem(m["instancia"], m["numero"], dados, m["conteudo"])
    return cliente.enviar_texto(m["instancia"], m["numero"], m["conteudo"])


class Fila:
    def __init__(self, app):
        self.app, self.ocupada = app, False
        self.ouvintes = []              # funções sem argumentos, chamadas quando algo muda
        self.ultima_leitura, self.erro_leitura, self.sem_numero = None, "", 0
        self.recomecar()
        E.agendar(app, PASSO_MS, self._ciclo)

    def recomecar(self):
        """Ao abrir o programa e depois de importar um backup."""
        C.recuperar()
        self.ouvintes.clear()
        self._zerar()

    def _zerar(self):
        self.falhas_envio = self.falhas_leitura = 0
        self._nao_antes = self._ler_apos = datetime.min

    def _mudou(self):
        for f in list(self.ouvintes):
            f()

    # ------------------------------------------------------------ ciclo
    def _ciclo(self):
        try:
            self.passo()
        except Exception as exc:  # noqa: BLE001 - um erro não pode deixar a fila andando sem controle
            self.ocupada = False
            self.app.registrar_erro(exc)
            self._pausar(f"Erro inesperado: {exc}")
        E.agendar(self.app, PASSO_MS, self._ciclo)

    def passo(self, agora: datetime = None):
        agora = agora or datetime.now()
        if self.ocupada:
            return
        c = C.em_andamento()
        if c and agora >= self._nao_antes:
            if not c["na_fila"]:
                return self._concluir(c)
            if C.proximo_horario(c, agora, *C.ritmo()) <= agora:
                return self._preparar(c["id"], agora)
        if agora >= self._ler_apos and D.ativo() and D.configurado() and C.acompanhar():
            self._ler_apos = agora + LER_A_CADA
            self.ler()

    def _pausar(self, motivo):
        c = C.em_andamento()
        if c:
            C.pausar(c["id"], motivo)
            self.app.avisar(f'Campanha "{c["nome"]}" pausada: {motivo}')
            self.app.mascote.dizer(f'A campanha "{c["nome"]}" foi pausada. {motivo}.', "campanhas", alegre=False)
        self._mudou()

    def _concluir(self, c):
        C.concluir(c["id"])
        self.app.avisar(f'Campanha "{c["nome"]}" concluída')
        self.app.mascote.dizer(f'A campanha "{c["nome"]}" terminou.', "campanhas")
        self._mudou()

    def _tarefa(self, trabalho, ao_concluir, ao_falhar):
        """Uma chamada por vez. Um erro ao tratar o resultado pausa a campanha."""
        self.ocupada = True

        def cuidar(f):
            def tratar(valor):
                self.ocupada = False
                try:
                    f(valor)
                except Exception as exc:  # noqa: BLE001
                    self.app.registrar_erro(exc)
                    self._pausar(f"Erro inesperado: {exc}")
            return tratar
        Tarefa(self.app, lambda c, p: trabalho(), None, cuidar(ao_concluir), cuidar(ao_falhar))

    # ------------------------------------------------------------ envio
    def _leitura(self, agora):
        """Função que lê as respostas em segundo plano, com o período já escolhido."""
        cliente, instancia, desde = D.cliente(), D.obter("instancia"), C.leitura_desde()

        def ler():
            return cliente.recebidas(instancia, desde, agora) if desde else []
        return cliente, instancia, ler

    def _leu(self, mensagens, agora):
        r = C.gravar_respostas(mensagens, agora)
        self.ultima_leitura, self.erro_leitura, self.falhas_leitura, self.sem_numero = agora, "", 0, r["sem_numero"]
        self._ler_apos = agora + LER_A_CADA
        return r

    def _preparar(self, cid, agora):
        """Antes de cada mensagem: conexão e respostas. Quem pediu SAIR sai da fila aqui."""
        c = C.campanha(cid)
        if not D.ativo():
            return self._pausar("A integração do WhatsApp foi desativada")
        if not C.teste_valido(c):
            return self._pausar("A instância ou os dados da empresa mudaram. Envie um novo teste")
        cliente, instancia, ler = self._leitura(agora)

        def trabalho():
            if cliente.estado(instancia) != "open":
                raise Desconectado("O WhatsApp está desconectado")
            return ler()

        def ok(mensagens):
            self._leu(mensagens, agora)
            c = C.campanha(cid)
            if c["situacao"] != C.ANDAMENTO:            # pausada enquanto lia
                return self._mudou()
            if C.excesso_de_saidas(c):
                return self._pausar(f"{c['saidas']} de {c['enviadas']} empresas pediram para sair")
            m = C.registrar_proximo(cid)
            if m is None:
                return self._concluir(c)
            self._mudou()
            self._tarefa(lambda: transmitir(cliente, m), lambda mid: self._enviou(m, mid), lambda exc: self._enviou(m, erro=exc))

        def falha(exc):
            if isinstance(exc, Desconectado):
                return self._pausar(str(exc))
            self.falhas_leitura += 1
            self.erro_leitura = str(exc)
            self._nao_antes = datetime.now() + TENTAR_DE_NOVO
            if self.falhas_leitura >= MAX_FALHAS:
                return self._pausar("Não foi possível ler as respostas")
            self._mudou()

        self._tarefa(trabalho, ok, falha)

    def _enviou(self, m, mensagem_id="", erro=None):
        D.concluir_envio(m["id"], mensagem_id, erro)
        if erro is None:
            self.falhas_envio = 0
        elif "não tem WhatsApp" in str(erro):
            D.salvar_verificados({m["numero"]: False})  # problema do número, não da conexão
        else:
            self.falhas_envio += 1
            if self.falhas_envio >= MAX_FALHAS:
                return self._pausar(f"{MAX_FALHAS} falhas seguidas de envio")
        self._mudou()

    # ------------------------------------------------------------ usado pela tela
    def ativa(self) -> bool:
        return self.ocupada or C.em_andamento() is not None

    def iniciar(self, cid, ao_terminar):
        """Confere o servidor e começa ou retoma. ao_terminar(texto do erro, ou vazio)."""
        if self.ocupada:
            return ao_terminar("O programa está falando com o servidor. Tente de novo em alguns segundos.")
        try:
            C.conferir_inicio(cid)
            cliente, instancia = D.cliente(), D.obter("instancia")
        except (ValueError, ErroEvolution) as exc:
            return ao_terminar(str(exc))
        teste = D.mensagem(C.campanha(cid)["teste_id"])["mensagem_id"]

        def trabalho():
            if cliente.estado(instancia) != "open":
                raise ErroEvolution("O WhatsApp está desconectado. Conecte a instância na tela WhatsApp Connect.")
            if not cliente.mensagem_guardada(instancia, teste):
                raise ErroEvolution("O servidor não guardou a mensagem de teste. Sem isso o programa não consegue ler as respostas "
                                    "nem reconhecer SAIR.\n\nEspere um minuto e tente de novo. Se continuar, ative "
                                    "DATABASE_SAVE_DATA_NEW_MESSAGE no servidor da Evolution API e envie outro teste.")

        def ok(_):
            try:
                C.iniciar(cid)
            except ValueError as exc:
                return ao_terminar(str(exc))
            self._zerar()
            self._mudou()
            ao_terminar("")

        self._tarefa(trabalho, ok, lambda exc: ao_terminar(str(exc)))

    def ler(self, ao_terminar=None):
        """Lê as respostas agora. ao_terminar(resultado de gravar_respostas ou None, texto do erro)."""
        avisar = ao_terminar or (lambda r, erro: None)
        if self.ocupada:
            return avisar(None, "O programa está falando com o servidor. Tente de novo em alguns segundos.")
        agora = datetime.now()
        try:
            _, _, ler = self._leitura(agora)
        except ErroEvolution as exc:
            return avisar(None, str(exc))

        def ok(mensagens):
            r = self._leu(mensagens, agora)
            self._mudou()
            avisar(r, "")

        def falha(exc):
            self.erro_leitura = str(exc)
            self._mudou()
            avisar(None, str(exc))

        self._tarefa(ler, ok, falha)
