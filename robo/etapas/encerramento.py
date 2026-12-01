"""Etapa 4 - Encerramento: fecha aplicações, gera o Excel e envia o resumo."""
from robo.etapas.contexto import Contexto
from robo.framework.config import Config
from robo.framework.logger import ctx
from robo.servicos import notificacao
from robo.servicos.relatorio_excel import gerar_relatorio, resumir

ETAPA = "Encerramento"


def executar(c: Contexto) -> None:
    if c.erp:
        c.erp.fechar()

    cfg = c.config
    c.relatorio = gerar_relatorio(c.concluidas, cfg.caminho("pasta_saida"), cfg["relatorio"]["prefixo_arquivo"])
    resumo = resumir(c.concluidas)
    c.log.info(f"Relatório gerado: {c.relatorio}", extra=ctx(ETAPA))
    c.log.info("Resumo: " + ", ".join(f"{k}={v}" for k, v in resumo.items()), extra=ctx(ETAPA))

    erros = [f"{t.arquivo.name}: {t.mensagem}" for t in c.concluidas if t.status != "Sucesso"]
    if c.erro_fatal:
        erros.insert(0, f"EXECUÇÃO INTERROMPIDA: {c.erro_fatal}")
    texto = notificacao.montar_texto(resumo, cfg["geral"]["nome_robo"], erros)
    n = cfg["notificacao"]

    if n["email_ativo"]:
        try:
            notificacao.enviar_email(n["smtp_servidor"], n["smtp_porta"], Config.segredo("SMTP_USUARIO"),
                                     Config.segredo("SMTP_SENHA"), n["email_destinatarios"],
                                     f"[RPA] {cfg['geral']['nome_robo']} - {resumo['Sucesso']}/"
                                     f"{resumo['Total de faturas']} com sucesso", texto, c.relatorio)
            c.log.info(f"Resumo enviado por e-mail para {', '.join(n['email_destinatarios'])}.", extra=ctx(ETAPA))
        except Exception as e:
            c.log.error(f"Falha ao enviar e-mail: {e}", extra=ctx(ETAPA))

    if n["webhook_ativo"]:
        try:
            notificacao.enviar_webhook(Config.segredo("WEBHOOK_URL"), n["webhook_tipo"], texto)
            c.log.info(f"Resumo enviado ao {n['webhook_tipo']}.", extra=ctx(ETAPA))
        except Exception as e:
            c.log.error(f"Falha ao enviar webhook: {e}", extra=ctx(ETAPA))

    resumo_txt = c.relatorio.with_suffix(".txt")
    resumo_txt.write_text(texto, encoding="utf-8")
