import logging
from pathlib import Path
import sys
import unittest
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "aitogy.click"))
from backend.control_plane import __main__ as runtime
from backend.control_plane.config import Settings


class LoggingTests(unittest.TestCase):
    def record(self, path, status=200, method="GET"):
        return logging.LogRecord(
            "uvicorn.access", logging.INFO, __file__, 1,
            '%s - "%s %s HTTP/%s" %d',
            ("127.0.0.1:1234", method, path, "1.1", status), None,
        )

    def test_successful_polling_is_quiet_including_queries_and_cache_hits(self):
        access_filter = runtime.PollingAccessLogFilter()
        for path in ("/api/devices", "/api/devices?network_id=office", "/health/ready"):
            for status in (200, 304):
                with self.subTest(path=path, status=status):
                    self.assertFalse(access_filter.filter(self.record(path, status)))

    def test_polling_failures_and_control_actions_stay_visible(self):
        access_filter = runtime.PollingAccessLogFilter()
        for path, status, method in (
            ("/health/ready", 503, "GET"), ("/api/devices", 401, "GET"),
            ("/api/devices", 403, "GET"), ("/api/devices", 500, "GET"),
            ("/api/devices", 200, "POST"), ("/api/devices/pi/provision", 202, "POST"),
            ("/api/commands/command-id", 200, "GET"), ("/dashboard", 200, "GET"),
        ):
            with self.subTest(path=path, status=status, method=method):
                self.assertTrue(access_filter.filter(self.record(path, status, method)))

    def test_non_access_records_are_untouched(self):
        record = logging.LogRecord("uvicorn.error", logging.ERROR, __file__, 1, "startup failed", (), None)
        self.assertTrue(runtime.PollingAccessLogFilter().filter(record))

    def test_env_settings_reach_uvicorn_without_changing_its_default_config(self):
        for show_polling in (False, True):
            settings = Settings(
                _env_file=None, access_log_polling_enabled=show_polling,
                log_level="warning", log_use_colors=False, access_log_enabled=True,
            )
            with patch.object(runtime, "get_settings", return_value=settings), \
                 patch.object(runtime, "configure_file_logging") as configure_logging, \
                 patch.object(runtime.uvicorn, "run") as start:
                runtime.run()
            configure_logging.assert_called_once_with("warning")
            options = start.call_args.kwargs
            self.assertEqual(options["log_level"], "warning")
            self.assertFalse(options["use_colors"])
            self.assertTrue(options["access_log"])
            filters = options["log_config"]["handlers"]["access"].get("filters", [])
            self.assertEqual("quiet_polling" in filters, not show_polling)
            self.assertNotIn("quiet_polling", runtime.uvicorn.config.LOGGING_CONFIG.get("filters", {}))

    def test_uvicorn_applies_color_setting_with_custom_log_config(self):
        with patch("logging.config.dictConfig") as configure:
            runtime.uvicorn.Config(
                "unused:app", use_colors=False,
                log_config=runtime.deepcopy(runtime.uvicorn.config.LOGGING_CONFIG),
            )
        configured = configure.call_args.args[0]
        self.assertFalse(configured["formatters"]["default"]["use_colors"])
        self.assertFalse(configured["formatters"]["access"]["use_colors"])


if __name__ == "__main__":
    unittest.main()
