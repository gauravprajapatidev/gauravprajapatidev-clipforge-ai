import ipaddress
import socket
from collections.abc import Callable
from urllib.parse import urlsplit, urlunsplit


class UnsafeSourceUrl(ValueError):
    pass


AddressResolver = Callable[[str, int], list[str]]


def _resolve_public_addresses(hostname: str, port: int) -> list[str]:
    return [result[4][0] for result in socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)]


def validate_source_url(url: str, resolver: AddressResolver = _resolve_public_addresses) -> str:
    """Accept HTTPS URLs whose host resolves only to globally routable IP addresses."""
    try:
        parsed = urlsplit(url.strip())
        hostname = parsed.hostname
        port = parsed.port
    except ValueError as error:
        raise UnsafeSourceUrl("Enter a valid HTTPS video URL.") from error

    if (
        parsed.scheme.casefold() != "https"
        or not hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.fragment
        or (port is not None and port != 443)
        or hostname.casefold().endswith((".localhost", ".local", ".internal"))
    ):
        raise UnsafeSourceUrl("Only public HTTPS video URLs on port 443 are supported.")

    try:
        ipaddress.ip_address(hostname)
    except ValueError:
        pass
    else:
        raise UnsafeSourceUrl("Use a video site hostname instead of an IP address.")

    try:
        addresses = resolver(hostname, 443)
    except (OSError, UnicodeError) as error:
        raise UnsafeSourceUrl("The video host could not be resolved.") from error
    if not addresses:
        raise UnsafeSourceUrl("The video host did not resolve to a public address.")
    try:
        parsed_addresses = [ipaddress.ip_address(address) for address in addresses]
    except ValueError as error:
        raise UnsafeSourceUrl("The video host returned an invalid network address.") from error
    if any(not address.is_global for address in parsed_addresses):
        raise UnsafeSourceUrl("The video host must resolve only to public addresses.")

    return urlunsplit(("https", parsed.netloc, parsed.path, parsed.query, ""))
