#!/usr/bin/env python3
"""KlippEye at the Raspberry's own address (1.94): http://<raspberry> (and https://<raspberry>), without a port.

The Raspberry's web server (nginx) answers on port 80, the one a browser uses when no port is written; the other
interface installed with Klipper usually sits there. `main` puts KlippEye there instead:

- the sites that listened on port 80 (and 443) move to the next free port from 81 (and 8444): they keep working
  there, untouched otherwise; a copy of each file is kept first in <nginx>/klippeye-backup;
- a site "klippeye" listens on 80 (and, with --https, on 443 with KlippEye's certificate) and hands everything to the
  KlippEye service (127.0.0.1:8085), except what goes straight to Moonraker (its WebSocket, the uploads of files, the
  slicers' upload through Moonraker's compatible API), the camera and the pages plugins add (a panel under /server/…), whose
  locations are copied from the site that had port 80;
- the dashboard's cookie (klippeye_session) is taken out of what goes to Moonraker and the cameras, and Moonraker is told
  nothing about who came in: KlippEye has already decided (1.201.11);
- nginx checks the new configuration (nginx -t) before reloading; on an error everything goes back as it was.

`restore` puts the old `listen` lines back and removes the site. `status` says what is in place (JSON).
Run as root (sudo): scripts/install.sh, the `klippeye web` command and the dashboard (sudo -n) call it.
"""

import json
import os
import re
import shutil
import subprocess
import sys

NGINX = os.environ.get("KLIPPEYE_NGINX_DIR", "/etc/nginx")
TEST = os.environ.get("KLIPPEYE_NGINX_TEST", "nginx -t")
RELOAD = os.environ.get("KLIPPEYE_NGINX_RELOAD", "systemctl reload-or-restart nginx")   # 1.201.11: also starts one a bad certificate left down
SITE = "klippeye"
MARK = "# KlippEye (scripts/web_front.py):"
BACKEND = "127.0.0.1:8085"
MOONRAKER = "127.0.0.1:7125"
LISTEN_RE = re.compile(r"^(\s*listen\s+)((?:\[::\]:|[\d.]+:)?)(\d+)(\b[^;]*;)", re.MULTILINE)
IF_INET6 = "/proc/net/if_inet6"   # 1.201.11: empty or missing: the kernel has no IPv6, and nginx refuses a [::] line
# 1.201.11: the Cookie header without the dashboard's own (access.COOKIE_NAME); the cookies of other pages stay as they are
# shortcut: one klippeye_session is taken out (KlippEye sets one, path /); chain a second map if a browser ever sends two
COOKIE_MAP = r"""map $http_cookie $klippeye_cookie {
    default $http_cookie;
    "~^klippeye_session=[^;]*(?:;\s*|$)(?<klippeye_rest>.*)$" $klippeye_rest;
    "~^(?<klippeye_head>.*?);\s*klippeye_session=[^;]*(?<klippeye_tail>.*)$" $klippeye_head$klippeye_tail;
}"""
# what goes to Moonraker or a camera never carries the owner's cookie or the Raspberry's internal token
CLEAN = ('proxy_set_header X-KlippEye-Token "";', "proxy_set_header Cookie $klippeye_cookie;")


def paths():
    available, enabled = os.path.join(NGINX, "sites-available"), os.path.join(NGINX, "sites-enabled")
    if os.path.isdir(enabled):
        return os.path.join(available, SITE), os.path.join(enabled, SITE)
    return os.path.join(NGINX, "conf.d", SITE + ".conf"), None


def backup_dir():
    return os.path.join(NGINX, "klippeye-backup")


def enabled_files():
    """The files nginx reads for its sites (sites-enabled resolved, conf.d/*.conf), without ours."""
    out = []
    for folder in (os.path.join(NGINX, "sites-enabled"), os.path.join(NGINX, "conf.d")):
        if not os.path.isdir(folder):
            continue
        for name in sorted(os.listdir(folder)):
            if name in (SITE, SITE + ".conf") or (folder.endswith("conf.d") and not name.endswith(".conf")):
                continue
            full = os.path.realpath(os.path.join(folder, name))
            if os.path.isfile(full) and full not in out:
                out.append(full)
    return out


def read(path):
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        return handle.read()


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".klippeye-new", "w", encoding="utf-8") as handle:
        handle.write(text)
    os.replace(path + ".klippeye-new", path)


def ports_in(text):
    return {int(match.group(3)) for match in LISTEN_RE.finditer(text)}


# 1.175.1: what KlippEye's own site does itself; any other location of the previous page is copied (plugins' pages)
OURS = {"/", "/index.html", "/websocket", "/_klippeye_auth", "/server/files/upload", "/api/files/"}
LOCATION_RE = re.compile(r"^[ \t]*location\s+([^{]*?)\s*\{", re.MULTILINE)
SOURCE_RE = re.compile(r"^\s*(alias|root|proxy_pass|return)\s", re.MULTILINE)
INCLUDES_RE = re.compile(r"(?:^[ \t]*(?:#[^\n]*|include\s+[^;\n]+;)[ \t]*\n)+", re.MULTILINE)


def _block_end(text, brace):
    depth = 0
    for index in range(brace, len(text)):
        if text[index] == "{":
            depth += 1
        elif text[index] == "}":
            depth -= 1
            if depth == 0:
                return index + 1
    return None


def _to_moonraker(modifier, path):
    """The old page's way to Moonraker: copied, it would take port 80's requests past KlippEye, and a GET there commands."""
    if modifier in ("~", "~*"):
        try:
            found = re.search(path.strip("\"'"), "/printer/emergency_stop", re.IGNORECASE if modifier == "~*" else 0)
        except re.error:   # nginx's own syntax that Python does not read
            found = None
        return bool(found) or ("printer" in path and "api" in path)
    return path.startswith("/printer/") or path.rstrip("/") in ("/printer", "/server", "/machine", "/access", "/api")


def kept_locations(text):
    """What a site serves besides the page and Moonraker, as it is: the camera and the pages plugins add (their
    `location` blocks, and `include` lines with the comments around them, 1.175.1). A location without its own source
    (alias, root, proxy_pass, return), like a cache rule or the page's try_files, belongs to the old page: left out."""
    blocks, spans, end = [], [], 0
    for match in LOCATION_RE.finditer(text):
        if match.start() < end:  # inside a block already looked at
            continue
        close = _block_end(text, match.end() - 1)
        if close is None:
            break
        spans.append((match.start(), close))
        end = close
        args = match.group(1).split() or [""]
        path, body = args[-1].strip("\"'"), text[match.end():close]   # nginx reads «"/printer"» as /printer
        if path in OURS or _to_moonraker(args[0], path) or not SOURCE_RE.search(body):
            continue
        blocks.append(text[match.start():close].rstrip())
    for match in INCLUDES_RE.finditer(text):
        if "include" in match.group(0) and not any(a <= match.start() < b for a, b in spans):
            blocks.append(match.group(0).rstrip())
    return blocks


def merged(*sites):
    """The kept blocks of several sites, the first of each location (or include) only."""
    out, seen = [], set()
    for text in sites:
        for block in kept_locations(text):
            key = " ".join(block.split("{", 1)[0].split()).replace('"', "").replace("'", "") if block.lstrip().startswith("location") else " ".join(re.findall(r"include\s+[^;]+;", block))
            if key not in seen:
                seen.add(key)
                out.append(block)
    return out


def has_ipv6():
    try:
        return bool(read(IF_INET6).strip())
    except OSError:
        return False


def _cleaned(block):
    """A copied location with the lines of CLEAN, once; its own `Cookie $http_cookie` goes."""
    if not (LOCATION_RE.match(block) and "proxy_pass" in block):
        return block
    own = r"proxy_set_header\s+Cookie\s+([\"']?)\$http_cookie\1\s*;"
    block = re.sub(r"\n[ \t]*" + own + r"[ \t]*(?=\n)", "", block)   # on a line of its own: the line goes
    block = re.sub(own, "", block)
    missing = [line for line, name in zip(CLEAN, ("X-KlippEye-Token", "Cookie $klippeye_cookie")) if name not in block]
    if "Cookie $klippeye_cookie" not in block and re.search(r"proxy_set_header\s+Cookie\s", block):
        missing = [line for line in missing if "Cookie" not in line]   # a cookie of the plugin's own: not the browser's
    if not missing:
        return block
    after = re.search(r'proxy_set_header X-KlippEye-Token "";', block) or re.search(r"location\s[^{]*\{", block)
    return block[:after.end()] + "".join("\n        " + line for line in missing) + block[after.end():]


def site_text(cameras, https=None):
    """Our site. https: (cert, key) or None."""
    tls, ipv6 = "", has_ipv6()
    if https:
        tls = ("    listen 443 ssl default_server;\n" + ("    listen [::]:443 ssl default_server;\n" if ipv6 else "") +
               "    ssl_certificate %s;\n    ssl_certificate_key %s;\n    ssl_protocols TLSv1.2 TLSv1.3;\n"
               "    ssl_session_cache shared:klippeye:1m;\n    ssl_session_timeout 1d;\n") % https
    # 1.147.0: the camera is behind the password too; 1.198.12: the check is once at server level, so it covers every
    # copied block (a plugin's page, an include) without a line of its own
    if not any(LOCATION_RE.match(block) and "/webcam" in block.split("{", 1)[0] for block in cameras):
        cameras = ["    location /webcam/ {\n        proxy_pass http://127.0.0.1:8080/;\n    }"] + cameras
    # 1.198.22, 1.201.11: a block's own proxy_set_header hides the server-level ones, so every copied location clears the
    # token and the cookie itself; the server-level lines cover the locations of an `include` file, which has none
    # shortcut: an `include` file's location with its own proxy_set_header lines is not ours to edit
    cameras = [_cleaned(block) for block in cameras]
    camera = "\n\n".join(cameras)
    # 1.133.1: these go past the KlippEye service, so nginx asks it first (password, guests look only, other sites)
    # 1.201.11: empty X-Forwarded-* also drop what the client sent: Moonraker would check that address against its
    # trusted_clients, and a phone on the VPN is not in them although KlippEye has let it in
    # 1.203.1: no Origin, and no Host line (nginx then sends Moonraker's own address): Moonraker refuses the rest
    to_moonraker = ("        proxy_pass http://%s;\n        proxy_http_version 1.1;\n"
                    '        proxy_set_header Origin "";\n        proxy_set_header Sec-Fetch-Site "";\n'
                    '        proxy_set_header X-Real-IP "";\n        proxy_set_header X-Forwarded-For "";\n'
                    '        proxy_set_header X-Forwarded-Proto "";\n'
                    "        proxy_set_header Cookie $klippeye_cookie;\n") % MOONRAKER
    return """%s KlippEye at the Raspberry's own address. `klippeye web restore` puts back what was here.
map $http_upgrade $klippeye_upgrade {
    default upgrade;
    '' close;
}

%s

server {
    listen 80 default_server;
%s%s    server_name _;
    client_max_body_size 0;
    auth_request /_klippeye_auth;
    proxy_set_header X-KlippEye-Token "";
    proxy_set_header Cookie $klippeye_cookie;

    # the KlippEye service says whether the request may go on to Moonraker (204) or not (401 / 403)
    location = /_klippeye_auth {
        internal;
        auth_request off;
        proxy_pass http://%s/api/auth/check;
        proxy_pass_request_body off;
        proxy_set_header Content-Length "";
        proxy_set_header Host $http_host;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Original-Method $request_method;
        proxy_set_header X-Original-URI $request_uri;
    }

    # Moonraker's WebSocket (the console and the notifications, live)
    location /websocket {
%s        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $klippeye_upgrade;
        proxy_read_timeout 86400;
    }

    # the uploads of print files (dashboard and slicers) straight to Moonraker, without holding them in memory
    location = /server/files/upload {
%s        proxy_request_buffering off;
        proxy_read_timeout 600;
    }
    location /api/files/ {
%s        proxy_request_buffering off;
        proxy_read_timeout 600;
    }

    # the camera and the plugins' pages, as the previous page had them
%s

    # everything else: the KlippEye service (the dashboard, its API, Moonraker's API through it)
    location / {
        auth_request off;  # KlippEye checks its own requests (and serves the login page, the APK and /api/auth/*)
        proxy_pass http://%s;
        proxy_http_version 1.1;
        proxy_set_header Host $http_host;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $klippeye_upgrade;
        proxy_buffering off;
        proxy_read_timeout 600;
    }
}
""" % (MARK, COOKIE_MAP, "    listen [::]:80 default_server;\n" if ipv6 else "", tls, BACKEND, to_moonraker, to_moonraker, to_moonraker, camera, BACKEND)


def run(command):
    result = subprocess.run(command, shell=True, capture_output=True, text=True)
    return result.returncode == 0, (result.stderr or result.stdout).strip()


def status():
    available, enabled = paths()
    ours = os.path.exists(available) and MARK in read(available)
    moved = sorted(name for name in os.listdir(backup_dir()) if not name.endswith(".path")) if os.path.isdir(backup_dir()) else []
    others = {}
    for path in enabled_files():
        text = read(path)
        others[os.path.basename(path)] = sorted(ports_in(text))
    return {"nginx": os.path.isdir(NGINX), "main": bool(ours and (enabled is None or os.path.lexists(enabled))),
            "https": bool(ours and "listen 443 ssl" in read(available)), "moved": moved, "sites": others}


PANEL_PATHS = ("/server/phase-correction/", "/phase-correction/")  # the newer address first


def plugin_pages():
    """1.176.0: where the plugins' pages are served, read from the nginx sites (no root needed): KlippEye's own site first,
    then the previous page (moved to another port). Phase correction: its `location`; Wobblescope: an `include` of a
    file named after it. [{"id", "path", "port"}], [] without nginx. 1.187.0: the panel also has "dir", the folder its `alias` names (KlippEye serves it itself)."""
    available = paths()[0]
    sites = ([available] if os.path.exists(available) and MARK in read(available) else []) + enabled_files()
    found = {}
    for path in sites:
        try:
            text = read(path)
        except OSError:
            continue
        ports = sorted(ports_in(text))
        if not ports:
            continue
        blocks = kept_locations(text)
        located = {m.group(1).split()[-1] for b in blocks for m in [LOCATION_RE.match(b)] if m}
        if "phase_correction" not in found:
            for panel in PANEL_PATHS:
                if panel in located:
                    block = next(b for b in blocks if LOCATION_RE.match(b) and LOCATION_RE.match(b).group(1).split()[-1] == panel)
                    alias = re.search(r"\balias\s+[\"']?([^;\s\"']+)[\"']?\s*;", block)
                    found["phase_correction"] = {"id": "phase_correction", "path": panel, "port": ports[0], "dir": alias.group(1) if alias else ""}
                    break
        # shortcut: the path is assumed from the include's name, not read from the included file; read it if an install serves another path.
        if "wobblescope" not in found and any(re.search(r"include\s+[^;]*wobblescope[^;]*;", b) for b in blocks):
            found["wobblescope"] = {"id": "wobblescope", "path": "/wobblescope/", "port": ports[0]}
    return list(found.values())


def move_ports(path, text, from_port, used, start):
    """`text` with its listen lines on `from_port` moved to a free port from `start`; (text, new port or None)."""
    if from_port not in ports_in(text):
        return text, None
    port = start
    while port in used:
        port += 1
    used.add(port)

    def replace(match):
        if int(match.group(3)) != from_port:
            return match.group(0)
        return match.group(1) + match.group(2) + str(port) + match.group(4)
    return LISTEN_RE.sub(replace, text), port


def main(https=None):
    """Puts KlippEye on port 80 (and 443 with https=(cert, key)). Returns (ok, message)."""
    if not os.path.isdir(NGINX):
        return False, "nginx is not installed"
    os.makedirs(backup_dir(), exist_ok=True)
    files = enabled_files()
    used = set()
    for path in files:
        used |= ports_in(read(path))
    used |= {80, 443, 8085, 7125}
    changed, report = [], []
    available, enabled = paths()
    # 1.201.11: what was here before this run, for a «main» run again on KlippEye's own site
    ours = read(available) if os.path.exists(available) and MARK in read(available) else None
    linked, previous, copied = bool(enabled) and os.path.lexists(enabled), {}, []
    # 1.175.1: our own site (a plugin may have added to it), then the page that had port 80, even when it moved before:
    # a plugin installed later adds its page to that site file (shortcut: a block stays after its plugin is removed
    # until `klippeye web restore`)
    sites = [ours] if ours else []
    folder = backup_dir()
    moved = {read(os.path.join(folder, name)).strip() for name in os.listdir(folder) if name.endswith(".path")}
    for path in files:
        text = read(path)
        if 80 in ports_in(text) or path in moved:
            sites.append(text)
        new = text
        done = []
        for port, start in ((80, 81), (443, 8444)) if https else ((80, 81),):
            new, to = move_ports(path, new, port, used, start)
            if to:
                done.append("%d→%d" % (port, to))
        if new != text:
            saved = os.path.join(backup_dir(), os.path.basename(path))
            if not os.path.exists(saved):
                shutil.copy2(path, saved)
                with open(saved + ".path", "w", encoding="utf-8") as handle:
                    handle.write(path)
                copied += [saved, saved + ".path"]
            previous[path] = text
            write(path, new)
            changed.append(path)
            report.append("%s: %s" % (os.path.basename(path), ", ".join(done)))
    write(available, site_text(merged(*sites), https))
    if enabled and not os.path.lexists(enabled):
        os.symlink(available, enabled)
    def undo():
        for path, text in previous.items():
            write(path, text)
        for path in copied:
            os.remove(path)
        write(available, ours)
        if enabled and not linked and os.path.lexists(enabled):
            os.remove(enabled)

    ok, message = run(TEST)
    if not ok:
        undo() if ours else restore(reload=False)
        return False, "nginx refused the new configuration, everything was put back: " + message[-400:]
    ok, message = run(RELOAD)
    if not ok:  # the files on disk would otherwise disagree with what nginx serves: put the previous ones back
        if ours:
            undo()
            run(RELOAD)
        else:
            restore()
        return False, "nginx did not reload, everything was put back: " + message[-300:]
    return True, "KlippEye is at the Raspberry's own address" + ("; moved: " + "; ".join(report) if report else "")


def put_listens_back(kept, target):
    """1.201.11: only the `listen` lines of the kept copy go back into the present file, so what a plugin added to the
    moved page since stays. The file is gone, or has another number of them: the kept copy as it was."""
    was = list(LISTEN_RE.finditer(read(kept)))
    now = read(target) if os.path.exists(target) else None
    if now is None or len(LISTEN_RE.findall(now)) != len(was):
        shutil.copy2(kept, target)
        return
    old = iter(was)
    write(target, LISTEN_RE.sub(lambda match: match.group(1) + "".join(next(old).group(2, 3, 4)), now))


def restore(reload=True):
    available, enabled = paths()
    for one in (enabled, available):
        if one and os.path.lexists(one) and (os.path.islink(one) or MARK in read(one)):
            os.remove(one)
    folder = backup_dir()
    if os.path.isdir(folder):
        for name in os.listdir(folder):
            if name.endswith(".path"):
                continue
            target_file = os.path.join(folder, name + ".path")
            target = read(target_file).strip() if os.path.exists(target_file) else None
            if target:
                put_listens_back(os.path.join(folder, name), target)
        shutil.rmtree(folder, ignore_errors=True)
    if reload:
        ok, message = run(TEST)
        if not ok:
            return False, "nginx refuses the restored configuration: " + message[-400:]
        ok, message = run(RELOAD)
        if not ok:
            return False, "nginx did not reload: " + message[-300:]
    return True, "the previous page is back at the Raspberry's own address"


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else "status"
    if command == "status":
        print(json.dumps(status()))
        sys.exit(0)
    if command == "pages":
        print(json.dumps(plugin_pages()))
        sys.exit(0)
    if command == "main":
        https = None
        if "--https" in sys.argv:
            index = sys.argv.index("--https")
            https = (sys.argv[index + 1], sys.argv[index + 2])
        done, text = main(https)
    elif command == "restore":
        done, text = restore()
    else:
        print("usage: web_front.py status | pages | main [--https CERT KEY] | restore")
        sys.exit(2)
    print(text)
    sys.exit(0 if done else 1)
