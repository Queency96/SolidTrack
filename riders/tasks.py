
"""
Rider withdrawal recovery tasks.

Reconciles stale PROCESSING withdrawals against their existing
Paystack transfer references. This task never initiates transfers.
"""

import logging
from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from riders.models import RiderWithdrawal


logger = logging.getLogger(__name__)


# Allow time for Paystack to process a newly initiated transfer.
WITHDRAWAL_RECONCILIATION_DELAY_MINUTES = 5

# Bound each sweep so a large backlog does not monopolize a worker.
WITHDRAWAL_RECONCILIATION_BATCH_SIZE = 100


@shared_task(
    name="riders.reconcile_pending_withdrawals",
)
def reconcile_pending_withdrawals():
    """
    Reconcile stale PROCESSING withdrawals with Paystack.

    Runs every five minutes via Celery Beat.

    Only verifies existing transfer references. It never creates
    or retries a Paystack transfer.
    """

    from riders.withdrawal_services import RiderWithdrawalService

    cutoff = timezone.now() - timedelta(
        minutes=WITHDRAWAL_RECONCILIATION_DELAY_MINUTES,
    )

    candidate_ids = list(
        RiderWithdrawal.objects
        .filter(
            status=RiderWithdrawal.Status.PROCESSING,
            paystack_transfer_reference__gt="",
            updated_at__lte=cutoff,
        )
        .order_by("updated_at", "created_at")
        .values_list("pk", flat=True)[:WITHDRAWAL_RECONCILIATION_BATCH_SIZE]
    )

    checked = 0
    succeeded = 0
    payout_failed = 0
    still_processing = 0
    errors = 0

    for withdrawal_id in candidate_ids:
        try:
            withdrawal = RiderWithdrawalService.reconcile_payout(
                withdrawal_id=withdrawal_id,
            )

            withdrawal.refresh_from_db(
                fields=["status"],
            )

            checked += 1

            if withdrawal.status == RiderWithdrawal.Status.SUCCESS:
                succeeded += 1

            elif withdrawal.status == RiderWithdrawal.Status.FAILED:
                payout_failed += 1

            elif withdrawal.status == RiderWithdrawal.Status.PROCESSING:
                still_processing += 1

        except Exception:
            errors += 1

            logger.exception(
                "Automatic payout reconciliation failed "
                "for withdrawal %s.",
                withdrawal_id,
            )

            # Avoid repeatedly selecting one failing withdrawal
            # ahead of the rest of the reconciliation backlog.
            RiderWithdrawal.objects.filter(
                pk=withdrawal_id,
                status=RiderWithdrawal.Status.PROCESSING,
            ).update(
                updated_at=timezone.now(),
            )

    if checked or errors:
        logger.info(
            "Rider withdrawal reconciliation: checked=%s "
            "succeeded=%s payout_failed=%s "
            "still_processing=%s errors=%s",
            checked,
            succeeded,
            payout_failed,
            still_processing,
            errors,
        )

    return {
        "checked": checked,
        "succeeded": succeeded,
        "payout_failed": payout_failed,
        "still_processing": still_processing,
        "errors": errors,
    }
