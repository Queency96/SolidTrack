
import logging
from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .models import EmailOutbox


logger = logging.getLogger(__name__)


# A processing record older than this is considered abandoned.
OUTBOX_LOCK_TIMEOUT_MINUTES = 15

# Maximum number of records queued by one sweep.
OUTBOX_BATCH_SIZE = 100

# Retry delay starts at 60 seconds and doubles after each failure.
OUTBOX_INITIAL_RETRY_SECONDS = 60
OUTBOX_MAX_RETRY_SECONDS = 3600


@shared_task(
    bind=True,
    name="accounts.deliver_email_outbox",
    ignore_result=True,
    max_retries=0,
)
def deliver_email_outbox(self, outbox_id):
    """
    Deliver one email from the database-backed outbox.

    The record is claimed inside a short database transaction.
    SMTP delivery happens outside that transaction.

    Failed deliveries are rescheduled in the database using
    exponential backoff.
    """

    now = timezone.now()

    # Claim the email so concurrent workers cannot normally
    # process the same pending record simultaneously.
    with transaction.atomic():
        try:
            outbox = (
                EmailOutbox.objects
                .select_for_update()
                .get(pk=outbox_id)
            )
        except EmailOutbox.DoesNotExist:
            logger.warning(
                "Email outbox record %s does not exist.",
                outbox_id,
            )
            return

        if outbox.status != EmailOutbox.Status.PENDING:
            return

        if outbox.next_attempt_at > now:
            return

        if outbox.attempts >= outbox.max_attempts:
            outbox.status = EmailOutbox.Status.FAILED
            outbox.locked_at = None

            if not outbox.last_error:
                outbox.last_error = (
                    "Maximum delivery attempts reached."
                )

            outbox.save(
                update_fields=[
                    "status",
                    "locked_at",
                    "last_error",
                    "updated_at",
                ]
            )
            return

        outbox.status = EmailOutbox.Status.PROCESSING
        outbox.locked_at = now
        outbox.last_attempt_at = now
        outbox.attempts += 1

        outbox.save(
            update_fields=[
                "status",
                "locked_at",
                "last_attempt_at",
                "attempts",
                "updated_at",
            ]
        )

        # Copy delivery data before leaving the transaction.
        recipient_email = outbox.recipient_email
        subject = outbox.subject
        body = outbox.body
        current_attempt = outbox.attempts
        max_attempts = outbox.max_attempts

    # Never hold database locks while communicating with SMTP.
    try:
        sent_count = send_mail(
            subject=subject,
            message=body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[recipient_email],
            fail_silently=False,
        )

        if sent_count != 1:
            raise RuntimeError(
                "Email backend did not confirm successful delivery."
            )

    except Exception as exc:
        retry_delay = min(
            OUTBOX_INITIAL_RETRY_SECONDS
            * (2 ** (current_attempt - 1)),
            OUTBOX_MAX_RETRY_SECONDS,
        )

        with transaction.atomic():
            try:
                failed_outbox = (
                    EmailOutbox.objects
                    .select_for_update()
                    .get(pk=outbox_id)
                )
            except EmailOutbox.DoesNotExist:
                return

            # Do not overwrite a record that another process
            # has already recovered or changed.
            if failed_outbox.status != EmailOutbox.Status.PROCESSING:
                return

            failed_outbox.locked_at = None
            failed_outbox.last_error = str(exc)[:4000]

            if current_attempt >= max_attempts:
                failed_outbox.status = EmailOutbox.Status.FAILED
            else:
                failed_outbox.status = EmailOutbox.Status.PENDING
                failed_outbox.next_attempt_at = (
                    timezone.now()
                    + timedelta(seconds=retry_delay)
                )

            failed_outbox.save(
                update_fields=[
                    "status",
                    "locked_at",
                    "last_error",
                    "next_attempt_at",
                    "updated_at",
                ]
            )

        logger.error(
            "Email outbox delivery failed. "
            "Record=%s Attempt=%s/%s Error=%s",
            outbox_id,
            current_attempt,
            max_attempts,
            exc,
        )
        return

    # Record successful delivery.
    with transaction.atomic():
        try:
            sent_outbox = (
                EmailOutbox.objects
                .select_for_update()
                .get(pk=outbox_id)
            )
        except EmailOutbox.DoesNotExist:
            return

        if sent_outbox.status != EmailOutbox.Status.PROCESSING:
            return

        sent_outbox.status = EmailOutbox.Status.SENT
        sent_outbox.sent_at = timezone.now()
        sent_outbox.locked_at = None
        sent_outbox.last_error = ""

        sent_outbox.save(
            update_fields=[
                "status",
                "sent_at",
                "locked_at",
                "last_error",
                "updated_at",
            ]
        )

    logger.info(
        "Email outbox delivery succeeded. Record=%s",
        outbox_id,
    )


@shared_task(
    name="accounts.sweep_email_outbox",
    ignore_result=True,
)
def sweep_email_outbox():
    """
    Find pending emails due for delivery and recover records
    abandoned by workers.

    This task is intended to run periodically through Celery Beat.
    """

    now = timezone.now()

    stale_lock_time = now - timedelta(
        minutes=OUTBOX_LOCK_TIMEOUT_MINUTES
    )

    recovered_count = 0
    failed_count = 0

    # Recover abandoned PROCESSING records, including records
    # whose locked_at field is unexpectedly NULL.
    stale_records = (
        EmailOutbox.objects
        .filter(status=EmailOutbox.Status.PROCESSING)
        .filter(
            Q(locked_at__lt=stale_lock_time)
            | Q(locked_at__isnull=True)
        )
    )

    # Process recovery in bounded batches.
    stale_ids = list(
        stale_records
        .order_by("created_at")
        .values_list("id", flat=True)[:OUTBOX_BATCH_SIZE]
    )

    for outbox_id in stale_ids:
        with transaction.atomic():
            try:
                outbox = (
                    EmailOutbox.objects
                    .select_for_update()
                    .get(pk=outbox_id)
                )
            except EmailOutbox.DoesNotExist:
                continue

            # Recheck because another sweep or worker may have
            # changed the record since the initial selection.
            if outbox.status != EmailOutbox.Status.PROCESSING:
                continue

            if (
                outbox.locked_at is not None
                and outbox.locked_at >= stale_lock_time
            ):
                continue

            outbox.locked_at = None
            outbox.last_error = (
                "Recovered after an abandoned processing lock."
            )

            if outbox.attempts >= outbox.max_attempts:
                outbox.status = EmailOutbox.Status.FAILED
                failed_count += 1
            else:
                outbox.status = EmailOutbox.Status.PENDING
                outbox.next_attempt_at = now
                recovered_count += 1

            outbox.save(
                update_fields=[
                    "status",
                    "locked_at",
                    "last_error",
                    "next_attempt_at",
                    "updated_at",
                ]
            )

    # Find due pending emails. Records that have exhausted their
    # retry limit are marked FAILED instead of being dispatched.
    pending_ids = list(
        EmailOutbox.objects
        .filter(
            status=EmailOutbox.Status.PENDING,
            next_attempt_at__lte=now,
        )
        .order_by("created_at")
        .values_list("id", flat=True)[:OUTBOX_BATCH_SIZE]
    )

    queued_count = 0
    exhausted_count = 0

    for outbox_id in pending_ids:
        should_queue = False

        # Lock and recheck each record before dispatching it.
        with transaction.atomic():
            try:
                outbox = (
                    EmailOutbox.objects
                    .select_for_update()
                    .get(pk=outbox_id)
                )
            except EmailOutbox.DoesNotExist:
                continue

            if outbox.status != EmailOutbox.Status.PENDING:
                continue

            if outbox.next_attempt_at > timezone.now():
                continue

            if outbox.attempts >= outbox.max_attempts:
                outbox.status = EmailOutbox.Status.FAILED
                outbox.locked_at = None

                if not outbox.last_error:
                    outbox.last_error = (
                        "Maximum delivery attempts reached."
                    )

                outbox.save(
                    update_fields=[
                        "status",
                        "locked_at",
                        "last_error",
                        "updated_at",
                    ]
                )

                exhausted_count += 1
                continue

            should_queue = True

        if not should_queue:
            continue

        try:
            deliver_email_outbox.delay(str(outbox_id)) # type: ignore
            queued_count += 1

        except Exception:
            # Keep the record PENDING. A future sweep can retry
            # dispatching it.
            logger.warning(
                "Could not queue email outbox record %s. "
                "A future sweep will retry it.",
                outbox_id,
                exc_info=True,
            )

    logger.info(
        "Email outbox sweep completed. "
        "Recovered=%s Failed=%s Exhausted=%s Queued=%s",
        recovered_count,
        failed_count,
        exhausted_count,
        queued_count,
    )
