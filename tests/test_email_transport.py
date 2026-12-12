"""SMTP delivery tested only with fake transport, without network."""

import asyncio
import smtplib

import pytest
from pydantic import SecretStr

from app.notifications.email import EmailDeliveryError, EmailTransport


class FakeConnection:
    def __init__(self) -> None:
        self.actions: list[str] = []
        self.message = None
        self.fail_auth = False

    def ehlo(self) -> None:
        self.actions.append("ehlo")

    def starttls(self) -> None:
        self.actions.append("starttls")

    def login(self, username: str, password: str) -> None:
        self.actions.append("login")
        if self.fail_auth:
            raise smtplib.SMTPAuthenticationError(535, b"wrong password")

    def send_message(self, message) -> None:
        self.actions.append("send")
        self.message = message

    def quit(self) -> None:
        self.actions.append("quit")


def make_transport(connection: FakeConnection) -> EmailTransport:
    return EmailTransport(
        host="smtp.example.test",
        port=587,
        sender="bot@example.test",
        recipient="owner@example.test",
        username=SecretStr("private-user"),
        password=SecretStr("private-password"),
        smtp_factory=lambda host, port, timeout: connection,
    )


def test_success_tls_and_html_escaping() -> None:
    connection = FakeConnection()
    asyncio.run(
        make_transport(connection).send(
            subject="Price Hunter",
            text="SSD <script> price dropped",
        )
    )
    assert connection.actions == [
        "ehlo",
        "starttls",
        "ehlo",
        "login",
        "send",
        "quit",
    ]
    assert connection.message["Subject"] == "Price Hunter"
    html = connection.message.get_body(preferencelist=("html",)).get_content()
    assert "&lt;script&gt;" in html
    assert "<script>" not in html


def test_auth_error_redacted() -> None:
    connection = FakeConnection()
    connection.fail_auth = True
    with pytest.raises(EmailDeliveryError) as raised:
        asyncio.run(
            make_transport(connection).send(
                subject="Price Hunter", text="Hello"
            )
        )
    assert not raised.value.retryable
    assert "private-password" not in str(raised.value)
    assert connection.actions[-1] == "quit"


def test_reject_subject_header_injection() -> None:
    connection = FakeConnection()
    with pytest.raises(ValueError):
        asyncio.run(
            make_transport(connection).send(
                subject="Alert\nBcc: other@example.test", text="Hello"
            )
        )
    assert not connection.actions


def test_missing_credentials_pair() -> None:
    connection = FakeConnection()
    transport = make_transport(connection)
    transport.password = None
    with pytest.raises(EmailDeliveryError, match="CREDENTIALS_INCOMPLETE"):
        asyncio.run(transport.send(subject="Alert", text="Hello"))
