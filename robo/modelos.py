"""Estruturas de dados que circulam entre as etapas."""
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path


@dataclass
class Fatura:
    numero_nota: str | None = None
    cnpj: str | None = None
    valor_total: Decimal | None = None
    data_vencimento: date | None = None
    razao_social: str | None = None
    situacao_cadastral: str | None = None


@dataclass
class Transacao:
    """Um item da fila: um PDF de fatura."""
    arquivo: Path
    origem: str = "pasta"            # "pasta" ou "e-mail: <assunto>"
    fatura: Fatura = field(default_factory=Fatura)
    status: str = "Pendente"         # Sucesso | Erro de Negócio | Erro de Sistema
    mensagem: str = ""
    protocolo_erp: str = ""
    tentativas: int = 0
