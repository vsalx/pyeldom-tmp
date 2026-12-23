"""Native antifreeze configuration for legacy IoT convectors."""

import aiohttp

from .constants import BASE_URL
from .crc import crc32
from .crypto import parse_reply


class ConvectorAntifreezeClient:
    """Use the same commands and fields as ELDOM Android 3.3.3."""

    def __init__(self, session, token_provider):
        self.session = session
        self.token_provider = token_provider

    async def _request(self, device, command, enabled=None):
        payload = {"ID": device.pairTok, "Req": command}
        if enabled is not None:
            payload["Enable"] = "1" if enabled else "0"
        payload["CID"] = "1"
        payload["CRC"] = crc32(payload)
        headers = {
            "ionic-idd": device.uuid,
            "Authorization": f"Bearer {await self.token_provider.provide()}",
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0",
        }
        async with self.session.post(
            f"{BASE_URL}/api/direct-req",
            json=payload,
            headers=headers,
            timeout=aiohttp.ClientTimeout(total=30),
        ) as response:
            response.raise_for_status()
            result = parse_reply(await response.json(content_type=None))
        if not isinstance(result, dict) or "Msg" in result:
            raise ValueError("Unexpected antifreeze response")
        if result.get("Reason", "SUCCESS") != "SUCCESS":
            raise ValueError("Device rejected antifreeze request")
        if "Code" in result and str(result["Code"]) != "0":
            raise ValueError("Device rejected antifreeze request")
        return result

    async def get_enabled(self, device):
        """Read the configured protection, not the currently-active status bit."""
        result = await self._request(device, "GetAntifreezeMode")
        enabled = result.get("Enable")
        if enabled not in ("0", "1"):
            raise ValueError("Missing or invalid antifreeze Enable field")
        return enabled == "1"

    async def set_enabled(self, device, enabled):
        """Change only antifreeze protection; do not alter mode or temperature."""
        if not isinstance(enabled, bool):
            raise TypeError("enabled must be a bool")
        result = await self._request(device, "SetAntifreezeMode", enabled)
        # Match the app's acknowledgement check. No optimistic state changes.
        if result.get("Reason") != "SUCCESS":
            raise ValueError("Antifreeze change was not acknowledged")
