USB_NAMES = {
    "0bda:8812": "ALFA AWUS036ACH",
    "0e8d:7612": "COMFAST MT7612U",
}


def friendly_name(device):

    iface = device["interface"]

    if not device.get("usb"):
        if iface == "wlp2s0":
            return "PARROT - INTERNAL"

        return "INTERNAL - " + iface

    usb_id = device.get("usb_id", "").lower()

    return USB_NAMES.get(
        usb_id,
        device.get("product") or iface
    )


def adapter_label(device):

    return (
        friendly_name(device)
        + " | "
        + device["interface"]
    )


def interface_name(label):

    return label.rsplit(" | ", 1)[-1]
