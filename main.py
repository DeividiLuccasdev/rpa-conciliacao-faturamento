"""Robô de Conciliação e Faturamento - ponto de entrada.

Máquina de estados no estilo REFramework:
  Inicialização -> Obter Dados -> Processar Transação (laço) -> Encerramento

Uso:
  python main.py                      # usa config/config.json
  python main.py --config outro.json
  python main.py --sem-erp            # simulação: valida tudo, não lança no ERP
"""
import argparse
import sys

from robo.etapas import encerramento, inicializacao, obter_transacoes, processar_transacao
from robo.etapas.contexto import Contexto
from robo.framework.config import carregar_config
from robo.framework.logger import criar_logger, ctx
from robo.framework.trava import RoboJaEmExecucao, TravaInstancia


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", help="caminho do config.json")
    parser.add_argument("--sem-erp", action="store_true",
                        help="simulação: extrai e valida as faturas, mas não lança no ERP")
    args = parser.parse_args()

    config = carregar_config(args.config)
    log = criar_logger(config.caminho("pasta_logs"))

    # Uma execução por vez: um agendamento que dispara enquanto outra roda sai sem tocar em nada
    trava = TravaInstancia(config.caminho("arquivo_trava"))
    try:
        trava.adquirir()
    except RoboJaEmExecucao as e:
        log.warning(f"{e} Esta execução foi encerrada sem processar nada.", extra=ctx("Main"))
        return 2
    if trava.assumiu_orfa is not None:
        log.warning(f"Trava de uma execução anterior que não terminou (PID {trava.assumiu_orfa.get('pid', '?')}) "
                    "foi assumida; itens pendentes serão retomados.", extra=ctx("Main"))

    try:
        return _executar(config, log, args.sem_erp)
    finally:
        trava.liberar()


def _executar(config, log, sem_erp: bool) -> int:
    c = Contexto(config=config, log=log, sem_erp=sem_erp)
    log.info(f"=== {config['geral']['nome_robo']}: início ===", extra=ctx("Main"))

    try:
        inicializacao.executar(c)
        obter_transacoes.executar(c)
        for t in c.fila:
            processar_transacao.executar(c, t)
    except Exception as e:  # falha na inicialização/obtenção: não há como seguir
        c.erro_fatal = str(e)
        log.critical(f"Execução interrompida: {e}", extra=ctx("Main"))
        # o que ficou na fila sem processar entra no relatório como erro de sistema
        for t in c.fila:
            if t not in c.concluidas:
                t.status, t.mensagem = "Erro de Sistema", f"Não processado: {e}"
                c.concluidas.append(t)
    finally:
        try:
            encerramento.executar(c)
        except Exception as e:
            log.critical(f"Falha no encerramento: {e}", extra=ctx("Main"))

    log.info("=== Fim ===", extra=ctx("Main"))
    return 1 if c.erro_fatal else 0


if __name__ == "__main__":
    sys.exit(main())
