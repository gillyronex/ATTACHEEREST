# core/utils.py
from django.core.mail import EmailMultiAlternatives

def send_html_email(subject, text_content, html_content, recipient_list):
    email = EmailMultiAlternatives(
        subject=subject,
        body=text_content,
        from_email=None,  # Use DEFAULT_FROM_EMAIL from settings
        to=recipient_list,
    )
    email.attach_alternative(html_content, "text/html")
    email.send()
