"""Trava de instância única: impede duas execuções do robô ao mesmo tempo.

A criação do arquivo usa O_CREAT | O_EXCL, que é atômica no sistema de arquivos:
se duas execuções começarem no mesmo instante, só uma consegue criar a trava.
Uma trava "órfã" (de uma execução que caiu sem apagar) é detectada pelo PID e assumida.
"""
import json
import os
from datetime import datetime
from pathlib import Path


class RoboJaEmExecucao(Exception):
    """Outra instância do robô está rodando."""


def _processo_vivo(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        h = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not h:
            return False
        try:
            codigo = ctypes.c_ulong()
            ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(codigo))
            return codigo.value == STILL_ACTIVE
        finally:
            ctypes.windll.kernel32.CloseHandle(h)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


class TravaInstancia:
    def __init__(self, arquivo: Path):
        self.arquivo = arquivo
        self.assumiu_orfa: dict | None = None
        self._minha = False

    def adquirir(self) -> None:
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.arquivo, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                dono = self._ler()
                if dono and _processo_vivo(int(dono.get("pid", 0))):
                    raise RoboJaEmExecucao(
                        f"Outra execução está em andamento (PID {dono['pid']}, desde {dono.get('inicio', '?')}).")
                # Trava órfã: a execução anterior caiu sem liberar. Só quem criar o marcador
                # de "assumindo" (O_EXCL) pode apagá-la; sem isso, dois processos que viram a
                # mesma trava órfã poderiam apagar um a trava nova do outro e rodar juntos.
                marcador = self.arquivo.with_name(self.arquivo.name + ".assumindo")
                try:
                    os.close(os.open(marcador, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
                except FileExistsError:
                    raise RoboJaEmExecucao("Outra execução está assumindo a trava abandonada neste momento.")
                try:
                    if self._ler() == dono:  # ninguém trocou a trava enquanto decidíamos
                        self.arquivo.unlink(missing_ok=True)
                        self.assumiu_orfa = dono or {}
                finally:
                    marcador.unlink(missing_ok=True)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"pid": os.getpid(), "inicio": datetime.now().isoformat(timespec="seconds")}, f)
            self._minha = True
            return
        raise RoboJaEmExecucao("Não foi possível obter a trava de execução.")

    def liberar(self) -> None:
        if self._minha:
            dono = self._ler()
            if dono and dono.get("pid") == os.getpid():
                self.arquivo.unlink(missing_ok=True)
            self._minha = False

    def _ler(self) -> dict | None:
        try:
            return json.loads(self.arquivo.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def __enter__(self):
        self.adquirir()
        return self

    def __exit__(self, *exc):
        self.liberar()
