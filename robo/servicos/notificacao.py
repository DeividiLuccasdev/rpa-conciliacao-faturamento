"""Envio do resumo da execução por e-mail (SMTP) e/ou Slack/Teams (webhook)."""
import smtplib
from email.message import EmailMessage
from pathlib import Path

import requests


def montar_texto(resumo: dict, nome_robo: str, erros: list[str]) -> str:
    linhas = [f"Resumo da execução - {nome_robo}", ""]
    for k, v in resumo.items():
        v = f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") if isinstance(v, float) else v
        linhas.append(f"- {k}: {v}")
    if erros:
        linhas += ["", "Itens com erro:"] + [f"- {e}" for e in erros]
    return "\n".join(linhas)


def enviar_email(servidor: str, porta: int, usuario: str, senha: str, destinatarios: list[str],
                 assunto: str, corpo: str, anexo: Path | None = None) -> None:
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = usuario, ", ".join(destinatarios), assunto
    msg.set_content(corpo)
    if anexo:
        msg.add_attachment(anexo.read_bytes(), maintype="application",
                           subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet", filename=anexo.name)
    with smtplib.SMTP(servidor, porta, timeout=30) as s:
        s.starttls()
        s.login(usuario, senha)
        s.send_message(msg)


def enviar_webhook(url: str, tipo: str, texto: str) -> None:
    corpo = {"text": texto} if tipo == "slack" else {"text": texto.replace("\n", "<br>")}  # Teams aceita markdown/HTML simples
    r = requests.post(url, json=corpo, timeout=15)
    r.raise_for_status()
