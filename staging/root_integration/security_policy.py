"""MIXU CYBERLINK - Central Security Policy."""

from .approval_guard import normalize_usb_id


def evaluate_policy(identity, approved, protected):

    if identity is None:
        return False, "hardware_unverified"

    if not isinstance(identity, dict):
        return False, "hardware_unverified"

    iface = identity.get("interface")

    if not isinstance(iface, str) or not iface:
        return False, "hardware_unverified"

    try:

        usb_id = normalize_usb_id(
            identity.get("usb_id")
        )

    except ValueError:

        return False, "invalid_hardware"

    if approved is None:
        return False, "approval_state_unknown"

    if usb_id not in approved:
        return False, "approval_required"

    if protected is None:
        return False, "network_state_unknown"

    if iface in protected:
        return False, "active_network"

    return True, "available"


def evaluate_approval_policy(
    identity,
    approved,
    protected,
    classification,
    action
):

    if action not in ("approve", "revoke"):
        return False, "invalid_action"

    if not isinstance(identity, dict):
        return False, "hardware_unverified"

    iface = identity.get("interface")

    if not isinstance(iface, str) or not iface:
        return False, "hardware_unverified"

    try:
        usb_id = normalize_usb_id(
            identity.get("usb_id")
        )
    except ValueError:
        return False, "invalid_hardware"

    if classification != "managed_candidate":
        return False, "interface_unverified"

    if protected is None:
        return False, "network_state_unknown"

    if iface in protected:
        return False, "active_network"

    if approved is None:
        return False, "approval_state_unknown"

    if action == "approve" and usb_id in approved:
        return False, "already_approved"

    if action == "revoke" and usb_id not in approved:
        return False, "not_approved"

    return True, "approval_candidate"


def evaluate_model_scope(usb_id, inventory, protected):

    try:
        usb_id = normalize_usb_id(usb_id)
    except ValueError:
        return False, "invalid_hardware"

    if not isinstance(inventory, dict):
        return False, "hardware_state_unknown"

    if not isinstance(protected, set):
        return False, "network_state_unknown"

    matching = []

    for iface, identity in inventory.items():

        if not isinstance(identity, dict):
            return False, "hardware_state_unknown"

        if identity.get("interface") != iface:
            return False, "hardware_state_unknown"

        try:
            current_id = normalize_usb_id(
                identity.get("usb_id")
            )
        except ValueError:
            return False, "hardware_state_unknown"

        if current_id != usb_id:
            continue

        matching.append(iface)

        if iface in protected:
            return False, "active_model_interface"

    if not matching:
        return False, "hardware_not_found"

    return True, "model_scope_candidate"
