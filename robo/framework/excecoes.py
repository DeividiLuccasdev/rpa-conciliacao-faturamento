"""Exceções do robô.

- BusinessRuleException: o dado está errado (PDF sem valor, CNPJ inativo...).
  Não adianta tentar de novo: registra o erro e segue para o próximo item.
- SystemException: algo técnico falhou (site lento, API fora do ar...).
  Vale tentar de novo (retry) antes de desistir do item.
"""


class BusinessRuleException(Exception):
    """Erro de regra de negócio: item inválido, não deve ser reprocessado."""


class SystemException(Exception):
    """Erro de sistema: falha técnica, pode ser reprocessado."""
