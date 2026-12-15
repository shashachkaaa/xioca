"""Offline recovery tests. No Telegram credentials required."""
import asyncio
import os
import sys
import tempfile
import unittest
from unittest.mock import AsyncMock, Mock, patch

from aiogram import Bot, Dispatcher
from aiogram.types import Update

from xioca import supervisor


def event(user=42, chat=42, text="/start", data=None):
    sender = dict(id=user, is_bot=False, first_name="Test")
    message = {"message_id": 1, "date": 123, "chat": {"id": chat, "type": "private"},
               "from": sender, "text": text}
    if data:
        return Update.model_validate({"update_id": 1, "callback_query": {
            "id": "test", "from": sender, "chat_instance": "chat",
            "message": message, "data": data}})
    return Update.model_validate({"update_id": 1, "message": message})


@unittest.skipUnless(os.name == "posix", "Unix sockets")
class SupervisorTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.manager = supervisor.Supervisor()
        self.manager.owner = 42
        self.manager.bot = Mock(spec=Bot, token="123:abc", send_message=AsyncMock())

        self.manager.bot.send_document = AsyncMock()
        from xioca.db import SqliteDatabase
        self.db = SqliteDatabase(":memory:")
        self.addCleanup(self.db.close)
        database = patch.object(supervisor, "db", self.db)
        database.start()
        self.addCleanup(database.stop)
        self.db.set("xioca.loader", "language", "ru")

    async def test_owner_private_only(self):
        manager = self.manager
        with patch("aiogram.types.Message.answer", new_callable=AsyncMock) as reply:
            for user, chat in ((7, 7), (42, -100)):
                await manager.handle(event(user, chat))
                await manager.handle(event(user, chat, data="userbot_start"))
            await manager.handle(event(text="unrelated"))
            reply.assert_not_called()
            self.assertFalse(manager.command.is_set())
            await manager.handle(event())
            mod = manager.offline_module()
            from xioca.modules.botmanager import start_kb
            reply.assert_awaited_once_with(mod.S("welcome_text"), reply_markup=start_kb(mod.S))

    async def test_shared_menu_and_restart(self):
        from xioca.modules.botmanager import control, settings, info_kb, logs_kb, dbsettings
        manager = self.manager
        module = manager.offline_module()
        with patch("aiogram.types.CallbackQuery.answer", new_callable=AsyncMock) as answer, \
                patch("aiogram.types.Message.edit_text", new_callable=AsyncMock) as edit:
            for lang in module.strings:
                self.db.set("xioca.loader", "language", lang)
                for action, keyboard, key in [
                    ("settings", settings, "settings_text"), ("info", info_kb, "info_text"),
                    ("logs", logs_kb, "select_logs"), ("dbsettings", dbsettings, "db_menu_text")
                ]:
                    await manager.handle(event(data="userbot_" + action))
                    self.assertEqual(edit.call_args.kwargs["reply_markup"], keyboard(module.S))
                    self.assertEqual(edit.call_args.args[0], module.S(key, ver=module.version))
            await manager.handle(event(data="userbot_control"))
            self.assertEqual(edit.call_args.kwargs["reply_markup"], control(False, module.S))
            self.assertIn(module.S("status_off"), edit.call_args.kwargs["text"])
            await manager.handle(event(data="userbot_restart"))
            answer.assert_awaited_with(module.S("need_start"))
            self.assertFalse(manager.command.is_set())
            await manager.handle(event(data="userbot_start"))
            self.assertTrue(manager.command.is_set())
            self.assertEqual(self.db.get("xioca.loader", "restart")["msg"], "42:1")

    async def test_offline_logs_and_db(self):
        manager = self.manager
        manager.logs.extend(b"| INFO | hello\n| ERROR | token 123:abc")
        with patch("aiogram.types.CallbackQuery.answer", new_callable=AsyncMock), \
                patch("aiogram.types.Message.edit_text", new_callable=AsyncMock):
            await manager.handle(event(data="userbot_logs_ERROR"))
            doc = manager.bot.send_document.call_args.kwargs["document"]
            self.assertEqual(doc.filename, "xioca_ERROR.txt")
            self.assertEqual(doc.data, b"| ERROR | token [token]")
            await manager.handle(event(data="userbot_sqlquery"))
            await manager.handle(event(text='db.get("xioca.loader", "language")'))
            self.assertIn("ru", manager.bot.send_message.call_args.args[1])
            await manager.handle(event(text="db.close()"))
            self.assertEqual(self.db.get("xioca.loader", "language"), "ru")

    async def test_offline_module_manager_does_not_import_plugins(self):
        from pathlib import Path
        with tempfile.TemporaryDirectory() as root:
            broken = Path(root) / "broken_file.py"
            broken.write_text('raise RuntimeError("must not run")\nclass BrokenMod: pass')
            system = Path(root) / "help.py"
            system.write_text("class HelpMod: pass")
            with patch.object(Path, "glob", return_value=[broken, system]), \
                    patch("aiogram.types.CallbackQuery.answer", new_callable=AsyncMock), \
                    patch("aiogram.types.Message.edit_text", new_callable=AsyncMock) as edit:
                await self.manager.handle(event(data="userbot_modulemanager"))
                buttons = edit.call_args.kwargs["reply_markup"].inline_keyboard
                self.assertEqual(buttons[0][1].callback_data, "userbot_module_broken")
                await self.manager.handle(event(data="userbot_deletemodule_help"))
                self.assertTrue(system.exists())
                await self.manager.handle(event(data="userbot_deletemodule_broken"))
                self.assertFalse(broken.exists())

    async def test_start_matches_running_module_in_every_language(self):
        from xioca.modules.botmanager import BotManagerMod
        from types import SimpleNamespace
        running = BotManagerMod()
        running.db = self.db
        running.all_modules = SimpleNamespace(me=SimpleNamespace(id=42))
        with patch("aiogram.types.Message.answer", new_callable=AsyncMock) as reply:
            for lang in running.strings:
                self.db.set("xioca.loader", "language", lang)
                await running.start_message_handler(Mock(), event().message)
                expected = reply.call_args
                reply.reset_mock()
                await self.manager.handle(event())
                reply.assert_awaited_once_with(*expected.args, **expected.kwargs)

    async def test_worker_disconnect_and_dispatch(self):
        from xioca.bot.core import BotManager
        manager = self.manager
        worker = BotManager.__new__(BotManager)
        worker.bot = Bot("123:abc")
        worker._dp = Dispatcher()
        arrived = asyncio.Event()

        @worker._dp.message()
        async def handler(message):
            if message.text == "hello" and message.bot is worker.bot:
                arrived.set()

        with tempfile.TemporaryDirectory() as root:
            path = root + "/bot.sock"
            server = await asyncio.start_unix_server(manager.connected, path)
            with patch.dict(os.environ, {supervisor.SOCKET: path}):
                self.addAsyncCleanup(worker.bot.session.close)
                self.addCleanup(server.close)
                task = asyncio.create_task(worker.serve())
                try:
                    for _ in range(100):
                        if manager.writer:
                            break
                        await asyncio.sleep(.01)
                    self.assertIsNotNone(manager.writer)
                    await manager.handle(event())
                    manager.bot.send_message.assert_not_called()
                    await manager.handle(event(text="hello"))
                    await asyncio.wait_for(arrived.wait(), 2)
                    manager.writer.close()
                    await asyncio.wait_for(task, 2)
                    await asyncio.sleep(.01)
                    self.assertIsNone(manager.writer)
                finally:
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)

    async def test_crash_limit_and_manual_recovery(self):
        manager = self.manager
        spawn = asyncio.create_subprocess_exec
        started = asyncio.Event()
        attempts = []

        async def launch(*args, **kwargs):
            attempts.append(args)
            if len(attempts) == 5:
                started.set()
            return await spawn(sys.executable, "-c",
                               "import time; time.sleep(60)" if len(attempts) == 5 else "exit(7)",
                               **kwargs)

        with patch.object(supervisor, "DELAYS", (.01, .01, .01)), \
                patch("asyncio.create_subprocess_exec", launch):
            task = asyncio.create_task(manager.supervise("/unused", "INFO"))
            try:
                for _ in range(300):
                    if manager.bot.send_message.await_count == 4:
                        break
                    await asyncio.sleep(.01)
                self.assertEqual(manager.last_exit, 7)
                self.assertEqual(len(attempts), 4)
                self.assertIsNone(manager.worker)
                manager.command.set()
                await asyncio.wait_for(started.wait(), 2)
                self.assertEqual(len(attempts), 5)
            finally:
                manager.shutdown.set()
                manager.command.set()
                await asyncio.wait_for(task, 3)
            self.assertIsNone(manager.worker)

    async def test_safe_and_disabled_modules(self):
        from pathlib import Path
        from xioca import loader

        with tempfile.TemporaryDirectory() as root:
            for name in ("help.py", "extra.py", "broken.py"):
                Path(root, name).write_text("# test")
            config = {"modules": ["https://example.org/bad.py"],
                      "disabled": ["broken.py", "https://example.org/bad.py"]}
            database = Mock()
            database.get.side_effect = lambda table, key, default: config.get(key, default)
            for safe in ("0", "1"):
                manager = loader.ModulesManager(Mock(), database, Mock())
                manager._local_modules_path = root
                manager.send_on_loads = AsyncMock()
                manager.register_instance = Mock()
                if safe == "1":
                    config["disabled"] = []
                with patch.dict(os.environ, XIOCA_SAFE_MODE=safe), \
                        patch.object(loader.bot.BotManager, "load", AsyncMock()), \
                        patch.object(loader.dispatcher.DispatcherManager, "load", AsyncMock()), \
                        patch.object(loader.utils, "run_sync", AsyncMock()) as fetch:
                    await manager.load(Mock())
                    fetch.assert_not_called()
                names = {call.args[0] for call in manager.register_instance.call_args_list}
                expected = {"xioca.modules.help"}
                if safe == "0":
                    expected.add("xioca.modules.extra")
                self.assertEqual(names, expected)

    async def test_polling_with_no_worker(self):
        manager = self.manager
        manager.bot = None
        bot = Mock(token="123:abc")
        received = asyncio.Event()

        async def send(text, **kwargs):
            self.assertIn("reply_markup", kwargs)
            received.set()

        async def get_updates(offset, **kwargs):
            if offset is None:
                return [event()]
            await asyncio.Event().wait()

        bot.send_message = send
        bot.get_updates = AsyncMock(side_effect=get_updates)
        self.db.set("xioca.bot", "owner_id", 42)
        self.db.set("xioca.bot", "token", bot.token)
        with patch("aiogram.types.Message.answer", side_effect=send), patch.object(supervisor, "Bot", return_value=bot):
            poll = asyncio.create_task(manager.poll())
            try:
                await asyncio.wait_for(received.wait(), 2)
                self.assertEqual(bot.get_updates.call_args.kwargs["offset"], 2)
            finally:
                poll.cancel()
                await asyncio.gather(poll, return_exceptions=True)
