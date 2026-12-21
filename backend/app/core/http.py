import time

import httpx


class ResponseTooLarge(httpx.HTTPError):
    pass


def send_limited(
    client: httpx.Client,
    method: str,
    url: str,
    *,
    timeout: float,
    max_bytes: int = 64_000,
    **kwargs,
) -> tuple[int, bytes]:
    """Send a request with a limit on total time and size.

    httpx timeouts apply to each read, so a server that drips data could otherwise hang us.
    """
    deadline = time.monotonic() + timeout
    received = bytearray()
    with client.stream(method, url, timeout=timeout, **kwargs) as response:
        for chunk in response.iter_bytes():
            received += chunk
            if time.monotonic() > deadline:
                raise httpx.ReadTimeout("Total time limit exceeded")
            if len(received) > max_bytes:
                raise ResponseTooLarge("Response too large")
        return response.status_code, bytes(received)
