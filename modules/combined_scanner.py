from modules.wifi_scanner import get_networks
from modules.kernel_scanner import get_kernel_networks


def ap_key(network):

    bssid = network.get("bssid")

    if not bssid:
        return None

    return (
        bssid.lower(),
        network["frequency"]
    )


def combine_networks(nm_data, kernel_data):

    combined = {}

    for index, n in enumerate(nm_data):

        key = ap_key(n) or ("NM", index)

        combined[key] = {
            **n,
            "rssi": None,
            "age_ms": None,
            "source": "NM CACHE"
        }

    for index, n in enumerate(kernel_data):

        key = ap_key(n) or ("KERNEL", index)

        if key in combined:

            target = combined[key]

            target["rssi"] = n.get("rssi")
            target["age_ms"] = n.get("age_ms")
            target["source"] = "COMBINED"

            if target["ssid"] == "<HIDDEN>":
                target["ssid"] = n["ssid"]

        else:

            combined[key] = {
                **n,
                "signal": None,
                "security": "N/A",
                "source": "KERNEL CACHE"
            }

    return sorted(
        combined.values(),
        key=lambda n: (
            n.get("rssi") is not None,
            n["rssi"] if n.get("rssi") is not None else -200
        ),
        reverse=True
    )


def get_combined_networks(iface):

    nm_data = []
    kernel_data = []
    errors = []

    try:
        nm_data = get_networks(iface)
    except Exception as error:
        errors.append("NM: " + str(error))

    try:
        kernel_data = get_kernel_networks(iface)
    except Exception as error:
        errors.append("KERNEL: " + str(error))

    if len(errors) == 2:
        raise RuntimeError(" | ".join(errors))

    return (
        combine_networks(nm_data, kernel_data),
        "COMBINED",
        " | ".join(errors)
    )
