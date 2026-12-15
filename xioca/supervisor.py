"""Own the Telegram polling session independently of Pyrogram and plugins."""
import asyncio
import hashlib
from contextlib import suppress
import logging
import os
import re
import signal
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

from aiogram import Bot
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from . import __system_mod__
from .db import db

UPDATES = ["message", "inline_query", "callback_query", "chosen_inline_result"]
DELAYS = (3, 10, 30)
SOCKET = "XIOCA_MANAGER_SOCKET"


def keyboard(rows):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=text, callback_data="rescue:" + action)
         for text, action in row] for row in rows
    ])


def extensions():
    for path in sorted(Path("xioca/modules").glob("*.py")):
        if not path.name.startswith("_") and path.stem not in __system_mod__:
            yield path.name, path.name
    for url in db.get("xioca.loader", "modules", []):
        yield url, "URL · " + urlsplit(url).path.split("/")[-1]


class Supervisor:
    def __init__(self):
        self.bot = self.owner = self.worker = self.writer = None
        self.safe = False
        self.attempt = 0
        self.last_exit = None
        self.logs = bytearray()
        self.command = asyncio.Event()
        self.shutdown = asyncio.Event()
        self.tasks = set()
        self.pending_notice = None
        self.notify_ready = False

    def background(self, coroutine):
        task = asyncio.create_task(coroutine)
        self.tasks.add(task)
        task.add_done_callback(self.finished)

    def finished(self, task):
        self.tasks.discard(task)
        if not task.cancelled() and task.exception():
            logging.error("Manager action failed", exc_info=task.exception())

    async def connected(self, reader, writer):
        # The socket is inside a private directory. An exec closes the old link.
        self.writer = writer
        if self.notify_ready:
            self.notify_ready = False
            self.background(self.panel())
        try:
            await reader.read()
        finally:
            if self.writer is writer:
                self.writer = None
            writer.close()

    async def capture(self, stream):
        while chunk := await stream.read(4096):
            self.logs.extend(chunk)
            del self.logs[:-32768]
            sys.stderr.buffer.write(chunk)
            sys.stderr.buffer.flush()

    async def stop_worker(self):
        if self.worker and self.worker.returncode is None:
            with suppress(ProcessLookupError):
                self.worker.terminate()
            try:
                await asyncio.wait_for(self.worker.wait(), 10)
            except asyncio.TimeoutError:
                with suppress(ProcessLookupError):
                    self.worker.kill()
                await self.worker.wait()

    async def run_worker(self, path, level):
        env = dict(os.environ, XIOCA_MANAGER_SOCKET=path,
                   XIOCA_SAFE_MODE=str(int(self.safe)))
        # Keep stderr separate from Process.wait(). A plugin's subprocess may
        # inherit stderr and outlive the worker, keeping the pipe open.
        read_fd, write_fd = os.pipe()
        stream = asyncio.StreamReader()
        with os.fdopen(read_fd, "rb") as source, os.fdopen(write_fd, "wb") as target:
            transport, _ = await asyncio.get_running_loop().connect_read_pipe(
                lambda: asyncio.StreamReaderProtocol(stream), source)
            try:
                self.worker = await asyncio.create_subprocess_exec(
                    sys.executable, "-m", "xioca", "--log-level", level,
                    env=env, stderr=target)
                target.close()
                capture = asyncio.create_task(self.capture(stream))
                wait = asyncio.create_task(self.worker.wait())
                request = asyncio.create_task(self.command.wait())
                try:
                    await asyncio.wait([wait, request], return_when=asyncio.FIRST_COMPLETED)
                finally:
                    request.cancel()
                    await self.stop_worker()
                    await asyncio.wait([capture], timeout=.1)
                    capture.cancel()
                    await asyncio.gather(wait, request, capture, return_exceptions=True)
                    self.worker = None
                    if self.writer:
                        self.writer.close()
                        self.writer = None
                return wait.result()
            finally:
                transport.close()

    async def supervise(self, path, level):
        while not self.shutdown.is_set():
            self.command.clear()
            started = time.monotonic()
            try:
                code = await self.run_worker(path, level)
            except OSError as error:
                logging.exception("Cannot launch userbot")
                self.logs.extend(str(error).encode())
                code = 1
            if self.command.is_set() or self.shutdown.is_set():
                self.attempt = 0
                continue
            self.notify_ready = True
            uptime = int(time.monotonic() - started)
            self.last_exit = code
            if uptime >= 300:
                self.attempt = 0
            reason = f"🔴 Юзербот завершился. Код {self.last_exit}, время работы {uptime} с."
            if code == 64:
                reason += "\nСессия отозвана. Войдите в Telegram заново на сервере."
            if self.attempt >= len(DELAYS) or code == 64:
                self.background(self.panel(reason + "\nАвтозапуск остановлен."))
                await self.command.wait()
            else:
                delay = DELAYS[self.attempt]
                self.attempt += 1
                self.background(self.panel(
                    f"{reason}\nПовтор {self.attempt}/{len(DELAYS)} через {delay} с."))
                try:
                    await asyncio.wait_for(self.command.wait(), delay)
                except asyncio.TimeoutError:
                    continue
            self.attempt = 0

    async def panel(self, notice=""):
        if not self.bot:
            self.pending_notice = notice
            return
        status = "🟢 На связи" if self.writer else (
            "🟡 Запускается" if self.worker else "🔴 Не запущен")
        if self.safe:
            status += " · безопасный режим"
        if self.last_exit is not None:
            status += f"\nПоследний код выхода — {self.last_exit}"
        await self.bot.send_message(self.owner, notice or status, reply_markup=keyboard([
            [("🔄 Перезапустить", "restart"), ("📋 Логи", "logs")],
            [("🛡 Безопасный запуск", "safe"), ("🧩 Модули", "modules")],
            [("Обновить статус", "status")],
        ]))

    async def modules(self, action):
        items = {hashlib.sha256(key.encode()).hexdigest()[:24]: (key, name)
                 for key, name in extensions()}
        disabled = set(db.get("xioca.loader", "disabled", []))
        page = 0
        if action.startswith("page:"):
            page = int(action.split(":")[1])
        elif action in items:
            key = items[action][0]
            disabled.symmetric_difference_update([key])
            db.set("xioca.loader", "disabled", sorted(disabled))
            page = list(items).index(action) // 12
        buttons = [[(("⛔ " if key in disabled else "✅ ") + name[:48], "mod:" + digest)]
                   for digest, (key, name) in list(items.items())[page*12:page*12+12]]
        if page:
            buttons.append([("←", f"mod:page:{page-1}")])
        if len(items) > (page+1)*12:
            buttons.append([("→", f"mod:page:{page+1}")])
        buttons.append([("Назад", "status")])
        await self.bot.send_message(
            self.owner, "Нажмите для переключения. Изменения вступят в силу после перезапуска."
            if items else "Сторонних модулей нет.", reply_markup=keyboard(buttons))

    async def handle(self, update):
        call = update.callback_query
        msg = call.message if call else update.message
        user = call.from_user if call else getattr(msg, "from_user", None)
        private = (user and user.id == self.owner and msg and msg.chat.id == self.owner)
        data = (call.data or "") if call else ""
        command = ((getattr(msg, "text", None) or "").split("@")[0]).strip()
        if private and (data.startswith("rescue:") or (not call and command == "/rescue")
                        or not self.writer):
            action = data[len("rescue:"):] if data.startswith("rescue:") else ""
            if action in ("restart", "safe"):
                self.notify_ready = True
                self.safe = action == "safe"
                self.command.set()
            if call:
                await call.answer("Запускаю…" if action in ("restart", "safe") else None)
            if action == "logs":
                log = self.logs.decode(errors="replace").replace(self.bot.token, "[token]")
                log = re.sub(r"\x1b\[[0-9;]*m", "", log)
                await self.bot.send_message(self.owner, log[-3500:] or "Логи пусты.",
                                            protect_content=True)
            elif action == "modules" or action.startswith("mod:"):
                await self.modules(action[4:] if action.startswith("mod:") else "")
            elif action not in ("restart", "safe"):
                await self.panel()
        elif self.writer and not data.startswith("rescue:"):
            writer = self.writer
            if writer.transport.get_write_buffer_size() > 2**20:
                logging.warning("Worker is unresponsive, dropping update")
                return
            writer.write(update.model_dump_json(exclude_none=True).encode() + b"\n")
            await asyncio.wait_for(writer.drain(), 5)

    async def poll(self):
        offset = None
        while True:
            try:
                owner = db.get("xioca.bot", "owner_id")
                token = db.get("xioca.bot", "token")
                if not owner or not token:
                    await asyncio.sleep(1)
                    continue
                if not self.bot or self.bot.token != token:
                    if self.bot:
                        await self.bot.session.close()
                    self.bot = Bot(token)
                    offset = None
                self.owner = owner
                if self.pending_notice:
                    self.background(self.panel(self.pending_notice))
                    self.pending_notice = None
                for update in await self.bot.get_updates(
                        offset=offset, timeout=10, allowed_updates=UPDATES):
                    offset = update.update_id + 1
                    self.background(self.handle(update))
            except Exception:
                logging.exception("Manager polling failed")
                await asyncio.sleep(3)

    async def run(self, level):
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(sig, self.shutdown.set)
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "bot.sock")
            server = await asyncio.start_unix_server(self.connected, path)
            async with server:
                jobs = [asyncio.create_task(job) for job in (
                    self.poll(), self.supervise(path, level), self.shutdown.wait())]
                try:
                    done, _ = await asyncio.wait(jobs, return_when=asyncio.FIRST_COMPLETED)
                    for job in done:
                        job.result()
                finally:
                    self.shutdown.set()
                    self.command.set()
                    jobs[0].cancel()
                    jobs[2].cancel()
                    await asyncio.gather(*jobs, return_exceptions=True)
                    for task in self.tasks:
                        task.cancel()
                    await asyncio.gather(*self.tasks, return_exceptions=True)
                    if self.bot:
                        await self.bot.session.close()
