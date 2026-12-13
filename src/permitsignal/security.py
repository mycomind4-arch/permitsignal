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
    try:
        port = parsed.port
    except ValueError as exc:
        raise UnsafeTargetError("URL contains an invalid port") from exc
    if port is not None and port not in {80, 443}:
        raise UnsafeTargetError("Only standard HTTP and HTTPS ports are allowed")
    if (parsed.scheme == "http" and port == 443) or (parsed.scheme == "https" and port == 80):
        raise UnsafeTargetError("URL scheme and port do not match")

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


def validate_redirect_url(current_url: str, target_url: str, allowed_hosts: set[str]) -> str:
    current = urlparse(current_url)
    target = urlparse(urljoin(current_url, target_url))
    hostname = (target.hostname or "").lower().rstrip(".")
    if hostname not in allowed_hosts:
        raise UnsafeTargetError("Redirect left the configured source hosts")
    if current.scheme == "https" and target.scheme != "https":
        raise UnsafeTargetError("HTTPS redirects cannot downgrade to HTTP")
    return validate_public_url(target.geturl())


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

