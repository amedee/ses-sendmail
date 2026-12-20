import importlib.util
import io
from email.message import EmailMessage
from importlib.metadata import PackageNotFoundError
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from botocore.exceptions import BotoCoreError, ClientError

from ses_sendmail import cli


def test_extract_recipients_includes_to_cc_and_bcc() -> None:
    message = EmailMessage()
    message["To"] = "to@example.com, second@example.com"
    message["Cc"] = "cc@example.com"
    message["Bcc"] = "bcc@example.com"

    assert cli.extract_recipients(message) == [
        "to@example.com",
        "second@example.com",
        "cc@example.com",
        "bcc@example.com",
    ]


def test_send_via_ses_uses_message_and_recipients() -> None:
    message = EmailMessage()
    message["From"] = "sender@example.com"
    message.set_content("Hello")
    recipients = ["recipient@example.com"]
    ses = Mock()
    ses.send_raw_email.return_value = {"MessageId": "message-id"}

    with patch.object(cli.boto3, "client", return_value=ses) as client:
        result = cli.send_via_ses(message, recipients)

    client.assert_called_once_with(
        "ses",
        region_name=cli.AWS_REGION,
        aws_access_key_id=cli.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=cli.AWS_SECRET_ACCESS_KEY,
    )
    ses.send_raw_email.assert_called_once_with(
        Source="sender@example.com",
        Destinations=recipients,
        RawMessage={"Data": message.as_bytes()},
    )
    assert result == "message-id"


def test_main_sends_message_successfully_via_ses() -> None:
    raw_message = b"From: sender@example.com\nTo: recipient@example.com\n\nHello\n"
    stdin = SimpleNamespace(buffer=io.BytesIO(raw_message))
    ses = Mock()
    ses.send_raw_email.return_value = {"MessageId": "message-id"}

    with (
        patch.object(cli.sys, "stdin", stdin),
        patch.object(cli.boto3, "client", return_value=ses) as client,
        patch.object(cli.logger, "info") as log_info,
        patch.object(cli.logger, "error") as log_error,
    ):
        result = cli.main([])

    assert result is None
    client.assert_called_once_with(
        "ses",
        region_name=cli.AWS_REGION,
        aws_access_key_id=cli.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=cli.AWS_SECRET_ACCESS_KEY,
    )
    ses.send_raw_email.assert_called_once_with(
        Source="sender@example.com",
        Destinations=["recipient@example.com"],
        RawMessage={"Data": raw_message},
    )
    log_info.assert_called_once_with(
        "Email sent successfully to: %s; SES MessageId: %s",
        "recipient@example.com",
        "message-id",
    )
    log_error.assert_not_called()


def test_main_exits_when_message_has_no_recipients() -> None:
    stdin = SimpleNamespace(buffer=io.BytesIO(b"From: sender@example.com\n\nHello\n"))

    with (
        patch.object(cli.sys, "stdin", stdin),
        patch.object(cli.logger, "error") as log_error,
        pytest.raises(SystemExit) as exc_info,
    ):
        cli.main([])

    assert exc_info.value.code == 1
    log_error.assert_called_once_with("No valid recipients found")


@pytest.mark.parametrize("error", [OSError("read failed"), ValueError("invalid message")])
def test_main_exits_when_stdin_read_fails(error: OSError | ValueError) -> None:
    stdin = SimpleNamespace(buffer=io.BytesIO())

    with (
        patch.object(cli.sys, "stdin", stdin),
        patch.object(cli, "message_from_binary_file", side_effect=error),
        patch.object(cli.logger, "error") as log_error,
        pytest.raises(SystemExit) as exc_info,
    ):
        cli.main([])

    assert exc_info.value.code == 1
    log_error.assert_called_once_with("Failed to read email from stdin: %s", error)


def test_main_exits_when_ses_rejects_message() -> None:
    stdin = SimpleNamespace(
        buffer=io.BytesIO(b"From: sender@example.com\nTo: recipient@example.com\n\nHello\n")
    )
    error = ClientError(
        {"Error": {"Code": "MessageRejected", "Message": "rejected"}}, "SendRawEmail"
    )

    with (
        patch.object(cli.sys, "stdin", stdin),
        patch.object(cli, "send_via_ses", side_effect=error),
        patch.object(cli.logger, "error") as log_error,
        pytest.raises(SystemExit) as exc_info,
    ):
        cli.main([])

    assert exc_info.value.code == 1
    log_error.assert_called_once_with("Failed to send email via SES: %s", error)


def test_main_exits_when_ses_request_fails_with_botocore_error() -> None:
    stdin = SimpleNamespace(
        buffer=io.BytesIO(b"From: sender@example.com\nTo: recipient@example.com\n\nHello\n")
    )
    error = BotoCoreError()

    with (
        patch.object(cli.sys, "stdin", stdin),
        patch.object(cli, "send_via_ses", side_effect=error),
        patch.object(cli.logger, "error") as log_error,
        pytest.raises(SystemExit) as exc_info,
    ):
        cli.main([])

    assert exc_info.value.code == 1
    log_error.assert_called_once_with("Failed to send email via SES: %s", error)


def test_main_supports_help_and_version(capsys: pytest.CaptureFixture[str]) -> None:
    cli.main(["--help"])
    assert "Usage: ses-sendmail" in capsys.readouterr().out

    cli.main(["--version"])
    assert f"ses-sendmail version {cli.__version__}" in capsys.readouterr().out


def test_standalone_version_does_not_require_distribution_metadata() -> None:
    spec = importlib.util.spec_from_file_location("standalone_cli", cli.__file__)
    assert spec is not None and spec.loader is not None
    standalone_cli = importlib.util.module_from_spec(spec)

    with (
        patch("importlib.metadata.version", side_effect=PackageNotFoundError),
        patch("logging.getLogger"),
        patch("logging.handlers.SysLogHandler"),
    ):
        spec.loader.exec_module(standalone_cli)

    assert standalone_cli.__version__ == cli.__version__
