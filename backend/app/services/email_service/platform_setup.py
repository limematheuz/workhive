from email.message import EmailMessage
from smtplib import SMTPException

from app.core.config import settings
from app.services.email_service import transport
from app.services.email_service.layout import (
    base_layout, button, fallback_link, heading, lead, plain_body, warning_box,
)


def send_setup_verification(email: str, url: str) -> bool:
    if not settings.EMAIL_ENABLED or not settings.smtp_is_configured:
        return False
    message = EmailMessage()
    message["From"] = transport.from_address("Seguridad")
    message["To"] = email
    message["Subject"] = "Confirma tu correo para inicializar WorkHive"
    introduction = "Confirma que este correo te pertenece antes de crear la cuenta propietaria de WorkHive."
    expiry = "El enlace caduca en 10 minutos y deja de funcionar al completar la inicialización."
    message.set_content(plain_body([introduction, "", url, "", expiry,
                                   "Si no solicitaste esta alta, ignora el mensaje."]))
    message.add_alternative(base_layout(
        heading("Confirma tu correo") + lead(introduction)
        + button(url, "Confirmar correo y crear cuenta") + warning_box(expiry)
        + fallback_link(url), preview_text=introduction,
    ), subtype="html")
    try:
        return transport.send_email(message)
    except (SMTPException, OSError):
        return False
