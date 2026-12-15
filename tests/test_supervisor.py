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


def event(user=42, chat=42, text="/rescue", data=None):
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
        self.manager.bot = Mock(token="123:abc", send_message=AsyncMock())

    async def test_owner_private_only(self):
        manager = self.manager
        for user, chat in ((7, 7), (42, -100)):
            await manager.handle(event(user, chat))
            await manager.handle(event(user, chat, data="rescue:safe"))
        manager.bot.send_message.assert_not_called()
        self.assertFalse(manager.command.is_set())
        await manager.handle(event())
        manager.bot.send_message.assert_awaited_once()
        with patch("aiogram.types.CallbackQuery.answer", new_callable=AsyncMock):
            await manager.handle(event(data="rescue:safe"))
            self.assertTrue(manager.safe)
            self.assertTrue(manager.command.is_set())
            manager.logs.extend(b"token 123:abc")
            await manager.handle(event(data="rescue:logs"))
            self.assertNotIn("123:abc", manager.bot.send_message.call_args.args[1])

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
                    manager.bot.send_message.assert_awaited_once()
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
            safe = kwargs["env"]["XIOCA_SAFE_MODE"]
            attempts.append(safe)
            if safe == "1":
                started.set()
            return await spawn(sys.executable, "-c",
                               "import time; time.sleep(60)" if safe == "1" else "exit(7)",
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
                self.assertEqual(attempts, ["0"] * 4)
                self.assertIsNone(manager.worker)
                manager.safe = True
                manager.command.set()
                await asyncio.wait_for(started.wait(), 2)
                self.assertEqual(attempts[-1], "1")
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

        async def send(chat_id, text, **kwargs):
            self.assertEqual(chat_id, 42)
            received.set()

        async def get_updates(offset, **kwargs):
            if offset is None:
                return [event()]
            await asyncio.Event().wait()

        bot.send_message = send
        bot.get_updates = AsyncMock(side_effect=get_updates)
        with patch.object(supervisor, "db") as database, patch.object(supervisor, "Bot", return_value=bot):
            database.get.side_effect = lambda table, key: {"owner_id": 42, "token": bot.token}[key]
            poll = asyncio.create_task(manager.poll())
            try:
                await asyncio.wait_for(received.wait(), 2)
                self.assertEqual(bot.get_updates.call_args.kwargs["offset"], 2)
            finally:
                poll.cancel()
                await asyncio.gather(poll, return_exceptions=True)
