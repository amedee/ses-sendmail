# ses-sendmail

A sendmail-compatible wrapper that reads a raw email from standard input and sends it through
Amazon Simple Email Service (SES). It is designed to be called as a Postfix transport.

## Requirements

- Python 3.10 or newer
- AWS credentials with permission to send raw email through SES

## Installation

Install the package in the Python environment used by your mail transport:

```console
python -m pip install .
```

This installs the `ses-sendmail` command. The package can also be run as a module with
`python -m ses_sendmail`.

## Configuration and usage

The command reads the raw email from standard input. It uses recipients in the `To`, `Cc`, and
`Bcc` headers and submits the message to SES:

```console
ses-sendmail < message.eml
```

`boto3` uses its standard AWS credential provider chain. Environment credentials can be supplied
with `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY`. Set `AWS_DEFAULT_REGION` to select the SES
region; the default is `eu-central-1`.

See [the usage guide](docs/usage.md) for additional details. The wrapper logs to syslog and returns
a non-zero exit status if it cannot read the message, finds no recipients, or SES reports a failure.

## Development

Install the package and development tools, then run the checks:

```console
python -m pip install --editable . --group dev
ruff check .
ruff format --check .
pytest
python -m build
```

To run the pre-commit hooks locally, install the development dependencies and run
`pre-commit install`.
