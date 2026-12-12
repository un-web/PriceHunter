"""SMTP/TLS email transport; no SMTP operation during module import or CI."""

import asyncio
import html
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import parseaddr
from typing import Protocol

from pydantic import SecretStr


@dataclass(frozen=True)
class EmailDeliveryError(Exception):
    code: str
    retryable: bool

    def __str__(self) -> str:
        return self.code


class SmtpConnection(Protocol):
    def ehlo(self) -> object: ...

    def starttls(self) -> object: ...

    def login(self, username: str, password: str) -> object: ...

    def send_message(self, message: EmailMessage) -> object: ...

    def quit(self) -> object: ...


class SmtpFactory(Protocol):
    def __call__(
        self, host: str, port: int, timeout: float
    ) -> SmtpConnection: ...


def default_smtp_factory(
    host: str, port: int, timeout: float
) -> SmtpConnection:
    return smtplib.SMTP(host=host, port=port, timeout=timeout)


def _mailbox(value: str) -> str:
    name, address = parseaddr(value)
    if name or address != value or "@" not in address:
        raise ValueError("email mailbox must be a plain address")
    if any(char in value for char in "\r\n"):
        raise ValueError("email mailbox has invalid characters")
    return address


@dataclass
class EmailTransport:
    host: str
    port: int
    sender: str
    recipient: str
    username: SecretStr | None = None
    password: SecretStr | None = None
    smtp_factory: SmtpFactory = default_smtp_factory
    timeout: float = 10.0

    def _send_sync(self, message: EmailMessage) -> None:
        connection: SmtpConnection | None = None
        try:
            connection = self.smtp_factory(self.host, self.port, self.timeout)
            connection.ehlo()
            connection.starttls()
            connection.ehlo()
            if self.username is not None and self.password is not None:
                connection.login(
                    self.username.get_secret_value(),
                    self.password.get_secret_value(),
                )
            connection.send_message(message)
        except smtplib.SMTPAuthenticationError:
            raise EmailDeliveryError("AUTHENTICATION_FAILED", False) from None
        except (smtplib.SMTPServerDisconnected, TimeoutError, OSError):
            raise EmailDeliveryError("SMTP_TEMPORARY_ERROR", True) from None
        except smtplib.SMTPException:
            raise EmailDeliveryError("SMTP_DELIVERY_FAILED", True) from None
        except EmailDeliveryError:
            raise
        except Exception:
            raise EmailDeliveryError("SMTP_TRANSPORT_ERROR", True) from None
        finally:
            if connection is not None:
                try:
                    connection.quit()
                except Exception:
                    pass

    async def send(
        self, *, subject: str, text: str
    ) -> None:
        """Send a plain and HTML multipart notification after STARTTLS."""
        if not self.host or not 1 <= self.port <= 65535:
            raise EmailDeliveryError("CONFIG_MISSING", False)
        if bool(self.username) != bool(self.password):
            raise EmailDeliveryError("CREDENTIALS_INCOMPLETE", False)
        if not subject or "\r" in subject or "\n" in subject:
            raise ValueError("email subject must be a single line")
        if not text:
            raise ValueError("message body must not be empty")
        sender = _mailbox(self.sender)
        recipient = _mailbox(self.recipient)
        message = EmailMessage()
        message["From"] = sender
        message["To"] = recipient
        message["Subject"] = subject
        message.set_content(text)
        safe_html = html.escape(text).replace("\n", "<br>")
        message.add_alternative(
            f"<html><body><p>{safe_html}</p></body></html>",
            subtype="html",
        )
        await asyncio.to_thread(self._send_sync, message)
