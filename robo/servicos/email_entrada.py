"""Gatilho: baixa PDFs de e-mails (IMAP, funciona com Gmail e Outlook) para a pasta de entrada."""
import email
import imaplib
import re
from email.header import decode_header, make_header
from pathlib import Path


def _nome_seguro(nome: str) -> str:
    nome = str(make_header(decode_header(nome)))
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", nome).strip() or "anexo.pdf"


def baixar_anexos_imap(servidor: str, porta: int, usuario: str, senha: str, caixa: str,
                       assunto: str, destino: Path, apenas_nao_lidos: bool = True,
                       marcar_como_lido: bool = True, timeout: int = 30) -> list[tuple[Path, str]]:
    """Retorna [(caminho_do_pdf, assunto_do_email)] dos anexos baixados."""
    destino.mkdir(parents=True, exist_ok=True)
    baixados: list[tuple[Path, str]] = []
    with imaplib.IMAP4_SSL(servidor, porta, timeout=timeout) as imap:
        imap.login(usuario, senha)
        imap.select(caixa)
        criterio = ["UNSEEN"] if apenas_nao_lidos else []
        criterio += ["SUBJECT", f'"{assunto}"']
        _, ids = imap.search("UTF-8", *criterio) if not assunto.isascii() else imap.search(None, *criterio)
        for num in ids[0].split():
            _, partes = imap.fetch(num, "(BODY.PEEK[])")
            msg = email.message_from_bytes(partes[0][1])
            assunto_msg = str(make_header(decode_header(msg.get("Subject", ""))))
            for parte in msg.walk():
                nome = parte.get_filename()
                if not nome or not nome.lower().endswith(".pdf"):
                    continue
                arquivo = destino / f"{num.decode()}_{_nome_seguro(nome)}"
                arquivo.write_bytes(parte.get_payload(decode=True))
                baixados.append((arquivo, assunto_msg))
            if marcar_como_lido:
                imap.store(num, "+FLAGS", "\\Seen")
    return baixados


def listar_pdfs(pasta: Path) -> list[Path]:
    pasta.mkdir(parents=True, exist_ok=True)
    return sorted(p for p in pasta.iterdir() if p.suffix.lower() == ".pdf")
