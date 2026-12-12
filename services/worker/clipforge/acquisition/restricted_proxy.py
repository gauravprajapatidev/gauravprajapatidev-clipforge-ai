import ipaddress
import select
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import urlsplit

from clipforge.acquisition.url_safety import AddressResolver, _resolve_public_addresses


class UnsafeProxyDestination(ValueError):
    pass


def resolve_connect_target(
    authority: str, resolver: AddressResolver = _resolve_public_addresses
) -> tuple[str, int]:
    try:
        parsed = urlsplit(f"//{authority}")
        hostname = parsed.hostname
        port = parsed.port
    except ValueError as error:
        raise UnsafeProxyDestination("Invalid proxy destination") from error
    if not hostname or port != 443 or parsed.username is not None or parsed.password is not None:
        raise UnsafeProxyDestination("Only public HTTPS destinations on port 443 are allowed")
    try:
        try:
            addresses = [ipaddress.ip_address(hostname)]
        except ValueError:
            addresses = [ipaddress.ip_address(item) for item in resolver(hostname, port)]
    except (OSError, ValueError) as error:
        raise UnsafeProxyDestination("Proxy destination did not resolve safely") from error
    if not addresses or any(not address.is_global for address in addresses):
        raise UnsafeProxyDestination("Proxy destination must resolve only to public addresses")
    return str(addresses[0]), port


class PublicHttpsProxy:
    def __init__(self, resolver: AddressResolver = _resolve_public_addresses) -> None:
        self.resolver = resolver
        self.server: ThreadingHTTPServer | None = None
        self.thread: Thread | None = None

    def __enter__(self) -> "PublicHttpsProxy":
        resolver = self.resolver

        class ProxyHandler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            rbufsize = 0

            def do_CONNECT(self) -> None:
                try:
                    address, port = resolve_connect_target(self.path, resolver)
                    upstream = socket.create_connection((address, port), timeout=15)
                except (OSError, UnsafeProxyDestination):
                    self.send_error(403, "Destination is not publicly routable")
                    return

                self.send_response_only(200, "Connection Established")
                self.end_headers()
                try:
                    self.connection.settimeout(30)
                    upstream.settimeout(30)
                    while True:
                        readable, _, _ = select.select([self.connection, upstream], [], [], 30)
                        if not readable:
                            break
                        for connection in readable:
                            payload = connection.recv(64 * 1024)
                            if not payload:
                                return
                            destination = (
                                upstream if connection is self.connection else self.connection
                            )
                            destination.sendall(payload)
                except OSError:
                    pass
                finally:
                    upstream.close()

            def do_GET(self) -> None:
                self.send_error(403, "Only HTTPS CONNECT requests are allowed")

            def do_POST(self) -> None:
                self.send_error(403, "Only HTTPS CONNECT requests are allowed")

            def log_message(self, _format: str, *_args: object) -> None:
                return

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), ProxyHandler)
        self.server.daemon_threads = True
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return self

    @property
    def url(self) -> str:
        if self.server is None:
            raise RuntimeError("Proxy has not been started")
        host, port = self.server.server_address
        return f"http://{host}:{port}"

    def __exit__(self, *_args: object) -> None:
        if self.server:
            self.server.shutdown()
            self.server.server_close()
        if self.thread:
            self.thread.join(timeout=2)
