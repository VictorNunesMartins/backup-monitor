"""Alertas por e-mail (opcional).

O envio só acontece quando as variáveis de ambiente abaixo estão
definidas. Nunca coloque credenciais no código.

Obrigatórias: ``SMTP_HOST``, ``SMTP_USER``, ``SMTP_PASS``, ``MAIL_TO``

Opcionais:
    ``SMTP_PORT``     padrão 465 (SSL); use 587 para STARTTLS
    ``MAIL_FROM``     padrão = ``SMTP_USER``
    ``MAIL_SUBJECT``  padrão "Backup Monitor - Alerta"
"""

import logging
import os
import smtplib
import ssl
from collections.abc import Iterable
from dataclasses import dataclass
from email.message import EmailMessage

from backup_monitor.status import ALERT_STATUSES

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class SmtpSettings:
    host: str
    port: int
    user: str
    password: str
    mail_from: str
    mail_to: str
    subject: str

    @classmethod
    def from_env(cls) -> "SmtpSettings | None":
        """Lê as variáveis de ambiente. ``None`` = e-mail desativado."""
        env = os.environ
        host = env.get("SMTP_HOST", "").strip()
        user = env.get("SMTP_USER", "").strip()
        password = env.get("SMTP_PASS", "")
        mail_to = env.get("MAIL_TO", "").strip()

        if not (host and user and password and mail_to):
            return None

        return cls(
            host=host,
            port=int(env.get("SMTP_PORT", "465")),
            user=user,
            password=password,
            mail_from=env.get("MAIL_FROM", user).strip(),
            mail_to=mail_to,
            subject=env.get("MAIL_SUBJECT", "Backup Monitor - Alerta").strip(),
        )


def build_message_body(alert_jobs: list[dict], report_name: str | None = None) -> str:
    header = "Backups com aviso ou falha"
    if report_name:
        header += f" ({report_name})"

    lines = [
        f"- {job.get('job_name') or 'Job desconhecido'}: {job.get('status') or '?'}"
        for job in alert_jobs
    ]
    return f"{header}:\n\n" + "\n".join(lines)


def _send(settings: SmtpSettings, message: EmailMessage) -> None:
    context = ssl.create_default_context()
    if settings.port == 465:
        with smtplib.SMTP_SSL(settings.host, settings.port, context=context, timeout=30) as server:
            server.login(settings.user, settings.password)
            server.send_message(message)
    else:
        with smtplib.SMTP(settings.host, settings.port, timeout=30) as server:
            server.starttls(context=context)
            server.login(settings.user, settings.password)
            server.send_message(message)


def send_backup_alert(records: Iterable[dict], report_name: str | None = None) -> bool:
    """Envia um e-mail com os jobs em falha/aviso.

    Retorna ``True`` se o e-mail foi enviado; ``False`` se não havia
    alertas, se o SMTP não está configurado ou se o envio falhou.
    """
    alert_jobs = [r for r in records if r.get("status") in ALERT_STATUSES]
    if not alert_jobs:
        return False

    settings = SmtpSettings.from_env()
    if settings is None:
        log.debug("SMTP não configurado; alerta por e-mail ignorado.")
        return False

    message = EmailMessage()
    message["Subject"] = settings.subject
    message["From"] = settings.mail_from
    message["To"] = settings.mail_to
    message.set_content(build_message_body(alert_jobs, report_name))

    try:
        _send(settings, message)
    except (OSError, smtplib.SMTPException) as exc:
        log.error("Falha ao enviar e-mail: %s", exc)
        return False

    log.info("Alerta enviado para %s (%d jobs).", settings.mail_to, len(alert_jobs))
    return True
