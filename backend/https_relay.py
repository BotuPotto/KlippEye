"""HTTPS for the dashboard (1.93): an encrypted entrance next to the usual one.

The KlippEye service answers on http://<raspberry>:8085. When HTTPS is switched on, this file also listens on
https://<raspberry>:8443: each connection is decrypted here and handed to the service on 8085, with two headers that
say who is on the other side (X-Forwarded-For) and that the connection was encrypted (X-Forwarded-Proto: https);
the service trusts them only from this relay (waitress' trusted_proxy, 127.0.0.1). Long answers (the camera's
stream) pass through as they are.

The certificate is made on the Raspberry (openssl, an EC P-256 key, 800 days) for its names and addresses: no
authority signed it, so a browser warns the first time and has to be told to trust it. Its SHA-256 fingerprint is
shown in the dashboard, to compare with what the browser shows.
"""

import hashlib
import ipaddress
import os
import select
import socket
import ssl
import subprocess
import threading

MAX_CONNECTIONS = 64
HEAD_LIMIT = 64 * 1024
HANDSHAKE_TIMEOUT_S = 10
IDLE_TIMEOUT_S = 300
CERT_DAYS = 800   # 1.201.11: Apple's devices refuse a server certificate of more than 825 days
CERT_RENEW_DAYS = 60


def local_addresses():
    """The Raspberry's IPv4 addresses (not 127.x), as far as it can tell without extra packages."""
    found = set()
    try:
        out = subprocess.run(["hostname", "-I"], capture_output=True, text=True, timeout=3).stdout
        found |= {word for word in out.split() if "." in word}
    except Exception:
        pass
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect(("10.255.255.255", 1))
        found.add(probe.getsockname()[0])
        probe.close()
    except Exception:
        pass
    out = []
    for address in sorted(found):
        try:
            if ipaddress.ip_address(address).version == 4 and not address.startswith("127."):
                out.append(address)
        except ValueError:
            pass
    return out


def _as_shown(der):
    """A certificate's SHA-256 fingerprint as browsers show it (AB:CD:...)."""
    digest = hashlib.sha256(der).hexdigest().upper()
    return ":".join(digest[i:i + 2] for i in range(0, len(digest), 2))


def fingerprint(cert_path):
    with open(cert_path, "r", encoding="ascii") as handle:
        return _as_shown(ssl.PEM_cert_to_DER_cert(handle.read()))


def served_fingerprint(port=443, timeout=3):
    """1.201.11: the fingerprint of the certificate answering on this Raspberry's `port`; None when nothing does."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname, context.verify_mode = False, ssl.CERT_NONE   # only to see which one it is; nothing is sent
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout) as raw, context.wrap_socket(raw) as tls:
            return _as_shown(tls.getpeercert(binary_form=True))
    except (OSError, ValueError):
        return None


def _ends_within(cert, days):
    return subprocess.run(["openssl", "x509", "-in", cert, "-noout", "-checkend", str(days * 86400)], capture_output=True, timeout=30).returncode != 0


def _loads(cert, key):
    try:
        ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(cert, key)
        return True
    except (OSError, ValueError):   # missing, damaged, or not a pair (ssl.SSLError is an OSError)
        return False


def _still_good(cert, key):
    """1.201.11: certificate and key load together, with more than 60 days left and at most 825 (the ten-year ones of before
    are made again)."""
    if not _loads(cert, key):
        return False
    try:
        return not _ends_within(cert, CERT_RENEW_DAYS) and _ends_within(cert, 825)
    except (OSError, subprocess.SubprocessError):
        return True   # openssl cannot say: the one there is still serves


def ensure_certificate(folder, names=None, addresses=None):
    """(cert, key) in `folder`, made now when missing, damaged or out of its dates (a sound key is kept): self-signed, for the
    Raspberry's names and addresses."""
    os.makedirs(folder, exist_ok=True)
    cert, key = os.path.join(folder, "https-cert.pem"), os.path.join(folder, "https-key.pem")
    have_key = os.path.exists(key)
    if os.path.exists(cert) and have_key and _still_good(cert, key):
        return cert, key
    try:
        host = socket.gethostname() or "klippeye"
        names = names or [host, host + ".local", "localhost"]
        addresses = (addresses if addresses is not None else local_addresses()) + ["127.0.0.1"]
        san = ",".join(["DNS:" + name for name in dict.fromkeys(names)] + ["IP:" + ip for ip in dict.fromkeys(addresses)])
        request = ["openssl", "req", "-x509", "-days", str(CERT_DAYS), "-subj", "/CN=KlippEye " + host, "-addext", "subjectAltName=" + san,
                   "-addext", "extendedKeyUsage=serverAuth", "-out", cert + ".new"]
        made_with = key
        if not have_key or subprocess.run(request + ["-key", key], capture_output=True, timeout=60).returncode != 0:   # none, or a damaged one
            made_with = key + ".new"
            subprocess.run(request + ["-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes", "-keyout", key + ".new"],
                           check=True, capture_output=True, timeout=60)
        # 1.201.22: on a full card openssl returns 0 and leaves empty files: nothing is replaced before the two load together
        if not _loads(cert + ".new", made_with):
            raise OSError("the new certificate or its key was not written whole: is the card full?")
        if made_with != key:
            os.chmod(made_with, 0o600)
            os.replace(made_with, key)
        os.replace(cert + ".new", cert)
    except (OSError, subprocess.SubprocessError) as error:
        # 1.201.22: a full card must not take HTTPS away while the old pair still serves
        try:
            usable = _loads(cert, key) and not _ends_within(cert, 0)
        except (OSError, subprocess.SubprocessError):
            usable = False
        if not usable:
            raise
        print("[HTTPS] a new certificate could not be made (%s): the old one is kept" % error)
    return cert, key


def forward_head(head, client_ip):
    """The request head as it goes to the service: the client's X-Forwarded-* removed and ours added; always one request
    per connection (Connection: close). 1.147.0: only the first head of a connection is rewritten, so a later request
    must never share the connection (the service has no WebSocket, so no upgrade is needed either)."""
    lines = head.split(b"\r\n")
    request_line, headers = lines[0], [line for line in lines[1:] if line]
    kept = [line for line in headers if line.split(b":", 1)[0].strip().lower()
            not in (b"x-forwarded-for", b"x-forwarded-proto", b"x-forwarded-host", b"forwarded", b"connection", b"keep-alive")]
    kept += [b"Connection: close", b"X-Forwarded-For: " + client_ip.encode(), b"X-Forwarded-Proto: https"]
    return b"\r\n".join([request_line] + kept) + b"\r\n\r\n"


class HttpsRelay:
    def __init__(self, port, backend_port, cert, key, log=print):
        self.port, self.backend_port, self.log = port, backend_port, log
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.minimum_version = ssl.TLSVersion.TLSv1_2
        self.context.load_cert_chain(cert, key)
        self.server = None
        self.slots = threading.BoundedSemaphore(MAX_CONNECTIONS)
        self.stopped = False

    def start(self):
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(("0.0.0.0", self.port))
        server.listen(32)
        self.server = server
        threading.Thread(target=self._accept, name="https-relay", daemon=True).start()
        self.log("[HTTPS] the dashboard also on https://<raspberry>:%d" % self.port)

    def stop(self):
        self.stopped = True
        if self.server:
            try:
                self.server.shutdown(socket.SHUT_RDWR)  # wakes the accept() waiting in its thread, so the port is free at once
            except OSError:
                pass
            try:
                self.server.close()
            except OSError:
                pass

    def running(self):
        return self.server is not None and not self.stopped

    def _accept(self):
        while not self.stopped:
            try:
                conn, address = self.server.accept()
            except OSError:
                return
            if not self.slots.acquire(blocking=False):
                conn.close()  # too many at once: the browser tries again
                continue
            threading.Thread(target=self._serve, args=(conn, address[0]), daemon=True).start()

    def _serve(self, raw, client_ip):
        tls = backend = None
        try:
            raw.settimeout(HANDSHAKE_TIMEOUT_S)
            tls = self.context.wrap_socket(raw, server_side=True)
            head = b""
            while b"\r\n\r\n" not in head:
                chunk = tls.recv(16384)
                if not chunk:
                    return
                head += chunk
                if len(head) > HEAD_LIMIT:
                    tls.sendall(b"HTTP/1.1 431 Request Header Fields Too Large\r\nConnection: close\r\nContent-Length: 0\r\n\r\n")
                    return
            head, rest = head.split(b"\r\n\r\n", 1)
            backend = socket.create_connection(("127.0.0.1", self.backend_port), timeout=10)
            backend.sendall(forward_head(head, client_ip) + rest)
            tls.settimeout(None)
            backend.settimeout(None)
            self._pump(tls, backend)
        except (OSError, ssl.SSLError, ValueError):
            pass
        finally:
            for one in (backend, tls or raw):
                if one is not None:
                    try:
                        one.close()
                    except OSError:
                        pass
            self.slots.release()

    def _pump(self, tls, backend):
        """Both ways until one side closes (or nothing moves for five minutes)."""
        while True:
            # data already decrypted inside the TLS layer does not wake select: read it first
            ready = [tls] if tls.pending() else select.select([tls, backend], [], [], IDLE_TIMEOUT_S)[0]
            if not ready:
                return
            for source in ready:
                target = backend if source is tls else tls
                data = source.recv(65536)
                if not data:
                    return
                target.sendall(data)
