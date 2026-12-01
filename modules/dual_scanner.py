from modules.wifi_scanner import get_networks
from modules.kernel_scanner import get_kernel_networks
from modules.combined_scanner import get_combined_networks


def read_networks(iface, source="AUTO"):

    if source == "COMBINED":
        return get_combined_networks(iface)

    if source not in ("AUTO", "KERNEL", "NM CACHE"):
        raise ValueError("Invalid scanner source")

    warning = ""

    if source in ("AUTO", "KERNEL"):

        try:
            data = get_kernel_networks(iface)

            if data or source == "KERNEL":

                for n in data:
                    n["signal"] = None
                    n["security"] = "N/A"

                return data, "KERNEL CACHE", ""

            warning = "Kernel cache empty"

        except Exception as error:

            if source == "KERNEL":
                raise

            warning = str(error)

    data = get_networks(iface)

    for n in data:
        n["rssi"] = None
        n["age_ms"] = None
        n["source"] = "NM CACHE"

    return data, "NM CACHE", warning
