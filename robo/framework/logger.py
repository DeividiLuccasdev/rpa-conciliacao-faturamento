"""Logs estruturados: um .txt legível e um .csv para análise (data/hora, nível, etapa, item, mensagem)."""
import csv
import logging
from datetime import datetime
from pathlib import Path

_CAMPOS = ["data_hora", "nivel", "etapa", "item", "mensagem"]


class _CsvHandler(logging.Handler):
    def __init__(self, arquivo: Path):
        super().__init__()
        self.arquivo = arquivo
        novo = not arquivo.exists()
        self._f = open(arquivo, "a", newline="", encoding="utf-8-sig")
        self._w = csv.DictWriter(self._f, fieldnames=_CAMPOS, delimiter=";")
        if novo:
            self._w.writeheader()

    def emit(self, record):
        self._w.writerow({
            "data_hora": datetime.fromtimestamp(record.created).strftime("%Y-%m-%d %H:%M:%S"),
            "nivel": record.levelname,
            "etapa": getattr(record, "etapa", ""),
            "item": getattr(record, "item", ""),
            "mensagem": record.getMessage(),
        })
        self._f.flush()

    def close(self):
        self._f.close()
        super().close()


class _ContextoFilter(logging.Filter):
    def filter(self, record):
        record.etapa = getattr(record, "etapa", "-")
        record.item = getattr(record, "item", "-")
        return True


def criar_logger(pasta_logs: Path, nome: str = "robo") -> logging.Logger:
    pasta_logs.mkdir(parents=True, exist_ok=True)
    carimbo = datetime.now().strftime("%Y%m%d_%H%M%S")
    logger = logging.getLogger(nome)
    logger.setLevel(logging.INFO)
    for h in list(logger.handlers):
        logger.removeHandler(h)
        h.close()
    logger.filters.clear()
    logger.addFilter(_ContextoFilter())

    fmt = logging.Formatter("%(asctime)s | %(levelname)-7s | %(etapa)-14s | %(item)-22s | %(message)s",
                            "%Y-%m-%d %H:%M:%S")
    txt = logging.FileHandler(pasta_logs / f"execucao_{carimbo}.txt", encoding="utf-8")
    txt.setFormatter(fmt)
    console = logging.StreamHandler()
    console.setFormatter(fmt)
    for h in (txt, console, _CsvHandler(pasta_logs / f"execucao_{carimbo}.csv")):
        h.addFilter(_ContextoFilter())
        logger.addHandler(h)
    return logger


def ctx(etapa: str, item: str = "-") -> dict:
    """Atalho para passar contexto: log.info("msg", extra=ctx("Processamento", "nf_001.pdf"))."""
    return {"etapa": etapa, "item": item}
