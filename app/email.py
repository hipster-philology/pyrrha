from flask import render_template
from flask_mail import Message
from smtplib import SMTPException
from threading import Thread

from app import mail
import logging


logger = logging.getLogger(__name__)


def _async(app, msg):
    with app.app_context():
        try:
            mail.send(msg)
        except (SMTPException, OSError) as e:
            logger.error("The email %r could not be sent: %s", msg.subject, e)


def send_email_async(app, recipient, subject, template, bcc=None, mailTriggerStatus=False, **kwargs):
    if (mailTriggerStatus):
        if not isinstance(recipient, list):
            recipient = [recipient]
        # Subject and body are written in the language of the person who triggered the email
        msg = Message(
            app.config['EMAIL_SUBJECT_PREFIX'] + ' ' + str(subject),
            sender=app.config['EMAIL_SENDER'],
            recipients=recipient, bcc=bcc)
        msg.body = render_template(template + '.txt', **kwargs)
        msg.html = render_template(template + '.html', **kwargs)
        Thread(target=_async, args=(app, msg)).start()
    else:
        logger.info('Warning, you are using Pyrrha without mail confirmation.' 
        ' If you are running it locally or for development purposes, do not worry'
        ' about this message. If you are using an online version, well, worry about it.')
