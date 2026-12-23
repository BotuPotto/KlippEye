"""More printers (1.61): which addresses a KlippEye may look at for another printer's state.

Each printer has its own KlippEye. The dashboard of one shows the others (the switcher in the top bar, the overview)
by asking its own KlippEye service, which asks the other one (/api/printers/self): no browser rule stands in the way
(a page may not read another address), and only addresses of the home network are reached, never the internet.
"""
import ipaddress
import math
import re
import socket

KLIPPEYE_PORT = 8085
_HOST = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?(:\d{1,5})?$")
_SHARED = ipaddress.ip_network("100.64.0.0/10")  # ZeroTier / Tailscale ranges (carrier-grade NAT)


def clean_host(value):
    """'192.168.1.50' or 'voron.local:8085' (no scheme, no path), or None."""
    if not isinstance(value, str):
        return None
    text = re.sub(r"^https?://", "", value.strip(), flags=re.I).split("/")[0]
    if not _HOST.match(text):
        return None
    port = re.search(r":(\d+)$", text)
    if port and not 0 < int(port.group(1)) <= 65535:
        return None
    return text


def home_address(address):
    """True for an address of the home network (private, the Raspberry itself, link-local, ZeroTier / Tailscale)."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    return ip.is_private or ip.is_loopback or ip.is_link_local or (ip.version == 4 and ip in _SHARED)


def reachable(host, resolve=socket.getaddrinfo):
    """True when every address the host name gives is of the home network (a name pointing outside is refused)."""
    name = re.sub(r":\d+$", "", host)
    try:
        addresses = {info[4][0] for info in resolve(name, None)}
    except (OSError, UnicodeError):
        return False
    return bool(addresses) and all(home_address(a) for a in addresses)


def base_url(host):
    """http://host:8085 (the port KlippEye always uses, unless the host gives its own)."""
    return "http://" + host + ("" if re.search(r":\d+$", host) else ":%d" % KLIPPEYE_PORT)


def print_fraction(virtual_sdcard, metadata, shown=None):
    """How much of the print is done, 0-1 (1.201.5, Moonraker's own formula): the file position between the first and the
    last byte of G-code, so the slicer's header and pictures do not count. Without those bytes: Klipper's own progress.
    `shown`: display_status.progress, only for when virtual_sdcard gives nothing.
    Written twice: printFraction in frontend/src/app/45-print-progress.js."""
    sd, meta = virtual_sdcard or {}, metadata or {}
    start, end, position = meta.get("gcode_start_byte"), meta.get("gcode_end_byte"), sd.get("file_position")
    if not sd.get("progress") and shown:
        value = shown
    elif all(isinstance(v, (int, float)) for v in (start, end, position)) and end > start:
        value = (position - start) / (end - start)
    else:
        value = sd.get("progress") or 0
    return max(0.0, min(1.0, float(value)))


def remaining_seconds(print_duration, fraction, filament_used, metadata):
    """The seconds left (1.201.9), one figure for the page, the notifications and MQTT: the average of the estimates
    that apply (file progress, filament, slicer), else the plain division; None when nothing says. The slicer's counts
    less as the print goes on: near the end it keeps all the slicer's error, the other two go to zero with the print.
    Written twice: estimateRemainingSeconds in frontend/src/app/45-print-progress.js."""
    meta = metadata or {}
    duration, fraction, used = print_duration or 0, fraction or 0, filament_used or 0
    if fraction >= 1:  # 1.201.14: the file is read (the end macro runs): nothing says how long is left
        return None
    total, estimated = meta.get("filament_total"), meta.get("estimated_time")

    def usable(value):
        return value > 0 and math.isfinite(value)

    found = []
    if fraction > 0.02 and duration > 30:
        found.append((duration / fraction * (1 - fraction), 1))
    if total and used > 0 and total > used:
        found.append((duration / used * (total - used), 1))
    if estimated:
        found.append((estimated - duration, max(0.01, 1 - fraction)))  # never 0: alone, it is the slicer's own figure
    found = [(value, weight) for value, weight in found if usable(value)]
    if found:
        return sum(value * weight for value, weight in found) / sum(weight for _, weight in found)
    if fraction > 0 and duration > 0 and usable(duration / fraction * (1 - fraction)):
        return duration / fraction * (1 - fraction)
    return None


def summary(status, settings, release):
    """What another dashboard shows of this printer: name, logo, state, progress, file, temperatures."""
    stats = status.get("print_stats") or {}
    printer = (settings or {}).get("printer") or {}

    def temps(name):
        heater = status.get(name) or {}
        if "temperature" not in heater:
            return None
        return [round(float(heater.get("temperature") or 0), 1), round(float(heater.get("target") or 0), 1)]

    return {
        "ok": True,
        "name": str(printer.get("name") or ""),
        "brand": str(printer.get("brand") or "klippeye"),
        "release": release,
        "state": str(stats.get("state") or "standby"),
        "filename": str(stats.get("filename") or ""),
        "progress": print_fraction(status.get("virtual_sdcard"), status.get("metadata"), (status.get("display_status") or {}).get("progress")),
        "duration": float(stats.get("print_duration") or 0),
        "extruder": temps("extruder"),
        "bed": temps("heater_bed"),
    }
