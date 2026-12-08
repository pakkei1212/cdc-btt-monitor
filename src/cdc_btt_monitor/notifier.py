import smtplib
import ssl
from email.message import EmailMessage
from .models import Status
from .oauth import access_token


def format_email(result, config):
    if result.status != Status.AVAILABLE or not result.verified or not result.slots:
        raise ValueError("Availability email requires verified confirmed slots")
    message = EmailMessage()
    message["Subject"] = "[CDC BTT Alert] eAppointment Slot Available"
    message["From"] = config.email_from or "sender@example.invalid"
    message["To"] = config.email_to or "recipient@example.invalid"
    lines = ["CDC counter eAppointment availability detected.", "",
             f"Appointment type: {result.slots[0].appointment_type}",
             f"Earliest confirmed slot: {result.slots[0].starts_at:%Y-%m-%d %H:%M} SGT",
             f"Number of confirmed available slots: {len(result.slots)}", "", "Available appointments:"]
    lines += [f"- {s.starts_at:%A, %Y-%m-%d %H:%M} SGT" for s in result.slots]
    lines += ["", "Booking link:", result.target_url, "", f"Checked at: {result.ended_at:%Y-%m-%d %H:%M:%S} SGT",
              f"Calendar coverage: {'Complete' if result.coverage_complete else 'Partial'}",
              *result.warnings, "", "Please book manually as soon as possible.",
              "Availability may change before you complete the booking.",
              "Confirm with CDC that this counter service accepts standalone BTT booking."]
    message.set_content("\n".join(lines))
    return message


def send(message, config):
    config.validate(email=True)
    bearer = access_token(config) if config.smtp_auth == "microsoft_oauth" else None
    context = ssl.create_default_context()
    factory = smtplib.SMTP_SSL if config.smtp_security == "tls" else smtplib.SMTP
    kwargs = {"timeout": 30}
    if config.smtp_security == "tls":
        kwargs["context"] = context
    with factory(config.smtp_host, config.smtp_port, **kwargs) as smtp:
        smtp.ehlo()
        if config.smtp_security == "starttls":
            smtp.starttls(context=context)
            smtp.ehlo()
        if bearer:
            # smtplib performs base64 encoding. Respond empty to an error challenge;
            # never send the bearer token a second time or fall back to password auth.
            auth = f"user={config.smtp_username}\x01auth=Bearer {bearer}\x01\x01"
            smtp.auth("XOAUTH2", lambda challenge=None: auth if challenge is None else "", initial_response_ok=True)
        elif config.smtp_username:
            smtp.login(config.smtp_username, config.smtp_password)
        refused = smtp.send_message(message)
        if refused:
            raise smtplib.SMTPException("SMTP refused one or more recipients")


def notify(result, config):
    if result.status != Status.AVAILABLE or not result.verified or not result.slots:
        result.email_outcome = "not_applicable"
        return
    message = format_email(result, config)
    if config.dry_run:
        # Keep recipient addresses and credentials out of dry-run output/artifacts.
        print(config.redact(message.as_string()))
        result.email_outcome = "dry_run"
    else:
        send(message, config)
        result.email_outcome = "sent"


def test_email(config):
    message = EmailMessage()
    message["Subject"] = "[CDC BTT Monitor] Explicit email delivery test"
    message["From"], message["To"] = config.email_from, config.email_to
    message.set_content("This is an explicitly requested SMTP configuration test. No availability check was performed.")
    send(message, config)
