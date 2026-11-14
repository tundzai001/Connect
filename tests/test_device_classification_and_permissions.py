from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "aitogy.click"))

from backend.control_plane.entities import Device, User
from backend.control_plane.workspace_routes import require_device_role


class DeviceClassificationAndPermissionsTests(unittest.IsolatedAsyncioTestCase):
    def test_device_classification_esp_is_mobile_4g(self):
        d1 = Device(id="ESP_AABBCCDDEEFF")
        self.assertEqual(d1.device_type, "mobile_4g")

        d2 = Device(id="esp_1234567890ab")
        self.assertEqual(d2.device_type, "mobile_4g")

        d3 = Device(id="monitor_7_test")
        self.assertEqual(d3.device_type, "mobile_4g")

        d4 = Device(id="custom_board", platform="esp32")
        self.assertEqual(d4.device_type, "mobile_4g")

    def test_device_classification_pi_and_others_are_fixed_base(self):
        d1 = Device(id="000000002f496b57", platform="linux")
        self.assertEqual(d1.device_type, "fixed_base")

        d2 = Device(id="PI_112233445566", platform="linux")
        self.assertEqual(d2.device_type, "fixed_base")

        d3 = Device(id="LP_AABBCCDDEEFF", platform="windows")
        self.assertEqual(d3.device_type, "fixed_base")

        d4 = Device(id="aitogy-linux-edge", platform="linux")
        self.assertEqual(d4.device_type, "fixed_base")

    def test_tag_override_classification(self):
        d1 = Device(id="generic-node", tags={"device_type": "mobile_4g"})
        self.assertEqual(d1.device_type, "mobile_4g")

        d2 = Device(id="ESP_112233445566", tags={"device_type": "fixed_base"})
        self.assertEqual(d2.device_type, "fixed_base")

    async def test_require_device_role_enforces_mobile_base_permissions(self):
        device_mobile = Device(id="ESP_AABBCCDDEEFF", group_id="grp_1")
        user_no_mobile = User(
            id="user_1", role="member", can_manage_mobile_bases=False, can_manage_fixed_bases=True
        )

        session = MagicMock()
        from fastapi import HTTPException
        with self.assertRaises(HTTPException) as ctx:
            await require_device_role(session, device_mobile, user_no_mobile, auth_enabled=True, minimum="member")
        self.assertEqual(ctx.exception.status_code, 403)
        self.assertIn("Base 4G", ctx.exception.detail)

    async def test_require_device_role_enforces_fixed_base_permissions(self):
        device_fixed = Device(id="000000002f496b57", group_id="grp_1")
        user_no_fixed = User(
            id="user_2", role="member", can_manage_mobile_bases=True, can_manage_fixed_bases=False
        )

        session = MagicMock()
        from fastapi import HTTPException
        with self.assertRaises(HTTPException) as ctx:
            await require_device_role(session, device_fixed, user_no_fixed, auth_enabled=True, minimum="member")
        self.assertEqual(ctx.exception.status_code, 403)
        self.assertIn("Base cố định", ctx.exception.detail)


if __name__ == "__main__":
    unittest.main()
