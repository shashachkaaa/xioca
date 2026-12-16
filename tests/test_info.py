import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from xml.etree import ElementTree

from xioca.modules import info


class InfoTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.module = info.InformationMod()
        self.owner = SimpleNamespace(id=42, first_name="V & A", last_name="<Grimm>")
        self.module.all_modules = SimpleNamespace(me=self.owner, modules=[self.module])
        self.config = {"language": "ru", "prefixes": [".", "<", "&"]}
        self.module.db = Mock()
        self.module.db.get.side_effect = lambda table, key, default: self.config.get(key, default)

    def test_localized_card(self):
        for lang, labels in self.module.strings.items():
            with self.subTest(lang=lang):
                self.config["language"] = lang
                text = self.module._get_info_text(self.owner, 10, self.config["prefixes"])
                card = ElementTree.fromstring(f"<card>{text}</card>")
                self.assertEqual(card.find("a").text, "V & A <Grimm>")
                self.assertEqual(card.find("a").get("href"), "tg://user?id=42")
                stats = card.find("blockquote")
                self.assertEqual([p.text for p in stats.findall("code")], self.config["prefixes"])
                for key in ("owner", "modules", "prefixes", "uptime"):
                    self.assertIn(labels[key], text)
                self.assertIn(labels["no_prefix"], self.module._get_info_text(self.owner, 10, []))

    def test_uptime(self):
        with patch.object(info, "datetime") as clock:
            for seconds, expected in [(0, "0 с"), (33, "33 с"), (93, "1 м 33 с"), (90061, "1 д 1 ч")]:
                clock.now.return_value = info.__start_time__ + timedelta(seconds=seconds)
                self.assertEqual(self.module._get_uptime_str().replace("\xa0", " "), expected)

    async def test_refresh_matches_initial_card(self):
        self.module.inline_form = AsyncMock()
        self.module.bot = AsyncMock()
        call = SimpleNamespace(data="refresh", from_user=self.owner, inline_message_id="test", answer=AsyncMock())
        with patch.object(info, "datetime") as clock:
            clock.now.return_value = datetime.now()
            await self.module.info_cmd(None, Mock())
            await self.module.refresh_callback_handler(None, call)
        first = self.module.inline_form.call_args.kwargs
        refreshed = self.module.bot.edit_message_text.call_args.kwargs
        self.assertEqual(first["text"], refreshed["text"])
        buttons = refreshed["reply_markup"].inline_keyboard[0]
        self.assertEqual([b.callback_data for b in buttons], ["refresh", "close"])
        self.assertEqual([b.text for b in buttons], [b["text"] for b in first["buttons"][0]])
