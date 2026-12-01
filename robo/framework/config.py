"""Leitura das configurações externas (config.json + variáveis de ambiente/.env)."""
import json
import os
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parents[2]


class Config:
    def __init__(self, dados: dict):
        self._dados = dados

    def __getitem__(self, secao: str) -> dict:
        return self._dados[secao]

    def caminho(self, chave: str) -> Path:
        """Caminho da seção 'geral', resolvido a partir da raiz do projeto."""
        p = Path(self._dados["geral"][chave])
        return p if p.is_absolute() else RAIZ / p

    @staticmethod
    def segredo(nome: str, obrigatorio: bool = True) -> str:
        valor = os.getenv(nome, "")
        if obrigatorio and not valor:
            raise ValueError(f"Variável de ambiente '{nome}' não definida (veja .env.example).")
        return valor


def carregar_config(arquivo: str | Path | None = None) -> Config:
    load_dotenv(RAIZ / ".env")
    arquivo = Path(arquivo) if arquivo else RAIZ / "config" / "config.json"
    with open(arquivo, encoding="utf-8-sig") as f:  # aceita BOM (ex.: salvo no Bloco de Notas)
        return Config(json.load(f))
