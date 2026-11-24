
from django.conf import settings
from django.core.mail import send_mail


def send_verification_email(user, token):
    verification_url = (
        f"{settings.FRONTEND_URL}/verify-email/{token}/"
    )

    subject = "Verify Your Email"

    message = f"""Hello {user.first_name},

Welcome to our delivery platform.

Please verify your email by clicking the link below:

{verification_url}

This link expires in 24 hours.

If you did not create this account, ignore this email.
"""

    send_mail(
        subject,
        message,
        settings.DEFAULT_FROM_EMAIL,
        [user.email],
        fail_silently=False,
    )


def send_store_manager_invitation(user, token):
    """
    Send a store-manager account invitation to the manager's
    personal email address.
    """

    invitation_url = (
        f"{settings.FRONTEND_URL}"
        f"/store-manager/accept-invitation/{token}/"
    )

    subject = "Invitation to Manage a Store"

    message = f"""Hello {user.first_name},

You have been invited to manage a store on our delivery platform.

Your manager account has been created, but it is not active yet.

To accept this invitation and set your account password, use the link below:

{invitation_url}

This invitation expires in 24 hours.

If you were not expecting this invitation, you can ignore this email.
"""

    send_mail(
        subject,
        message,
        settings.DEFAULT_FROM_EMAIL,
        [user.email],
        fail_silently=False,
    )


def send_sms(phone_number, otp):
    # Existing SMS placeholder.
    print(f"OTP for {phone_number}: {otp}")
