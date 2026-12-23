"""Release 1.61: backend/printers_peek.py (more printers): which addresses the KlippEye service may ask about another
printer, the address it asks, and what it tells another dashboard about this printer. No network."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "backend"))
import printers_peek as pp  # noqa: E402

FAILS = []


def check(name, cond, extra=""):
    if not cond:
        FAILS.append(name)
    print(("  PASS  " if cond else "  FAIL  ") + name + (("   -> " + str(extra)[:300]) if (extra != "" and not cond) else ""), flush=True)


check("a plain address is kept", pp.clean_host("192.168.1.50") == "192.168.1.50")
check("http:// and the path are dropped, the port kept", pp.clean_host(" http://voron.local:8086/x ") == "voron.local:8086")
check("not an address: refused", pp.clean_host("a b") is None and pp.clean_host("x:99999") is None and pp.clean_host("") is None and pp.clean_host(None) is None)
check("the port 8085 is added when none is given", pp.base_url("192.168.1.50") == "http://192.168.1.50:8085" and pp.base_url("h:9000") == "http://h:9000")

for address in ("192.168.1.5", "10.0.0.2", "172.20.1.1", "127.0.0.1", "169.254.3.3", "100.64.1.1", "100.127.255.1", "fd00::1"):
    check("home network: %s" % address, pp.home_address(address))
for address in ("8.8.8.8", "1.1.1.1", "100.128.0.1", "2001:4860::8888", "nonsense"):
    check("not the home network: %s" % address, not pp.home_address(address))


def resolver(*addresses):
    return lambda name, port: [(2, 1, 6, "", (a, 0)) for a in addresses]


def broken(name, port):
    raise OSError("no such name")


check("a name of the home network is reached", pp.reachable("voron.local:8085", resolver("192.168.1.9")))
check("a name pointing outside is refused", not pp.reachable("evil.example", resolver("93.184.216.34")))
check("a name with one address outside is refused", not pp.reachable("both", resolver("192.168.1.9", "93.184.216.34")))
check("a name that does not resolve is refused", not pp.reachable("nowhere.local", broken))

s = pp.summary({"print_stats": {"state": "printing", "filename": "Benchy.gcode", "print_duration": 120.5}, "display_status": {"progress": 0.42},
                "extruder": {"temperature": 215.27, "target": 220}, "heater_bed": {"temperature": 60.04, "target": 60}},
               {"printer": {"name": "Voron", "brand": "voron"}}, "1.61.0")
check("summary: name, logo, state, file, progress, temperatures", s == {"ok": True, "name": "Voron", "brand": "voron", "release": "1.61.0", "state": "printing", "filename": "Benchy.gcode",
                                                                       "progress": 0.42, "duration": 120.5, "extruder": [215.3, 220.0], "bed": [60.0, 60.0]}, s)
s = pp.summary({"virtual_sdcard": {"progress": 1.7}}, None, "1.61.0")
check("summary with little known: standby, the logo of KlippEye, progress from the SD card, at most 1, no temperatures", s["state"] == "standby" and s["brand"] == "klippeye" and s["progress"] == 1.0 and s["extruder"] is None and s["name"] == "", s)

# 1.201.9: the time left, the same cases as estimateRemainingSeconds in tests/ui/print_info_test.py
LEFT = [(600, 0.25, 0, None, 1800), (600, 0.25, 1000, {"filament_total": 3000, "estimated_time": 1800}, 1418), (20, 0.5, 0, None, 20),
        (600, 0.01, 0, {"estimated_time": 900}, 300), (600, 0.25, 4000, {"filament_total": 3000}, 1800), (2000, 0.5, 0, {"estimated_time": 1800}, 2000),
        (0, 0, 0, {"estimated_time": 900}, 900), (600, 0, 0, None, None), (600, 1, 0, None, None), (None, None, None, {}, None),
        (10692, 0.99, 0, {"estimated_time": 14400}, 144),
        (10800, 1, 4200, {"filament_total": 4000, "estimated_time": 14400}, None)]  # 1.201.14: the end macro runs (the purge line beat the slicer's total)  # the slicer said 4 h, the print takes 3: at 99 % under 3 minutes
got = [None if v is None else round(v) for v in (pp.remaining_seconds(*row[:4]) for row in LEFT)]
check("1.201.9: remaining_seconds: the average of the estimates that apply, else the plain division, else nothing", got == [row[4] for row in LEFT], got)

# 1.201.5: the figure every place shows: the slicer's header and pictures are not print
META = {"gcode_start_byte": 1000, "gcode_end_byte": 11000}


def sd(position, progress=0.3):
    return {"file_position": position, "progress": progress}


check("1.201.5: print_fraction counts from the first to the last byte of G-code",
      [pp.print_fraction(sd(p), META) for p in (1000, 6000, 11500, 500)] == [0, 0.5, 1, 0],
      [pp.print_fraction(sd(p), META) for p in (1000, 6000, 11500, 500)])
check("... no first byte, or an end that is not after it, or no metadata: Klipper's own progress",
      [pp.print_fraction(sd(6000), m) for m in ({"gcode_end_byte": 11000}, {"gcode_start_byte": 1000, "gcode_end_byte": 1000}, None)] == [0.3] * 3)
check("... a position that is null: Klipper's own progress", pp.print_fraction(sd(None), META) == 0.3)
check("... virtual_sdcard with nothing to say: the screen's figure, the last resort; a header does not count as nothing",
      pp.print_fraction({}, META, 0.4) == 0.4 and pp.print_fraction({"progress": 0, "file_position": 0}, None, 0.4) == 0.4 and pp.print_fraction(sd(1000, 0.09), META, 0.09) == 0)
s = pp.summary({"display_status": {"progress": 0.09}, "virtual_sdcard": sd(1000, 0.09), "metadata": META}, None, "1.61.0")
check("... the other printer's card shows it too", s["progress"] == 0, s)

print("\n%d failure(s)" % len(FAILS))
sys.exit(1 if FAILS else 0)
