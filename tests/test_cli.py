import importlib.util
import io
from email.message import EmailMessage
from importlib.metadata import PackageNotFoundError
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from botocore.exceptions import ClientError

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


def test_main_reads_stdin_and_sends_message() -> None:
    raw_message = b"From: sender@example.com\nTo: recipient@example.com\n\nHello\n"
    stdin = SimpleNamespace(buffer=io.BytesIO(raw_message))

    with (
        patch.object(cli.sys, "stdin", stdin),
        patch.object(cli, "send_via_ses", return_value="message-id") as send,
        patch.object(cli.logger, "info") as log_info,
    ):
        cli.main([])

    message, recipients = send.call_args.args
    assert message["From"] == "sender@example.com"
    assert recipients == ["recipient@example.com"]
    log_info.assert_called_once()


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
    log_error.assert_called_once()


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
