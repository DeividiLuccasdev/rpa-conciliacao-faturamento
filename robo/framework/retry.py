"""Mecanismo de retry: repete só erros de SISTEMA. Erro de negócio sobe na hora."""
import logging
import time
from typing import Callable, TypeVar

from robo.framework.excecoes import BusinessRuleException, SystemException

T = TypeVar("T")
log = logging.getLogger("robo")


def com_retry(acao: Callable[[], T], descricao: str, tentativas: int, espera_seg: float,
              etapa: str = "-", item: str = "-", ao_falhar: Callable[[], None] | None = None,
              contador: list[int] | None = None) -> T:
    """Executa `acao`; em erro de sistema espera (progressivo), chama `ao_falhar`
    (ex.: reiniciar o navegador) e tenta de novo. `contador[0]` recebe o nº de tentativas."""
    ultimo_erro: Exception | None = None
    for n in range(1, tentativas + 1):
        if contador is not None:
            contador[0] = n
        try:
            return acao()
        except BusinessRuleException:
            raise
        except Exception as e:  # qualquer outra falha é tratada como erro de sistema
            ultimo_erro = e
            if n < tentativas:
                espera = espera_seg * n
                log.warning(f"{descricao}: tentativa {n}/{tentativas} falhou ({e}). Nova tentativa em {espera:g}s.",
                            extra={"etapa": etapa, "item": item})
                time.sleep(espera)
                if ao_falhar:
                    try:
                        ao_falhar()
                    except Exception as e2:
                        log.warning(f"Recuperação após falha também falhou: {e2}",
                                    extra={"etapa": etapa, "item": item})
    raise SystemException(f"{descricao} falhou após {tentativas} tentativas: {ultimo_erro}") from ultimo_erro
