# Usage

`ses-sendmail` reads a raw email message from standard input, extracts recipients from the `To`,
`Cc`, and `Bcc` headers, and submits the message to Amazon SES. It can be used as a sendmail-style
transport by Postfix.

```console
ses-sendmail < message.eml
```

The package also supports module invocation:

```console
python -m ses_sendmail < message.eml
```

AWS credentials are resolved using the standard `boto3` credential chain. Set
`AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` when using environment credentials. The AWS region
is read from `AWS_DEFAULT_REGION` and defaults to `eu-central-1`.

Use `ses-sendmail --help` for the command summary and `ses-sendmail --version` to display the
installed wrapper version. The process exits with status `1` when the message cannot be read, has no
recipients, or SES rejects the request.
