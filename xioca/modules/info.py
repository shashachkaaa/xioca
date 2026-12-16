# 📦 Xioca UserBot
# 👤 Copyright (C) 2025 shashachkaaa
#
# ⚖️ Licensed under GNU AGPL v3.0
# 🌐 Source: https://github.com/shashachkaaa/xioca
# 📝 Docs:   https://www.gnu.org/licenses/agpl-3.0.html

import platform
from html import escape
from datetime import datetime

from aiogram.types import InlineKeyboardButton, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from pyrogram import Client, types

from .. import loader, __version__, __start_time__


@loader.module("Xioca Info")
class InformationMod(loader.Module):
    """Информация о юзерботе"""

    strings = {
        "ru": {
            "owner": "Владелец",
            "modules": "Модули",
            "uptime": "В работе",
            "prefixes": "Префиксы",
            "btn_refresh": "🔄 Обновить",
            "btn_close": "🗑️ Закрыть",
            "access_denied": "🚫 Доступ запрещен",
            "dont_touch": "🚫 Не трогай!",
            "refreshed": "✅ Данные обновлены",
            "no_changes": "Ничего не изменилось",
            "closed": "<i>❌ Панель закрыта</i>",
            "no_prefix": "Нет",
            "time_d": "д",
            "time_h": "ч",
            "time_m": "м",
            "time_s": "с",
        },
        "en": {
            "owner": "Owner",
            "modules": "Modules",
            "uptime": "Uptime",
            "prefixes": "Prefixes",
            "btn_refresh": "🔄 Refresh",
            "btn_close": "🗑️ Close",
            "access_denied": "🚫 Access denied",
            "dont_touch": "🚫 Don't touch!",
            "refreshed": "✅ Data updated",
            "no_changes": "Nothing changed",
            "closed": "<i>❌ Panel closed</i>",
            "no_prefix": "None",
            "time_d": "d",
            "time_h": "h",
            "time_m": "m",
            "time_s": "s",
        },
        "be": {
            "owner": "Уладальнік",
            "modules": "Модулі",
            "uptime": "Аптайм",
            "prefixes": "Прэфіксы",
            "btn_refresh": "🔄 Абнавіць",
            "btn_close": "🗑️ Закрыць",
            "access_denied": "🚫 Доступ забаронены",
            "dont_touch": "🚫 Не чапай!",
            "refreshed": "✅ Даныя абноўлены",
            "no_changes": "Нічога не змянілася",
            "closed": "<i>❌ Панэль закрыта</i>",
            "no_prefix": "Няма",
            "time_d": "дз",
            "time_h": "г",
            "time_m": "хв",
            "time_s": "с",
        },
        "de": {
            "owner": "Besitzer",
            "modules": "Module",
            "uptime": "Uptime",
            "prefixes": "Präfixe",
            "btn_refresh": "🔄 Aktualisieren",
            "btn_close": "🗑️ Schließen",
            "access_denied": "🚫 Zugriff verweigert",
            "dont_touch": "🚫 Nicht berühren!",
            "refreshed": "✅ Daten aktualisiert",
            "no_changes": "Nichts geändert",
            "closed": "<i>❌ Panel geschlossen</i>",
            "no_prefix": "Keine",
            "time_d": "t",
            "time_h": "st",
            "time_m": "m",
            "time_s": "s",
        },
        "es": {
            "owner": "Propietario",
            "modules": "Módulos",
            "uptime": "Tiempo activo",
            "prefixes": "Prefijos",
            "btn_refresh": "🔄 Actualizar",
            "btn_close": "🗑️ Cerrar",
            "access_denied": "🚫 Acceso denegado",
            "dont_touch": "🚫 ¡No tocar!",
            "refreshed": "✅ Datos actualizados",
            "no_changes": "Nada ha cambiado",
            "closed": "<i>❌ Panel cerrado</i>",
            "no_prefix": "Ninguno",
            "time_d": "d",
            "time_h": "h",
            "time_m": "m",
            "time_s": "s",
        },
        "fr": {
            "owner": "Propriétaire",
            "modules": "Modules",
            "uptime": "Uptime",
            "prefixes": "Préfixes",
            "btn_refresh": "🔄 Actualiser",
            "btn_close": "🗑️ Fermer",
            "access_denied": "🚫 Accès refusé",
            "dont_touch": "🚫 Ne pas toucher !",
            "refreshed": "✅ Données mises à jour",
            "no_changes": "Rien n'a changé",
            "closed": "<i>❌ Panneau fermé</i>",
            "no_prefix": "Aucun",
            "time_d": "j",
            "time_h": "h",
            "time_m": "m",
            "time_s": "s",
        },
        "it": {
            "owner": "Proprietario",
            "modules": "Moduli",
            "uptime": "Uptime",
            "prefixes": "Prefissi",
            "btn_refresh": "🔄 Aggiorna",
            "btn_close": "🗑️ Chiudi",
            "access_denied": "🚫 Accesso negato",
            "dont_touch": "🚫 Non toccare!",
            "refreshed": "✅ Dati aggiornati",
            "no_changes": "Nulla è cambiato",
            "closed": "<i>❌ Pannello chiuso</i>",
            "no_prefix": "Nessuno",
            "time_d": "g",
            "time_h": "h",
            "time_m": "m",
            "time_s": "s",
        },
        "kk": {
            "owner": "Иесі",
            "modules": "Модульдер",
            "uptime": "Аптайм",
            "prefixes": "Префикстер",
            "btn_refresh": "🔄 Жаңарту",
            "btn_close": "🗑️ Жабу",
            "access_denied": "🚫 Рұқсат етілмеген",
            "dont_touch": "🚫 Тіпті тиіспе!",
            "refreshed": "✅ Мәліметтер жаңартылды",
            "no_changes": "Өзгеріс жоқ",
            "closed": "<i>❌ Панель жабылды</i>",
            "no_prefix": "Жоқ",
            "time_d": "к",
            "time_h": "с",
            "time_m": "м",
            "time_s": "с",
        },
        "uz": {
            "owner": "Ega",
            "modules": "Modullar",
            "uptime": "Uptime",
            "prefixes": "Prefixlar",
            "btn_refresh": "🔄 Yangilash",
            "btn_close": "🗑️ Yopish",
            "access_denied": "🚫 Kirish taqiqlangan",
            "dont_touch": "🚫 Tegmang!",
            "refreshed": "✅ Ma'lumotlar yangilandi",
            "no_changes": "Hech narsa o'zgarmadi",
            "closed": "<i>❌ Panel yopildi</i>",
            "no_prefix": "Yo'q",
            "time_d": "k",
            "time_h": "s",
            "time_m": "m",
            "time_s": "s",
        },
    }

    def _get_uptime_str(self) -> str:
        """Формирует красивую строку аптайма"""
        uptime = datetime.now() - __start_time__
        seconds = int(uptime.total_seconds())
        days, seconds = divmod(seconds, 86400)
        hours, seconds = divmod(seconds, 3600)
        minutes, seconds = divmod(seconds, 60)

        units = ((days, "time_d"), (hours, "time_h"), (minutes, "time_m"), (seconds, "time_s"))
        parts = [f"{value} {self.S(unit)}" for value, unit in units if value]
        return " ".join(parts[:2]) or f"0 {self.S('time_s')}"

    def _get_info_text(self, me: types.User, modules_count: int, prefixes: list) -> str:
        """Общий вид карточки при вызове и обновлении."""
        name = " ".join(filter(None, (me.first_name, me.last_name))) or str(me.id)
        mention = f'<a href="tg://user?id={me.id}">{escape(name)}</a>'
        prefix_text = "  ".join(f"<code>{escape(p)}</code>" for p in (prefixes or []) if p)
        return (
            f"🌙 <b>Xioca</b>  <code>v{escape(__version__)}</code>\n"
            f"{self.S('owner')} · {mention}\n\n"
            f"<blockquote><b>{self.S('uptime')}</b>  {self._get_uptime_str()}\n"
            f"<b>{self.S('modules')}</b>  {modules_count}   ·   <b>Python</b>  {platform.python_version()}\n"
            f"<b>{self.S('prefixes')}</b>  {prefix_text or self.S('no_prefix')}</blockquote>"
        )

    def _get_keyboard(self):
        """Клавиатура для inline-редактирования (CallbackQuery)"""
        builder = InlineKeyboardBuilder()
        builder.row(
            InlineKeyboardButton(text=self.S("btn_refresh"), callback_data="refresh"),
            InlineKeyboardButton(text=self.S("btn_close"), callback_data="close"),
        )
        return builder.as_markup()

    def _get_buttons_payload(self):
        """Кнопки в формате universal inline_form (stash payload)"""
        return [
            [
                {"text": self.S("btn_refresh"), "callback": "refresh"},
                {"text": self.S("btn_close"), "callback": "close"},
            ]
        ]

    async def info_cmd(self, app: Client, message: types.Message):
        """Показать инфо-панель. Использование: .info"""
        me = self.all_modules.me
        modules_count = len(self.all_modules.modules)
        prefixes = self.db.get("xioca.loader", "prefixes", ["."])

        text = self._get_info_text(me, modules_count, prefixes)

        await self.inline_form(
            message,
            text=text,
            title="Xioca Info",
            buttons=self._get_buttons_payload(),
        )

    @loader.callback("refresh")
    async def refresh_callback_handler(self, app: Client, call: CallbackQuery):
        """Обработчик кнопки 'Обновить'"""
        allowed_ids = self.db.get("xioca.loader", "allow", [])
        owner_id = self.all_modules.me.id

        if call.from_user.id != owner_id and call.from_user.id not in allowed_ids:
            return await call.answer(self.S("access_denied"), show_alert=True)

        modules_count = len(self.all_modules.modules)
        prefixes = self.db.get("xioca.loader", "prefixes", ["."])

        text = self._get_info_text(self.all_modules.me, modules_count, prefixes)
        keyboard = self._get_keyboard()

        try:
            await self.bot.edit_message_text(
                inline_message_id=call.inline_message_id,
                text=text,
                reply_markup=keyboard,
            )
            await call.answer(self.S("refreshed"))
        except Exception:
            await call.answer(self.S("no_changes"))

    @loader.callback("close")
    async def close_callback_handler(self, app: Client, call: CallbackQuery):
        """Обработчик кнопки 'Закрыть'"""
        allowed_ids = self.db.get("xioca.loader", "allow", [])
        owner_id = self.all_modules.me.id

        if call.from_user.id != owner_id and call.from_user.id not in allowed_ids:
            return await call.answer(self.S("dont_touch"), show_alert=True)

        try:
            await self.bot.edit_message_text(
                inline_message_id=call.inline_message_id,
                text=self.S("closed"),
                reply_markup=None,
            )
        except Exception:
            pass