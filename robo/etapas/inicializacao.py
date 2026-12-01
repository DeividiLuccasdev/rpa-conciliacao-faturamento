"""Etapa 1 - Inicialização: lê configurações, prepara pastas e abre as aplicações."""
from robo.etapas.contexto import Contexto
from robo.framework.config import Config
from robo.framework.logger import ctx
from robo.framework.retry import com_retry
from robo.servicos.cnpj_api import ConsultaCNPJ
from robo.servicos.diario import DiarioLancamentos
from robo.servicos.erp_web import ERPWeb

ETAPA = "Inicializacao"


def executar(c: Contexto) -> None:
    cfg = c.config
    for chave in ("pasta_entrada", "pasta_em_processamento", "pasta_processados", "pasta_erros", "pasta_saida"):
        cfg.caminho(chave).mkdir(parents=True, exist_ok=True)

    c.diario = DiarioLancamentos(cfg.caminho("arquivo_diario"))

    api = cfg["api_cnpj"]
    c.cnpj = ConsultaCNPJ(api["provedores"], api["timeout_seg"], api["situacoes_aceitas"])

    if c.sem_erp:
        c.log.warning("Modo --sem-erp: as faturas serão validadas, mas NÃO lançadas no ERP.", extra=ctx(ETAPA))
        return

    erp = cfg["erp"]
    c.erp = ERPWeb(erp["url_base"], Config.segredo("ERP_USUARIO"), Config.segredo("ERP_SENHA"),
                   headless=erp["headless"], timeout_ms=erp["timeout_ms"], navegador=erp["navegador"],
                   pasta_video=cfg.caminho("pasta_saida") / "videos" if erp.get("gravar_video") else None,
                   lentidao_ms=int(erp.get("lentidao_ms", 0)), canal=erp.get("canal", ""))
    com_retry(c.erp.abrir, "Abrir ERP e fazer login", c.tentativas, c.espera, ETAPA,
              ao_falhar=c.erp.fechar)
    c.log.info(f"ERP aberto em {erp['url_base']} e login feito.", extra=ctx(ETAPA))
