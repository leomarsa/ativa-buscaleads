"""Agendador de Tarefas do Windows: abre o programa no horário da próxima tarefa do Copiloto. Desligado por padrão."""
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

import paths

NOME = "AtivaBuscaLEADs Copiloto" + ("" if paths.INSTALADO else " (pasta)")
DISPONIVEL = sys.platform == "win32"

MODELO = """<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>Abre o AtivaBuscaLEADs no horário da próxima tarefa do Copiloto IA.</Description>
  </RegistrationInfo>
  <Triggers>
    <TimeTrigger>
      <StartBoundary>{inicio}</StartBoundary>
      <Enabled>true</Enabled>
    </TimeTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>{usuario}</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <WakeToRun>{acordar}</WakeToRun>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <Enabled>true</Enabled>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{comando}</Command>
      <Arguments>{argumentos}</Arguments>
      <WorkingDirectory>{pasta}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"""


class ErroAgendador(Exception):
    pass


def comando() -> tuple:
    """(programa, argumentos, pasta) que abrem o AtivaBuscaLEADs minimizado."""
    exe = Path(sys.executable)
    if paths.INSTALADO:
        return str(exe), "--agente", str(exe.parent)
    sem_console = exe.with_name("pythonw.exe")
    return str(sem_console if sem_console.exists() else exe), f'"{paths.RAIZ / "main.py"}" --agente', str(paths.RAIZ)


def xml(quando: datetime, acordar: bool) -> str:
    programa, argumentos, pasta = comando()
    usuario = "\\".join(filter(None, (os.environ.get("USERDOMAIN"), os.environ.get("USERNAME"))))
    return MODELO.format(inicio=quando.strftime("%Y-%m-%dT%H:%M:%S"), acordar=str(acordar).lower(), usuario=escape(usuario),
                         comando=escape(programa), argumentos=escape(argumentos), pasta=escape(pasta))


def _schtasks(*args):
    try:
        r = subprocess.run(["schtasks", *args], capture_output=True, timeout=20, stdin=subprocess.DEVNULL,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ErroAgendador(f"O Agendador de Tarefas do Windows não respondeu. {exc}") from None
    if r.returncode:
        raise ErroAgendador("O Agendador de Tarefas do Windows recusou o pedido. "
                            + (r.stderr or r.stdout).decode("oem" if DISPONIVEL else "utf-8", "replace").strip())


def registrar(quando: datetime, acordar: bool):
    """Cria ou troca a tarefa do Windows, que é uma só para o programa inteiro."""
    arquivo = paths.subpasta("logs") / "agendador.xml"
    arquivo.write_text(xml(quando, acordar), encoding="utf-16")
    try:
        _schtasks("/Create", "/TN", NOME, "/XML", str(arquivo), "/F")
    finally:
        arquivo.unlink(missing_ok=True)


def existe() -> bool:
    try:
        _schtasks("/Query", "/TN", NOME)
    except ErroAgendador:
        return False
    return True


def remover():
    if existe():
        _schtasks("/Delete", "/TN", NOME, "/F")
