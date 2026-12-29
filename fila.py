"""Fila das campanhas e das boas-vindas aprovadas: envia uma mensagem por vez, no horário permitido, e lê as respostas antes de cada envio.

Só anda com o programa aberto. Os dados ficam na thread principal; as chamadas ao servidor, em segundo plano.
"""
from datetime import datetime, timedelta

import boas_vindas as B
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


def transmitir(cliente, m: dict, pdf: bytes = None) -> str:
    """Envia a mensagem já registrada, com ou sem imagem ou PDF. Roda em segundo plano."""
    if pdf is not None:
        return cliente.enviar_documento(m["instancia"], m["numero"], pdf, m["documento"], m["conteudo"])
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
        B.recuperar()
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
        if agora >= self._nao_antes and B.na_fila() and B.proximo_horario(agora) <= agora:
            return self._boas_vindas(agora)
        c = C.em_andamento()
        if c and agora >= self._nao_antes:
            if not c["na_fila"]:
                return self._concluir(c)
            if C.proximo_horario(c, agora, *C.ritmo()) <= agora:
                return self._campanha(c["id"], agora)
        if agora >= self._ler_apos and D.ativo() and D.configurado() and C.acompanhar():
            self._ler_apos = agora + LER_A_CADA
            self.ler()

    def _pausar(self, motivo):
        """Para tudo o que estava saindo: a campanha e as boas-vindas."""
        self._parar_boas_vindas(motivo)
        self._pausar_campanha(motivo)

    def _parar_boas_vindas(self, motivo):
        n = B.parar(motivo.rstrip(".") + ".")
        if n:
            self.app.avisar(f"Boas-vindas paradas: {motivo}")
            self.app.mascote.dizer(f"Parei as boas-vindas. {motivo.rstrip('.')}. {n} {'voltou' if n == 1 else 'voltaram'} para aprovar.", "agente", alegre=False)
        self._mudou()

    def _pausar_campanha(self, motivo):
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
        """Uma chamada por vez. Um erro ao tratar o resultado para os envios."""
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

    def _campanha(self, cid, agora):
        if not D.ativo():
            return self._pausar("A integração do WhatsApp foi desativada")
        if not C.teste_valido(C.campanha(cid)):
            return self._pausar_campanha("A instância ou os dados da empresa mudaram. Envie um novo teste")

        def seguinte():
            c = C.campanha(cid)
            if c["situacao"] != C.ANDAMENTO:            # pausada enquanto lia
                return self._mudou()
            if C.excesso_de_saidas(c):
                return self._pausar_campanha(f"{c['saidas']} de {c['enviadas']} empresas pediram para sair")
            return C.registrar_proximo(cid) or self._concluir(c)
        self._preparar(agora, seguinte)

    def _boas_vindas(self, agora):
        if not D.ativo():
            return self._pausar("A integração do WhatsApp foi desativada")
        if not B.teste():
            return self._parar_boas_vindas("A instância do WhatsApp mudou. Envie um novo teste para o seu número")

        def seguinte():
            if B.excesso_de_saidas():
                return self._parar_boas_vindas("Várias empresas pediram para sair. Reveja a mensagem antes de continuar")
            return B.registrar_proxima(agora) or self._mudou()      # paradas enquanto lia, ou ninguém mais pode receber
        self._preparar(agora, seguinte)

    def _preparar(self, agora, seguinte):
        """Antes de cada mensagem: conexão e respostas. Quem pediu SAIR sai da fila aqui. seguinte() registra a mensagem, ou devolve None."""
        cliente, instancia, ler = self._leitura(agora)

        def trabalho():
            if cliente.estado(instancia) != "open":
                raise Desconectado("O WhatsApp está desconectado")
            return ler()

        def ok(mensagens):
            self._leu(mensagens, agora)
            m = seguinte()
            if m is None:
                return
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
        if m["campanha_id"] is None and not B.na_fila():
            n = B.ritmo(datetime.now())[1]
            self.app.mascote.dizer(f"Terminei as boas-vindas aprovadas. Hoje {'saiu 1 mensagem' if n == 1 else f'saíram {n} mensagens'}.", "agente")
        self._mudou()

    # ------------------------------------------------------------ usado pela tela
    def ativa(self) -> bool:
        return self.ocupada or C.em_andamento() is not None or B.na_fila() > 0

    def aprovar_boas_vindas(self, ids, ao_terminar):
        """Confere o servidor e quais números têm WhatsApp, e só então põe na fila. ao_terminar({"aprovadas", "sem_whatsapp"} ou None, erro)."""
        if self.ocupada:
            return ao_terminar(None, "O programa está falando com o servidor. Tente de novo em alguns segundos.")
        try:
            mensagens = B.conferir_aprovacao(ids)
            cliente, instancia = D.cliente(), D.obter("instancia")
        except (ValueError, ErroEvolution) as exc:
            return ao_terminar(None, str(exc))
        teste, verificados = B.teste()["mensagem_id"], D.verificados()
        conferir = [b["numero"] for b in mensagens if b["numero"] not in verificados]

        def trabalho():
            self._conferir_servidor(cliente, instancia, teste)
            return cliente.verificar_numeros(instancia, conferir) if conferir else {}

        def ok(resultado):
            D.salvar_verificados(resultado)
            tem = {**verificados, **resultado}
            faltou = [b for b in mensagens if b["numero"] not in tem]
            if faltou:
                return ao_terminar(None, "O servidor não disse se todos os números têm WhatsApp. Nada foi enviado. Tente de novo.")
            sem = sum(1 for b in mensagens if not tem[b["numero"]])
            try:
                B.conferir_aprovacao([b["id"] for b in mensagens if tem[b["numero"]]] or [0])
                n = B.aprovar([b for b in mensagens if tem[b["numero"]]])
            except ValueError as exc:
                self._mudou()
                return ao_terminar(None, "Nenhuma das empresas marcadas tem WhatsApp. Elas saíram da lista." if sem == len(mensagens) else str(exc))
            if C.em_andamento() is None:
                self._zerar()
            self._mudou()
            ao_terminar({"aprovadas": n, "sem_whatsapp": sem}, "")

        self._tarefa(trabalho, ok, lambda exc: ao_terminar(None, str(exc)))

    @staticmethod
    def _conferir_servidor(cliente, instancia, teste):
        """Roda em segundo plano. Sem ler as mensagens guardadas, o programa não reconheceria SAIR."""
        if cliente.estado(instancia) != "open":
            raise ErroEvolution("O WhatsApp está desconectado. Conecte a instância na tela WhatsApp Connect.")
        if not cliente.mensagem_guardada(instancia, teste):
            raise ErroEvolution("O servidor não guardou a mensagem de teste. Sem isso o programa não consegue ler as respostas "
                                "nem reconhecer SAIR.\n\nEspere um minuto e tente de novo. Se continuar, ative "
                                "DATABASE_SAVE_DATA_NEW_MESSAGE no servidor da Evolution API e envie outro teste.")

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

        def ok(_):
            try:
                C.iniciar(cid)
            except ValueError as exc:
                return ao_terminar(str(exc))
            self._zerar()
            self._mudou()
            ao_terminar("")

        self._tarefa(lambda: self._conferir_servidor(cliente, instancia, teste), ok, lambda exc: ao_terminar(str(exc)))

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
