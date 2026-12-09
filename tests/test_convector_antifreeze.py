"""Request/response regression tests from the ELDOM 3.3.3 antifreeze page."""

from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock

from ioteldom.antifreeze import ConvectorAntifreezeClient
from ioteldom.crc import crc32


class AntifreezeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.reply = MagicMock()
        self.reply.json = AsyncMock()
        context = MagicMock()
        context.__aenter__ = AsyncMock(return_value=self.reply)
        context.__aexit__ = AsyncMock(return_value=False)
        self.session = MagicMock()
        self.session.post.return_value = context
        provider = SimpleNamespace(provide=AsyncMock(return_value="test-token"))
        self.client = ConvectorAntifreezeClient(self.session, provider)
        self.device = SimpleNamespace(uuid="test-device", pairTok="test-pair")

    async def test_get_reads_both_states(self):
        for raw, enabled in (("0", False), ("1", True)):
            self.reply.json.return_value = {"Enable": raw}
            self.assertIs(await self.client.get_enabled(self.device), enabled)
        args, kwargs = self.session.post.call_args
        self.assertTrue(args[0].endswith("/api/direct-req"))
        body = kwargs["json"].copy()
        checksum = body.pop("CRC")
        self.assertEqual(body, {"ID": "test-pair", "Req": "GetAntifreezeMode", "CID": "1"})
        self.assertEqual(checksum, crc32(body))
        self.assertEqual(kwargs["headers"]["ionic-idd"], "test-device")
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer test-token")

    async def test_set_changes_only_antifreeze_and_matches_field_order(self):
        self.reply.json.return_value = {"Code": "0", "Reason": "SUCCESS"}
        for enabled, raw in ((True, "1"), (False, "0")):
            await self.client.set_enabled(self.device, enabled)
            body = self.session.post.call_args.kwargs["json"].copy()
            checksum = body.pop("CRC")
            self.assertEqual(list(body), ["ID", "Req", "Enable", "CID"])
            self.assertEqual(body["Enable"], raw)
            self.assertEqual(body["Req"], "SetAntifreezeMode")
            self.assertEqual(checksum, crc32(body))
            self.assertNotIn("TSet", body)
            self.assertNotIn("SystemSettings", body)

    async def test_missing_and_invalid_readbacks_never_become_off(self):
        for result in ({}, {"Enable": "2"}, {"Enable": None}):
            self.reply.json.return_value = result
            with self.subTest(result=result), self.assertRaises(ValueError):
                await self.client.get_enabled(self.device)

    async def test_rejected_commands_raise(self):
        for result in ({"Reason": "NOT ALLOWED", "Enable": "1"},
                       {"Reason": "SUCCESS", "Code": "1"},
                       {}, {"Msg": "encrypted"}, []):
            self.reply.json.return_value = result
            with self.subTest(result=result), self.assertRaises(ValueError):
                await self.client.set_enabled(self.device, True)

    async def test_http_failure_propagates(self):
        self.reply.raise_for_status.side_effect = RuntimeError("test HTTP failure")
        with self.assertRaises(RuntimeError):
            await self.client.get_enabled(self.device)

    async def test_non_boolean_input_is_rejected_without_request(self):
        with self.assertRaises(TypeError):
            await self.client.set_enabled(self.device, "0")
        self.session.post.assert_not_called()


if __name__ == "__main__":
    unittest.main()
