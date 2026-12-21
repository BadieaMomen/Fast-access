import ipaddress

from app.db.models import Server, User


def generate_wg_config(user: User, private_key: str, server: Server) -> dict[str, str]:
    """Build the client-side WireGuard config for a provisioned user.

    Returned once to the authorized provisioning caller only; the
    private key passed in here is never persisted or logged.
    """
    endpoint = server.endpoint
    try:
        address = ipaddress.ip_address(endpoint.strip("[]"))
        if isinstance(address, ipaddress.IPv6Address):
            endpoint = f"[{address.compressed}]"
    except ValueError:
        pass

    config = (
        "[Interface]\n"
        f"PrivateKey = {private_key}\n"
        f"Address = {user.ip_address}\n"
        f"DNS = {server.dns}\n"
        "\n"
        "[Peer]\n"
        f"PublicKey = {server.public_key}\n"
        f"Endpoint = {endpoint}:{server.port}\n"
        "AllowedIPs = 0.0.0.0/0\n"
        "PersistentKeepalive = 25\n"
    )

    return {"config": config}
