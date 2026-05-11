import importlib.util
import os
import unittest
from pathlib import Path


CONFIG_PATH = Path(__file__).resolve().parents[1] / "core" / "config.py"


def load_config_for_auth():
    previous = dict(os.environ)
    os.environ["PYTHON_DOTENV_DISABLED"] = "1"
    os.environ["API_ID"] = "2001"
    os.environ["API_HASH"] = "hash"
    os.environ["BOT_TOKEN"] = "123:token"
    os.environ["ADMIN_IDS"] = "55,66"

    try:
        spec = importlib.util.spec_from_file_location("_test_core_config_auth", CONFIG_PATH)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        os.environ.clear()
        os.environ.update(previous)


class AuthTests(unittest.TestCase):
    def test_admin_membership(self):
        cfg = load_config_for_auth()

        def is_admin(user_id: int) -> bool:
            return int(user_id) in cfg.ADMIN_IDS

        self.assertTrue(is_admin(55))
        self.assertFalse(is_admin(999))


if __name__ == "__main__":
    unittest.main()
