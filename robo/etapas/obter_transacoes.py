"""Etapa 2 - Obtenção de dados: baixa anexos do e-mail (se configurado) e monta a fila de PDFs.

Cada PDF é RESERVADO antes de entrar na fila: sai de `entrada/` para `em_processamento/`
com uma renomeação, que é atômica no mesmo disco. Se outro processo pegou o arquivo
primeiro, a renomeação falha e o item é simplesmente ignorado: dois processos nunca
tratam o mesmo PDF. Arquivos que ficaram em `em_processamento/` (execução anterior
que caiu) voltam para a fila; o diário de lançamentos evita relançá-los no ERP.
"""
import os
from pathlib import Path

from robo.etapas.contexto import Contexto
from robo.framework.config import Config
from robo.framework.logger import ctx
from robo.framework.retry import com_retry
from robo.modelos import Transacao
from robo.servicos.email_entrada import baixar_anexos_imap, listar_pdfs

ETAPA = "ObterDados"


def reservar(pdf: Path, pasta_reservados: Path) -> Path | None:
    """Move o PDF para a pasta de reservados. Devolve o novo caminho, ou None se outro
    processo o reservou primeiro.

    Só renomear NÃO basta no Windows: se dois processos abrem o arquivo quase juntos, o
    segundo "renomeia" o arquivo que já está no destino (mesmo nome) e recebe sucesso.
    Por isso a posse é decidida antes, criando um marcador com O_CREAT | O_EXCL, que o
    sistema de arquivos garante que só um processo consegue criar."""
    destino = pasta_reservados / pdf.name
    marcador = pasta_reservados / f".{pdf.name}.reserva"
    try:
        fd = os.open(marcador, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except (FileExistsError, PermissionError):
        # outro processo está reservando este arquivo agora (no Windows, um marcador
        # sendo apagado naquele instante responde "acesso negado")
        return None
    os.close(fd)
    try:
        if not pdf.exists():
            return None  # outro processo já concluiu a reserva antes de nós
        if destino.exists():
            raise FileExistsError(destino)  # nome repetido de verdade (outro PDF com o mesmo nome)
        os.rename(pdf, destino)
    except FileNotFoundError:
        return None  # outro processo já concluiu a reserva antes de nós
    finally:
        marcador.unlink(missing_ok=True)
    return destino


def executar(c: Contexto) -> None:
    entrada = c.config["entrada"]
    pasta = c.config.caminho("pasta_entrada")
    reservados = c.config.caminho("pasta_em_processamento")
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

    # 1) Sobras de uma execução que caiu no meio (só chegamos aqui com a trava de instância)
    for pdf in listar_pdfs(reservados):
        c.log.warning("Arquivo de execução anterior interrompida; será retomado.", extra=ctx(ETAPA, pdf.name))
        c.fila.append(Transacao(arquivo=pdf, origem="retomado"))

    # 2) Novos arquivos: reserva atômica
    for pdf in listar_pdfs(pasta):
        try:
            destino = reservar(pdf, reservados)
        except PermissionError:
            c.log.warning("Arquivo em uso (ainda sendo copiado ou verificado); fica para a próxima execução.",
                          extra=ctx(ETAPA, pdf.name))
            continue
        except FileExistsError:
            c.log.warning("Já existe um arquivo com este nome em processamento; ficará para a próxima execução.",
                          extra=ctx(ETAPA, pdf.name))
            continue
        if destino is None:
            c.log.info("Arquivo já reservado por outro processo; ignorado.", extra=ctx(ETAPA, pdf.name))
            continue
        c.fila.append(Transacao(arquivo=destino, origem=origens.get(pdf.name, "pasta")))
    c.log.info(f"{len(c.fila)} fatura(s) na fila.", extra=ctx(ETAPA))
