import ipaddress
import socket
from urllib.parse import urljoin, urlparse


class UnsafeTargetError(ValueError):
    pass


def validate_public_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise UnsafeTargetError("Only HTTP and HTTPS URLs are allowed")
    if not parsed.hostname:
        raise UnsafeTargetError("URL must include a hostname")
    if parsed.username or parsed.password:
        raise UnsafeTargetError("URLs containing credentials are not allowed")
    if parsed.port and parsed.port not in {80, 443}:
        raise UnsafeTargetError("Only standard HTTP and HTTPS ports are allowed")

    hostname = parsed.hostname.lower().rstrip(".")
    if hostname in {"localhost", "localhost.localdomain"} or hostname.endswith(".local"):
        raise UnsafeTargetError("Local network targets are not allowed")

    try:
        addresses = {
            item[4][0]
            for item in socket.getaddrinfo(
                hostname, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM
            )
        }
    except socket.gaierror as exc:
        raise UnsafeTargetError(f"Hostname could not be resolved: {hostname}") from exc

    if not addresses:
        raise UnsafeTargetError(f"Hostname did not resolve: {hostname}")
    for address in addresses:
        if not ipaddress.ip_address(address).is_global:
            raise UnsafeTargetError(f"Non-public network target is not allowed: {address}")
    return url


def allowed_source_hosts(urls: list[str]) -> set[str]:
    hosts = {urlparse(url).hostname for url in urls}
    return {host.lower().rstrip(".") for host in hosts if host}


def validate_discovered_link(base_url: str, link: str, allowed_hosts: set[str]) -> str:
    absolute = urljoin(base_url, link)
    parsed = urlparse(absolute)
    hostname = (parsed.hostname or "").lower().rstrip(".")
    if hostname not in allowed_hosts:
        raise UnsafeTargetError("Discovered link is outside the authorized source hosts")
    return validate_public_url(absolute)

