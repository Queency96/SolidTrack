
"""
Thin HTTP client for the Paystack API.

Handles authentication, timeouts, retries, and error
translation. All outbound calls go through this class so
that retry policy, logging, and error shapes are consistent.

Reference: https://paystack.com/docs/api/
"""

import logging

import requests

from django.conf import settings
from urllib.parse import urlencode
from .exceptions import (
    PaymentProviderError,
    PaymentProviderTimeout,
)


logger = logging.getLogger(__name__)


class PaystackClient:
    """
    Minimal Paystack REST client.

    Only the endpoints this project needs are wrapped.
    """

    BASE_URL = "https://api.paystack.co"

    DEFAULT_TIMEOUT = 15
    DEFAULT_RETRIES = 2

    # ==================================================
    # Transaction API
    # ==================================================

    @classmethod
    def initialize_transaction(
        cls,
        *,
        email,
        amount_kobo,
        reference,
        callback_url=None,
        metadata=None,
    ):
        """
        Initialize a card / bank transfer payment.

        amount_kobo is the amount in the smallest currency
        unit (kobo for NGN).
        """

        payload = {
            "email": email,
            "amount": int(amount_kobo),
            "reference": reference,
            "currency": "NGN",
        }

        if callback_url:
            payload["callback_url"] = callback_url

        if metadata:
            payload["metadata"] = metadata

        return cls._post(
            "/transaction/initialize",
            payload,
        )

    @classmethod
    def verify_transaction(cls, *, reference):
        """
        Verify a completed transaction by reference.
        """

        return cls._get(
            f"/transaction/verify/{reference}"
        )

    # ==================================================
    # Dedicated Virtual Account API
    # ==================================================

    @classmethod
    def create_dedicated_account(
        cls,
        *,
        customer_email,
        first_name,
        last_name,
        phone,
        preferred_bank="paystack-titan",
        metadata=None,
    ):
        """
        Create a Dedicated Virtual Account (DVA).
        """

        payload = {
            "email": customer_email,
            "first_name": first_name,
            "last_name": last_name,
            "phone": phone,
            "preferred_bank": preferred_bank,
            "country": "NG",
        }

        if metadata:
            payload["metadata"] = metadata

        return cls._post(
            "/dedicated_account",
            payload,
        )

    @classmethod
    def get_dedicated_account(cls, *, account_id):
        """
        Fetch an existing DVA by its Paystack ID.
        """

        return cls._get(
            f"/dedicated_account/{account_id}"
        )

    # ==================================================
    # Transfer Recipient API
    # ==================================================

    @classmethod
    def create_transfer_recipient(
        cls,
        *,
        name,
        account_number,
        bank_code,
        description=None,
        metadata=None,
    ):
        """
        Register a Nigerian bank account as a Paystack
        transfer recipient.

        account_number: Bank account number.
        bank_code: Paystack-supported bank code.

        Automatic retries are disabled because repeating
        recipient creation may create duplicate recipients.
        """

        payload = {
            "type": "nuban",
            "name": name,
            "account_number": str(account_number),
            "bank_code": str(bank_code),
            "currency": "NGN",
        }

        if description:
            payload["description"] = description

        if metadata:
            payload["metadata"] = metadata

        return cls._post(
            "/transferrecipient",
            payload,
            retries=0,
        )

    # ==================================================
    # Transfer API
    # ==================================================

    @classmethod
    def initiate_transfer(
        cls,
        *,
        amount_kobo,
        recipient,
        reference,
        reason,
    ):
        """
        Initiate a transfer from the Paystack balance
        to a registered transfer recipient.

        amount_kobo: Amount in kobo.
        recipient: Paystack transfer recipient code.
        reference: Unique application-generated reference.

        Automatic retries are deliberately disabled.

        A timeout or connection failure does not prove
        that Paystack failed to process the transfer.
        The caller must verify the transfer reference
        before attempting another transfer.
        """

        payload = {
            "source": "balance",
            "amount": int(amount_kobo),
            "recipient": recipient,
            "reference": reference,
            "reason": reason,
            "currency": "NGN",
        }

        return cls._post(
            "/transfer",
            payload,
            retries=0,
        )

    @classmethod
    def verify_transfer(cls, *, reference):
        """
        Verify a transfer using its unique reference.

        This should be used to reconcile transfers whose
        initiation request timed out or returned an
        uncertain result.
        """

        return cls._get(
            f"/transfer/verify/{reference}"
        )

    # ==================================================
    # HTTP primitives
    # ==================================================

    @classmethod
    def _get(cls, path):
        return cls._request("GET", path)

    @classmethod
    def _post(cls, path, payload, retries=None):
        return cls._request(
            "POST",
            path,
            payload,
            retries=retries,
        )

    # ==================================================

    @classmethod
    def _request(
        cls,
        method,
        path,
        payload=None,
        retries=None,
    ):
        """
        Execute an HTTP request against Paystack.

        Retries connection errors, timeouts, and 5xx
        responses according to the configured retry budget.

        Individual calls can override the retry budget.
        Transfer creation and initiation use zero retries
        to prevent duplicate financial operations.
        """

        url = f"{cls.BASE_URL}{path}"
        headers = cls._build_headers()

        retry_budget = (
            cls.DEFAULT_RETRIES
            if retries is None
            else max(0, int(retries))
        )

        last_exception = None

        for attempt in range(retry_budget + 1):

            try:
                response = requests.request(
                    method,
                    url,
                    headers=headers,
                    json=payload,
                    timeout=cls.DEFAULT_TIMEOUT,
                )

            except requests.Timeout as exc:
                last_exception = exc

                logger.warning(
                    "Paystack %s %s timed out "
                    "(attempt %s).",
                    method,
                    path,
                    attempt + 1,
                )

                continue

            except requests.ConnectionError as exc:
                last_exception = exc

                logger.warning(
                    "Paystack %s %s connection error "
                    "(attempt %s).",
                    method,
                    path,
                    attempt + 1,
                )

                continue

            if 500 <= response.status_code < 600:
                last_exception = PaymentProviderError(
                    f"Paystack returned {response.status_code}."
                )

                logger.warning(
                    "Paystack %s %s returned %s "
                    "(attempt %s).",
                    method,
                    path,
                    response.status_code,
                    attempt + 1,
                )

                continue

            return cls._parse_response(response)

        # --------------------------------------------------
        # Retries exhausted.
        # --------------------------------------------------

        if isinstance(last_exception, requests.Timeout):
            raise PaymentProviderTimeout(
                "Paystack request timed out. "
                "The operation outcome may be uncertain."
            ) from last_exception

        if isinstance(last_exception, requests.ConnectionError):
            raise PaymentProviderError(
                "Could not establish a connection to Paystack. "
                "The operation outcome may be uncertain."
            ) from last_exception

        raise PaymentProviderError(
            "Paystack request failed after retries."
        ) from last_exception

    # ==================================================

    @staticmethod
    def _build_headers():
        secret = getattr(
            settings,
            "PAYSTACK_SECRET_KEY",
            "",
        )

        if not secret:
            raise PaymentProviderError(
                "PAYSTACK_SECRET_KEY is not configured."
            )

        return {
            "Authorization": f"Bearer {secret}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    # ==================================================

    @staticmethod
    def _parse_response(response):
        """
        Parse a Paystack response into a dictionary.

        Returns the complete response body so callers
        can access status, message, and data.
        """

        try:
            body = response.json()

        except ValueError as exc:
            raise PaymentProviderError(
                f"Paystack returned non-JSON "
                f"(status={response.status_code})."
            ) from exc

        if not isinstance(body, dict):
            raise PaymentProviderError(
                "Paystack returned an unexpected response format."
            )

        if response.status_code >= 400:
            message = body.get("message") or (
                f"Paystack error {response.status_code}."
            )

            raise PaymentProviderError(message)

        if not body.get("status"):
            raise PaymentProviderError(
                body.get("message")
                or "Paystack reported failure."
            )

        return body


    def resolve_bank_account(self, account_number: str, bank_code: str) -> dict:
        """
        Resolve a Nigerian bank account through Paystack.

        Returns Paystack's response containing the verified account name
        and account number.
        """
        account_number = str(account_number).strip()
        bank_code = str(bank_code).strip()

        if not account_number.isdigit():
            raise ValueError("Account number must contain digits only.")

        if not bank_code:
            raise ValueError("Bank code is required.")

        query = urlencode({
            "account_number": account_number,
            "bank_code": bank_code,
        })

        return self._request(
            "GET",
            f"/bank/resolve?{query}",
            retries=0,
        )