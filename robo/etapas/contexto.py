"""Estado compartilhado entre as etapas (o equivalente aos 'argumentos' do REFramework)."""
import logging
from dataclasses import dataclass, field
from pathlib import Path

from robo.framework.config import Config
from robo.modelos import Transacao
from robo.servicos.cnpj_api import ConsultaCNPJ
from robo.servicos.diario import DiarioLancamentos
from robo.servicos.erp_web import ERPWeb


@dataclass
class Contexto:
    config: Config
    log: logging.Logger
    cnpj: ConsultaCNPJ | None = None
    erp: ERPWeb | None = None
    diario: DiarioLancamentos | None = None
    fila: list[Transacao] = field(default_factory=list)
    concluidas: list[Transacao] = field(default_factory=list)
    relatorio: Path | None = None
    erro_fatal: str = ""
    sem_erp: bool = False  # simulação: valida tudo mas não lança no ERP

    @property
    def tentativas(self) -> int:
        return int(self.config["geral"]["max_tentativas_sistema"])

    @property
    def espera(self) -> float:
        return float(self.config["geral"]["espera_entre_tentativas_seg"])
