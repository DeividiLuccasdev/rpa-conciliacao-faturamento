"""Diário de lançamentos: a memória do robô sobre o que ele já lançou no ERP.

Garante idempotência entre execuções. Cada linha (JSON) é gravada e forçada para o
disco (fsync) LOGO APÓS o ERP devolver o protocolo, antes de mover o PDF. Se o robô
cair nesse intervalo, a próxima execução encontra a nota no diário e não relança.

A chave é CNPJ + número da nota (a mesma regra de unicidade do ERP). O hash do PDF
diferencia "o mesmo arquivo reprocessado" (idempotente: não é erro) de "outro arquivo
com a mesma nota" (fornecedor reenviou: erro de negócio).
"""
import hashlib
import json
import os
from datetime import datetime
from pathlib import Path


def hash_arquivo(arquivo: Path) -> str:
    return hashlib.sha256(arquivo.read_bytes()).hexdigest()


def chave(cnpj: str, numero_nota: str) -> str:
    return f"{cnpj}:{numero_nota}"


class DiarioLancamentos:
    def __init__(self, arquivo: Path):
        self.arquivo = arquivo
        self._registros: dict[str, dict] = {}
        if arquivo.exists():
            for linha in arquivo.read_text(encoding="utf-8").splitlines():
                try:
                    r = json.loads(linha)
                    self._registros[r["chave"]] = r
                except (ValueError, KeyError):
                    continue  # linha truncada por queda no meio da escrita: ignora

    def buscar(self, cnpj: str, numero_nota: str) -> dict | None:
        return self._registros.get(chave(cnpj, numero_nota))

    def registrar(self, cnpj: str, numero_nota: str, protocolo: str, arquivo: Path, hash_pdf: str) -> None:
        r = {"chave": chave(cnpj, numero_nota), "protocolo": protocolo, "arquivo": arquivo.name,
             "hash": hash_pdf, "data_hora": datetime.now().isoformat(timespec="seconds")}
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        with open(self.arquivo, "a", encoding="utf-8") as f:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())
        self._registros[r["chave"]] = r
