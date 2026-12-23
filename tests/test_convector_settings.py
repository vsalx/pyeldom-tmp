"""Protocol regressions for the app's native controls."""
from datetime import time
from unittest.mock import AsyncMock
import unittest
import test_convector_antifreeze as fixtures
from ioteldom.convector_settings import ConvectorSettingsClient


class SettingsTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        fixtures.AntifreezeTests.setUp(self)

    async def test_native_options_and_booleans(self):
        client = ConvectorSettingsClient(self.session, self.client.token_provider)
        for raw, mode in (("0", "off"), ("1", "on"), ("2", "smart")):
            self.reply.json.return_value = {"Mode": raw}
            self.assertEqual(await client.get(self.device, "window"), mode)
            self.reply.json.return_value = {"Reason": "SUCCESS"}
            await client.set(self.device, "window", mode)
            body = self.session.post.call_args.kwargs["json"]
            self.assertEqual(body["Mode"], raw)
            self.assertEqual(body["Req"], "SetOpenWindowMode")
            self.assertEqual(list(body), ["ID", "Req", "Mode", "CID", "CRC"])
        for setting, command in (("child_lock", "ParentControl"), ("sleep", "SleepMode")):
            for raw, value in (("0", False), ("1", True)):
                self.reply.json.return_value = {"Enable": raw}
                self.assertIs(await client.get(self.device, setting), value)
                self.reply.json.return_value = {"Reason": "SUCCESS"}
                await client.set(self.device, setting, value)
                body = self.session.post.call_args.kwargs["json"]
                self.assertEqual(body["Req"], "Set" + command)
                self.assertEqual(body["Enable"], raw)

    async def test_unknown_and_rejected_settings(self):
        client = ConvectorSettingsClient(self.session, self.client.token_provider)
        for setting in ("window", "child_lock", "sleep"):
            for result in ({}, {"Enable": "3", "Mode": "3"}, {"Reason": "DENIED"}):
                self.reply.json.return_value = result
                with self.assertRaises(ValueError):
                    await client.get(self.device, setting)
            self.reply.json.return_value = {}
            with self.assertRaises(ValueError):
                await client.set(self.device, setting, "smart" if setting == "window" else True)

    async def test_temperature_preserves_other_settings(self):
        client = ConvectorSettingsClient(self.session, self.client.token_provider)
        params = dict(AutoTimeSet="0", Rate1="07:00", Rate2="23:00", SystemSettings="2, 1, 0, 0", Lock="1")
        self.reply.json.side_effect = [params, {"Reason": "SUCCESS"}]
        await client.set_temperature(self.device, 19)
        body = self.session.post.call_args.kwargs["json"]
        for key, value in params.items():
            self.assertEqual(body[key], value)
        self.assertEqual(body["TSet"], "19")
        self.reply.json.side_effect = [{}]
        count = self.session.post.call_count
        with self.assertRaises(ValueError):
            await client.set_temperature(self.device, 20)
        self.assertEqual(self.session.post.call_count, count + 1)

    async def test_delayed_start_clock_time_and_inactive_state(self):
        client = ConvectorSettingsClient(self.session, self.client.token_provider)
        self.reply.json.return_value = {"OnTime": "06:30", "Tomorrow": "1"}
        await client.delayed_start(self.device, time(6, 30))
        self.assertEqual(self.session.post.call_args.kwargs["json"]["Time"], "06:30")
        self.reply.json.return_value = {"Operation": "1", "OnTime": "06:30"}
        self.assertEqual(await client.get(self.device, "delayed_start"), time(6, 30))
        self.reply.json.return_value = {"Operation": "16"}
        self.assertIsNone(await client.get(self.device, "delayed_start"))


    async def test_encrypted_getparams_and_setparams_preserve_lock(self):
        from test_ioteldom_replies import envelope
        client = ConvectorSettingsClient(self.session, self.client.token_provider)
        params = dict(AutoTimeSet="0", Rate1="07:00", Rate2="23:00", SystemSettings="2, 1, 0, 0", Lock="1")
        self.reply.json.side_effect = [envelope(params), envelope({"Reason": "SUCCESS"})]
        await client.set_temperature(self.device, 19)
        body = self.session.post.call_args.kwargs["json"]
        self.assertEqual(body["Lock"], "1")
        self.assertEqual(body["TSet"], "19")

    async def test_encrypted_window_setting(self):
        from test_ioteldom_replies import envelope
        client = ConvectorSettingsClient(self.session, self.client.token_provider)
        self.reply.json.return_value = envelope({"Mode": "2"})
        self.assertEqual(await client.get(self.device, "window"), "smart")
