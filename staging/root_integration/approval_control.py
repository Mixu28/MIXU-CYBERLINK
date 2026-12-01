
"""MIXU CYBERLINK - Integrated Approval Control."""

from pathlib import Path

from .operation_lock import operation_lock
from .approval_transaction import transaction
from .security_validator import (
    capture_approval_identity,
    verify_approval_identity
)


def execute_approval(
    iface,
    action,
    config,
    state,
    owner_uid
):

    if action not in ("approve", "revoke"):
        raise ValueError("Invalid approval action")

    with operation_lock(state, owner_uid):

        identity = capture_approval_identity(
            iface, action
        )

        if verify_approval_identity(
            iface, action, identity
        ) is not True:

            raise RuntimeError(
                "Approval identity verification failed"
            )

        return transaction(
            Path(config),
            identity["usb_id"],
            action,
            owner_uid
        )
