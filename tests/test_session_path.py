"""Session reuse on restart, without contacting Telegram."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

from xioca import auth


class SessionPathTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "project"
        (self.root / "xioca").mkdir(parents=True)
        for context in (
            patch.object(Path, "cwd", return_value=self.root),
            patch.object(auth, "__file__", str(self.root / "xioca/auth.py")),
            patch.dict(os.environ),
        ):
            context.start()
            self.addCleanup(context.stop)
        os.environ.pop("XIOCA_SESSION_NAME", None)

    async def test_real_storage_reopens_without_prompt(self):
        first = auth.Auth()
        client = auth.Client(first.session_name, 123, "test", workdir=self.root / "xioca")
        self.assertEqual(client.storage.database, self.root / "xioca.session")
        await client.storage.open()
        await client.storage.close()

        async def connect(client):
            self.assertEqual(client.storage.database, self.root / "xioca.session")
            await client.storage.open()

        for _ in range(2):
            restarted = auth.Auth()
            with patch.object(restarted, "_load_config", return_value=(123, "test", "device")), \
                    patch.object(auth.Client, "connect", connect), \
                    patch.object(auth.Client, "get_me", AsyncMock(return_value="owner")), \
                    patch.object(auth, "colored_input", side_effect=AssertionError):
                me, app = await restarted.authorize()
                self.assertEqual(me, "owner")
                await app.storage.close()

    def test_parent_fallback_and_local_precedence(self):
        (self.root.parent / "xioca.session").touch()
        self.assertEqual(auth.Auth().session_name, str(self.root.parent / "xioca"))
        (self.root / "xioca.session").touch()
        self.assertEqual(auth.Auth().session_name, str(self.root / "xioca"))

    def test_docker_and_custom_paths(self):
        os.environ["XIOCA_SESSION_NAME"] = "xioca"
        (self.root / "xioca/xioca.session").touch()
        self.assertEqual(auth.Auth().session_name, str(self.root / "xioca/xioca"))
        (self.root / "xioca.session").touch()
        self.assertEqual(auth.Auth().session_name, str(self.root / "xioca"))
        os.environ["XIOCA_SESSION_NAME"] = "other"
        self.assertEqual(auth.Auth().session_name, str(self.root / "other"))
        os.environ["XIOCA_SESSION_NAME"] = str(self.root.parent / "custom")
        self.assertEqual(auth.Auth().session_name, str(self.root.parent / "custom"))

    async def test_network_failure_does_not_prompt(self):
        (self.root / "xioca.session").touch()
        instance = auth.Auth()
        instance._load_config = Mock(return_value=(123, "test", "device"))
        client = AsyncMock()
        client.get_me.side_effect = TimeoutError
        with patch.object(auth, "Client", return_value=client), \
                patch.object(auth, "colored_input", side_effect=AssertionError):
            with self.assertRaises(TimeoutError):
                await instance.authorize()
        client.disconnect.assert_awaited_once()
