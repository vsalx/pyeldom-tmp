"""Native convector controls matching ELDOM Android 3.3.3."""

from datetime import time
import aiohttp
from .constants import BASE_URL
from .crc import crc32
from .crypto import parse_reply


class ConvectorSettingsClient:
    def __init__(self, session, token_provider):
        self.session = session
        self.token_provider = token_provider

    async def request(self, device, command, **fields):
        payload = {"ID": device.pairTok, "Req": command, **fields, "CID": "1"}
        payload["CRC"] = crc32(payload)
        async with self.session.post(
            f"{BASE_URL}/api/direct-req", json=payload,
            headers={"ionic-idd": device.uuid,
                     "Authorization": f"Bearer {await self.token_provider.provide()}",
                     "Content-Type": "application/json", "User-Agent": "Mozilla/5.0"},
            timeout=aiohttp.ClientTimeout(total=30),
        ) as response:
            response.raise_for_status()
            result = parse_reply(await response.json(content_type=None))
        if (not isinstance(result, dict) or "Msg" in result
                or result.get("Reason", "SUCCESS") != "SUCCESS"
                or str(result.get("Code", "0")) != "0"):
            raise ValueError("Convector request rejected")
        return result

    async def get(self, device, setting):
        if setting == "delayed_start":
            result = await self.request(device, "GetStatus")
            if int(result["Operation"]) != 1:
                return None
            return time.fromisoformat(result["OnTime"])
        commands = {"window": ("GetOpenWindowMode", "Mode"),
                    "child_lock": ("GetParentControl", "Enable"),
                    "sleep": ("GetSleepMode", "Enable")}
        command, field = commands[setting]
        value = (await self.request(device, command)).get(field)
        options = {"0": "off", "1": "on", "2": "smart"} if setting == "window" else {"0": False, "1": True}
        if value not in options:
            raise ValueError("Missing or invalid setting")
        return options[value]

    async def set(self, device, setting, value):
        if setting == "window":
            if value not in ("off", "on", "smart"):
                raise ValueError("Invalid window mode")
            result = await self.request(device, "SetOpenWindowMode", Mode={"off": "0", "on": "1", "smart": "2"}[value])
        else:
            if not isinstance(value, bool):
                raise TypeError("Setting must be boolean")
            command = {"child_lock": "SetParentControl", "sleep": "SetSleepMode"}[setting]
            result = await self.request(device, command, Enable="1" if value else "0")
        if result.get("Reason") != "SUCCESS":
            raise ValueError("Setting change not acknowledged")

    async def delayed_start(self, device, value):
        if not isinstance(value, time):
            raise TypeError("Expected a time")
        result = await self.request(device, "DelayedStart", Time=value.strftime("%H:%M"))
        if result.get("OnTime") != value.strftime("%H:%M"):
            raise ValueError("Delayed start not acknowledged")
        return result

    async def set_temperature(self, device, temperature):
        # Preserve every existing parameter, particularly the child lock.
        params = await self.request(device, "GetParams")
        fields = {}
        for name in ("AutoTimeSet", "Rate1", "Rate2", "SystemSettings", "Lock"):
            if name not in params:
                raise ValueError("Missing device parameter")
            fields[name] = params[name]
        result = await self.request(device, "SetParams", TSet=str(temperature), **fields)
        if result.get("Reason") != "SUCCESS":
            raise ValueError("Temperature change not acknowledged")
        return result
