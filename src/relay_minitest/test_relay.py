import email
import imaplib
import ipaddress
import smtplib
import ssl
import threading
import zipfile
from email.mime.text import MIMEText

import pytest
import requests


def test_login_basic_functioning(cmsetup, lp):
    """Test that an initial login creates a user automatically"""
    lp.sec("creating user and checking auto-creation")
    user1 = cmsetup.gen_users(1)[0]
    assert user1.addr
    assert user1.smtp
    assert user1.imap
    lp.indent(f"successfully logged in as {user1.addr}")


class TestSingleRelay:
    def test_one_on_one_send_and_receive(self, cmfactory, lp):
        ac1, ac2 = cmfactory.get_online_accounts(2)
        chat = cmfactory.get_accepted_chat(ac1, ac2)
        chat.send_text("message0")

        lp.sec("wait for ac2 to receive message")
        msg2 = ac2.wait_for_incoming_msg()
        assert msg2.get_snapshot().text == "message0"

    def test_send_dot(self, cmfactory, lp):
        ac1, ac2 = cmfactory.get_online_accounts(2)
        chat = cmfactory.get_accepted_chat(ac1, ac2)

        lp.sec("ac1: sending single dot message")
        chat.send_text(".")

        lp.sec("ac2: wait for receive")
        msg2 = ac2.wait_for_incoming_msg()
        assert msg2.get_snapshot().text == "."

    def test_realtime_over_the_relays_iroh_relay(self, cmfactory, tmp_path, lp):
        xdc = tmp_path / "app.xdc"
        with zipfile.ZipFile(xdc, "w") as z:
            z.writestr("index.html", "<html></html>")
        ac1, ac2 = cmfactory.get_online_accounts(2)
        msg1 = cmfactory.get_accepted_chat(ac1, ac2).send_message(file=str(xdc))
        msg2 = ac2.wait_for_incoming_msg()

        lp.sec("both advertise realtime, ac1 sends until ac2 gets data")
        msg1.send_webxdc_realtime_advertisement()
        msg2.send_webxdc_realtime_advertisement()
        got = []
        waiter = threading.Thread(
            target=lambda: got.append(ac2.wait_for_realtime_data(msg2.id)), daemon=True
        )
        waiter.start()
        for _ in range(60):
            msg1.send_webxdc_realtime_data(b"ping")
            waiter.join(1)
            if got:
                break
        assert got == [b"ping"], "no realtime data: is the iroh relay reachable?"


class TestMultiRelay:
    def test_one_on_one(self, cmfactory, cmfactory2, lp):
        ac1 = cmfactory.get_online_account()
        ac2 = cmfactory2.get_online_account()
        chat = cmfactory.get_accepted_chat(ac1, ac2)
        chat.send_text("hello from relay1")

        lp.sec("wait for ac2 to receive message from relay1")
        msg2 = ac2.wait_for_incoming_msg()
        assert msg2.get_snapshot().text == "hello from relay1"

    def test_securejoin(self, cmfactory, cmfactory2, lp):
        ac1 = cmfactory.get_online_account()
        ac2 = cmfactory2.get_online_account()

        lp.sec("ac1: create QR code and let ac2 scan it, starting the securejoin")
        qr = ac1.get_qr_code()

        lp.sec("ac2: start QR-code based setup contact protocol")
        ac2.secure_join(qr)
        ac1.wait_for_securejoin_inviter_success()

    def test_delivery_port_blocked(
        self, cmfactory, cmfactory2, relayadmin, relayadmin2, lp
    ):
        ac1 = cmfactory.get_online_account()
        ac2 = cmfactory2.get_online_account()
        chat = cmfactory.get_accepted_chat(ac1, ac2)

        lp.sec("block delivery ports on relay2, then send from relay1")
        relayadmin2.block_port(25)
        relayadmin2.block_port(443)
        relayadmin2.block_port(80)
        chat.send_text("should not arrive")
        # Postfix logs "status=deferred"; madmail logs one of:
        lines = relayadmin.wait_for_journal_match(
            "deferred|outbound delivery (failed, requeued|permanent failure|exceeded max_tries)"
        )
        lp.indent(lines.splitlines()[-1])

    def test_one_on_one_http_only(self, cmfactory, cmfactory2, relayadmin2, lp):
        ac1 = cmfactory.get_online_account()
        ac2 = cmfactory2.get_online_account()
        chat = cmfactory.get_accepted_chat(ac1, ac2)

        lp.sec("block port 25 on relay2, then send from relay1")
        relayadmin2.block_port(25)
        chat.send_text("should still arrive over https")
        msg2 = ac2.wait_for_incoming_msg()
        assert msg2.get_snapshot().text == "should still arrive over https"

    def test_one_on_one_smtp_only(self, cmfactory, cmfactory2, relayadmin2, lp):
        ac1 = cmfactory.get_online_account()
        ac2 = cmfactory2.get_online_account()
        chat = cmfactory.get_accepted_chat(ac1, ac2)

        lp.sec("block ports 80 and 443 on relay2, then send from relay1")
        relayadmin2.block_port(80)
        relayadmin2.block_port(443)
        chat.send_text("should still arrive over smtp")
        msg2 = ac2.wait_for_incoming_msg()
        assert msg2.get_snapshot().text == "should still arrive over smtp"


def test_hide_senders_ip_address(cmfactory, ssl_context):
    public_ip = requests.get("http://icanhazip.com").content.decode().strip()
    assert ipaddress.ip_address(public_ip)

    user1, user2 = cmfactory.get_online_accounts(2)
    chat = cmfactory.get_accepted_chat(user1, user2)

    chat.send_text("testing submission header cleanup")
    user2.wait_for_incoming_msg()
    # Delta Chat 2.63 stopped writing the legacy addr and mail_pw config keys.
    # The address and password live on the transport.
    transports = user2.list_transports()
    assert transports, "expected a configured transport"
    addr = transports[0]["addr"]
    pw = transports[0]["password"]
    host = addr.split("@")[1].strip("[]")

    # madmail's IMAP server doesn't implement SEARCH/UID SEARCH, fetch by range instead.
    imap = imaplib.IMAP4_SSL(host, ssl_context=ssl_context)
    imap.login(addr, pw)
    imap.select("INBOX")
    typ, data = imap.fetch("1:*", "(BODY.PEEK[])")
    assert typ == "OK"
    raw_messages = [item[1] for item in data if isinstance(item, tuple)]
    assert raw_messages, "expected at least one message"
    for raw in raw_messages:
        assert public_ip not in email.message_from_bytes(raw).as_string()


def test_unencrypted_rejection(cmsetup, lp):
    """Test that unencrypted messages are rejected by the relay."""
    lp.sec("creating users")
    u1, u2 = cmsetup.gen_users(2)

    lp.sec("sending unencrypted mail via SMTP")
    msg = MIMEText("unencrypted")
    msg["Subject"] = "test"
    msg["From"] = u1.addr
    msg["To"] = u2.addr

    try:
        u1.smtp.sendmail(u1.addr, [u2.addr], msg.as_string())
        pytest.fail("Unencrypted message was accepted!")
    except smtplib.SMTPDataError as e:
        assert e.smtp_code == 523
    except smtplib.SMTPRecipientsRefused as e:
        for addr, (code, msg) in e.recipients.items():
            assert code == 523


def test_login_domain_validation(maildomain, lp):
    """Test that IMAP LOGIN validates the domain part for JIT creation."""
    lp.sec("attempting login with invalid domain")
    # We use raw imaplib because cmsetup.gen_users() would fail at credential generation
    # or handle the error differently.
    user = f"invalid@{maildomain}.invalid"

    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    with imaplib.IMAP4_SSL(maildomain, ssl_context=ctx) as conn:
        try:
            conn.login(user, "password")
            pytest.fail("Login with invalid domain was accepted!")
        except imaplib.IMAP4.error as e:
            # Most relays return [AUTHENTICATIONFAILED] or similar
            assert "FAILED" in str(e) or "Invalid" in str(e)
