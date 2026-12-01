"""Etapa 2 - Obtenção de dados: baixa anexos do e-mail (se configurado) e monta a fila de PDFs."""
from robo.etapas.contexto import Contexto
from robo.framework.config import Config
from robo.framework.logger import ctx
from robo.framework.retry import com_retry
from robo.modelos import Transacao
from robo.servicos.email_entrada import baixar_anexos_imap, listar_pdfs

ETAPA = "ObterDados"


def executar(c: Contexto) -> None:
    entrada = c.config["entrada"]
    pasta = c.config.caminho("pasta_entrada")
    origens: dict[str, str] = {}

    if entrada["origem"] == "imap":
        baixados = com_retry(
            lambda: baixar_anexos_imap(
                entrada["imap_servidor"], entrada["imap_porta"],
                Config.segredo("IMAP_USUARIO"), Config.segredo("IMAP_SENHA"),
                entrada["imap_caixa"], entrada["assunto_filtro"], pasta,
                entrada["apenas_nao_lidos"], entrada["marcar_como_lido"]),
            "Ler caixa de entrada", c.tentativas, c.espera, ETAPA)
        origens = {p.name: f"e-mail: {assunto}" for p, assunto in baixados}
        c.log.info(f"{len(baixados)} anexo(s) PDF baixado(s) de e-mails com assunto "
                   f"'{entrada['assunto_filtro']}'.", extra=ctx(ETAPA))

    for pdf in listar_pdfs(pasta):
        c.fila.append(Transacao(arquivo=pdf, origem=origens.get(pdf.name, "pasta")))
    c.log.info(f"{len(c.fila)} fatura(s) na fila.", extra=ctx(ETAPA))
