"""Etapa 3 - Processamento de UMA transação (uma fatura em PDF).

Extrair -> validar documento -> validar/enriquecer CNPJ -> lançar no ERP.
Erro de negócio: registra e segue. Erro de sistema: já passou pelo retry; registra e segue.
"""
import shutil

from robo.etapas.contexto import Contexto
from robo.framework.excecoes import BusinessRuleException, SystemException
from robo.framework.logger import ctx
from robo.framework.retry import com_retry
from robo.modelos import Transacao
from robo.servicos.diario import hash_arquivo
from robo.servicos.extrator_pdf import extrair_fatura, formatar_cnpj

ETAPA = "Processamento"


def _conferir_diario(c: Contexto, t: Transacao, hash_pdf: str) -> str | None:
    """Idempotência entre execuções. Devolve a mensagem se a nota já foi lançada por este
    mesmo arquivo (não relança); lança erro de negócio se foi lançada por OUTRO arquivo."""
    f = t.fatura
    anterior = c.diario.buscar(f.cnpj, f.numero_nota) if c.diario else None
    if not anterior:
        return None
    if anterior["hash"] == hash_pdf:
        t.protocolo_erp = anterior["protocolo"]
        return f"Já lançada em {anterior['data_hora']} (protocolo {anterior['protocolo']}); não relançada"
    raise BusinessRuleException(
        f"Nota {f.numero_nota} deste CNPJ já foi lançada pelo robô a partir de outro arquivo "
        f"({anterior['arquivo']}, protocolo {anterior['protocolo']})")


def _etapas(c: Contexto, t: Transacao) -> str | None:
    """Executa o item. Devolve uma mensagem só quando o item foi pulado por idempotência."""
    item = t.arquivo.name
    log = lambda msg: c.log.info(msg, extra=ctx(ETAPA, item))  # noqa: E731

    hash_pdf = hash_arquivo(t.arquivo)
    t.fatura = extrair_fatura(t.arquivo)
    f = t.fatura
    log(f"Extraído: nota {f.numero_nota}, CNPJ {formatar_cnpj(f.cnpj)}, "
        f"R$ {f.valor_total}, vencimento {f.data_vencimento:%d/%m/%Y}.")

    if (ja_lancada := _conferir_diario(c, t, hash_pdf)):
        log(ja_lancada + ".")
        return ja_lancada

    tentativa = [0]
    info = com_retry(lambda: c.cnpj.consultar(f.cnpj), "Consultar CNPJ", c.tentativas, c.espera,
                     ETAPA, item, contador=tentativa)
    f.razao_social, f.situacao_cadastral = info["razao_social"], info["situacao"]
    c.cnpj.validar(f.cnpj)  # lança BusinessRuleException se não estiver ATIVA (usa o cache)
    log(f"CNPJ válido: {f.razao_social} ({f.situacao_cadastral}).")
    t.tentativas = tentativa[0]

    if c.sem_erp:
        return None

    tentativa = [0]
    t.protocolo_erp = com_retry(lambda: c.erp.lancar_fatura(f, reenvio=tentativa[0] > 1), "Lançar no ERP",
                                c.tentativas, c.espera, ETAPA, item, ao_falhar=c.erp.reiniciar, contador=tentativa)
    t.tentativas = tentativa[0]
    # Grava no diário ANTES de mover o arquivo: se cair agora, a próxima execução não relança
    c.diario.registrar(f.cnpj, f.numero_nota, t.protocolo_erp, t.arquivo, hash_pdf)
    log(f"Lançada no ERP. Protocolo {t.protocolo_erp}.")
    return None


def executar(c: Contexto, t: Transacao) -> None:
    item = t.arquivo.name
    c.log.info("Iniciando item.", extra=ctx(ETAPA, item))
    try:
        pulada = _etapas(c, t)
        t.status = "Sucesso"
        t.mensagem = pulada or ("Validada (simulação, não lançada no ERP)" if c.sem_erp else "Lançada no ERP")
        destino = c.config.caminho("pasta_processados")
    except BusinessRuleException as e:
        t.status, t.mensagem = "Erro de Negócio", str(e)
        c.log.warning(f"Erro de negócio: {e}", extra=ctx(ETAPA, item))
        destino = c.config.caminho("pasta_erros")
    except SystemException as e:
        t.status, t.mensagem = "Erro de Sistema", str(e)
        c.log.error(f"Erro de sistema: {e}", extra=ctx(ETAPA, item))
        destino = c.config.caminho("pasta_erros")
    except Exception as e:  # falha inesperada: nunca derruba a fila inteira
        t.status, t.mensagem = "Erro de Sistema", f"Erro inesperado: {e.__class__.__name__}: {e}"
        c.log.exception(f"Erro inesperado: {e}", extra=ctx(ETAPA, item))
        destino = c.config.caminho("pasta_erros")
    finally:
        c.concluidas.append(t)

    # Tira o arquivo da entrada para não reprocessar na próxima execução
    try:
        t.arquivo = shutil.move(str(t.arquivo), destino / t.arquivo.name) and destino / t.arquivo.name
    except OSError as e:
        c.log.warning(f"Não foi possível mover o arquivo: {e}", extra=ctx(ETAPA, item))
