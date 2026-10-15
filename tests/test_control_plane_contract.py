import ast
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CLICK_ROOT = ROOT / "aitogy.click"
ASIA_ROOT = ROOT / "aitogy.asia"
AGENT_ROOT = ROOT / "agent"


class ControlPlaneContractTests(unittest.TestCase):
    def test_runtime_is_free_of_removed_architecture_names(self):
        roots = (CLICK_ROOT / "backend", CLICK_ROOT / "frontend", AGENT_ROOT)
        removed = ("brancher_server", "zrok_manager", "Flask", "flask", "sqlite")
        for root in roots:
            for path in root.rglob("*"):
                if not path.is_file() or path.suffix not in {".py", ".html", ".js", ".css", ".yml", ".txt"}:
                    continue
                content = path.read_text(encoding="utf-8")
                self.assertFalse(
                    any(item in content for item in removed),
                    f"legacy architecture reference in {path}",
                )

    def test_backend_entrypoints_use_control_plane(self):
        self.assertIn("from .control_plane.__main__ import run", (CLICK_ROOT / "backend" / "__main__.py").read_text(encoding="utf-8"))
        self.assertIn("backend.control_plane.main:app", (CLICK_ROOT / "backend" / "control_plane" / "__main__.py").read_text(encoding="utf-8"))
        self.assertIn("from backend.control_plane import run", (CLICK_ROOT / "server.py").read_text(encoding="utf-8"))
        self.assertFalse((ROOT / "python.py").exists())
        self.assertIn("create_app", (CLICK_ROOT / "backend" / "asgi.py").read_text(encoding="utf-8"))
        self.assertFalse((CLICK_ROOT / "backend" / "wsgi.py").exists())
        self.assertFalse((CLICK_ROOT / "backend" / "aitogy").exists())
        self.assertFalse((AGENT_ROOT / "src").exists())
        self.assertFalse((AGENT_ROOT / "packaging").exists())
        self.assertTrue((AGENT_ROOT / "agent.py").exists())
        self.assertTrue((AGENT_ROOT / "setup-service.sh").exists())
        self.assertFalse((AGENT_ROOT / "install.sh").exists())
        self.assertFalse((AGENT_ROOT / "build_release.py").exists())
        self.assertFalse((AGENT_ROOT / "README.md").exists())
        self.assertFalse((AGENT_ROOT / "VERSION").exists())
        self.assertFalse((AGENT_ROOT / ".env.example").exists())
        agent = (AGENT_ROOT / "agent.py").read_text(encoding="utf-8")
        installer = (AGENT_ROOT / "setup-service.sh").read_text(encoding="utf-8")
        self.assertIn('"AITOGY_MQTT_USERNAME": "mqttUser"', agent)
        self.assertIn("_default_device_id", agent)
        self.assertIn('AGENT_VERSION = "1.2.8"', agent)
        self.assertIn('"type": "inventory"', agent)
        self.assertIn('"system_info": self._system_health()', agent)
        self.assertIn('"disk": _disk_health()', agent)
        self.assertIn('"heartbeat_interval_seconds": HEARTBEAT_INTERVAL_SECONDS', agent)
        self.assertIn('"extra_json": {}', agent)
        self.assertIn("self.command_key_path = self.state_dir / \"command.key\"", agent)
        self.assertIn("_write_secret(self.token_path, self.device_token)", agent)
        self.assertIn('credentials.json', agent)
        self.assertIn("_atomic_json(self.credentials_path", agent)
        self.assertIn("WorkingDirectory=$AGENT_DIR", installer)
        self.assertIn("ExecStart=$VENV_DIR/bin/python $AGENT_DIR/agent.py", installer)
        self.assertIn('SERVICE_NAME="agent_connect.service"', installer)
        self.assertIn("disable --now edge-agent.service", installer)
        self.assertIn("Restart=always", installer)
        self.assertIn("RestartSec=10", installer)
        self.assertIn("systemctl enable", installer)
        self.assertIn("systemctl restart", installer)
        self.assertIn("apt-get install", installer)
        self.assertFalse((ASIA_ROOT / "infrastructure" / "mqtt").exists())
        self.assertTrue((ASIA_ROOT / "infrastructure" / "turn").exists())
        self.assertFalse((ROOT / "backend").exists())
        self.assertFalse((ROOT / "frontend").exists())
        self.assertTrue(AGENT_ROOT.exists())
        self.assertFalse((ROOT / "infrastructure").exists())
        self.assertFalse((ROOT / "server.py").exists())

    def test_database_contract_is_postgresql_and_shared_with_models(self):
        config = (CLICK_ROOT / "backend" / "control_plane" / "config.py").read_text(encoding="utf-8")
        schema = (CLICK_ROOT / "backend" / "sql" / "002_schema.sql").read_text(encoding="utf-8")
        entities = (CLICK_ROOT / "backend" / "control_plane" / "entities.py").read_text(encoding="utf-8")
        self.assertIn("postgresql+asyncpg", config)
        for table in ("users", "devices", "commands", "agent_events", "remote_sessions"):
            self.assertIn(f"CREATE TABLE IF NOT EXISTS {table}", schema)
            self.assertIn(f'__tablename__ = "{table}"', entities)
        self.assertIn("0001_initial", (CLICK_ROOT / "backend" / "alembic" / "versions" / "0001_initial.py").read_text(encoding="utf-8"))
        self.assertIn("device_token_hash", entities)
        self.assertIn("provisioned", entities)
        self.assertIn("0004_remote_sessions", schema)

    def test_transport_contract_is_explicit(self):
        backend = (CLICK_ROOT / "backend" / "control_plane" / "main.py").read_text(encoding="utf-8")
        mqtt = (CLICK_ROOT / "backend" / "control_plane" / "mqtt_control.py").read_text(encoding="utf-8")
        agent = (AGENT_ROOT / "agent.py").read_text(encoding="utf-8")
        browser = "\n".join(path.read_text(encoding="utf-8") for path in (CLICK_ROOT / "frontend" / "js" / "dashboard").glob("*.js"))
        self.assertIn("publish_command", backend)
        self.assertIn("device.provision", backend)
        self.assertNotIn("AGENT_WS_SECRET", backend)
        self.assertNotIn("AGENT_WS_SECRET", agent)
        self.assertIn("/ws/agent/{device_id}", backend)
        self.assertIn("/ws/device/{device_id}", backend)
        self.assertIn("mqtt_available and", backend)
        self.assertIn("preferred_transport", agent)
        self.assertIn("_mqtt.loop_start()", agent)
        self.assertIn("RTCPeerConnection", agent)
        self.assertIn("RTCPeerConnection", browser)
        self.assertIn("shell_open", backend)
        self.assertIn("class TunnelHub", backend)
        self.assertIn("_open_shell", agent)
        self.assertIn("startTunnelFallback", browser)
        self.assertIn("shell_input", browser)
        self.assertIn("stun", backend.lower())
        self.assertIn("MQTT unavailable; WebSocket fallback remains active", mqtt)
        self.assertIn("transport loop remains active", mqtt)
        self.assertIn("settings.presence_timeout_seconds", backend)
        self.assertIn('@app.get("/api/devices/{device_id}/health")', backend)
        self.assertIn("Presence is heartbeat-driven", backend)

    def test_provision_action_stays_interactive_and_waits_for_agent_ack(self):
        devices = (CLICK_ROOT / "frontend" / "js" / "dashboard" / "devices.js").read_text(encoding="utf-8")
        main = (CLICK_ROOT / "frontend" / "js" / "dashboard" / "main.js").read_text(encoding="utf-8")
        view = (CLICK_ROOT / "frontend" / "js" / "dashboard" / "view.js").read_text(encoding="utf-8")
        self.assertNotIn("device.mqtt_connected ? '' : ' disabled'", devices)
        self.assertIn("waitForCommandCompletion", main)
        self.assertIn("/api/commands/", (CLICK_ROOT / "frontend/js/dashboard/api.js").read_text())
        self.assertIn("button.setAttribute('aria-busy', 'true')", main)
        self.assertIn("'aria-live': 'polite'", view)

    def test_click_is_host_process_and_asia_uses_docker(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        entrypoint = (CLICK_ROOT / "server.py").read_text(encoding="utf-8")
        nginx = (CLICK_ROOT / "nginx" / "connect.aitogy.com.conf").read_text(encoding="utf-8")
        compose = (ASIA_ROOT / "infrastructure" / "docker-compose.yml").read_text(encoding="utf-8")
        self.assertIn("python server.py", readme)
        self.assertIn("Docker is reserved", readme)
        self.assertIn("backend.control_plane", entrypoint)
        self.assertIn("server_name connect.aitogy.com", nginx)
        self.assertIn("proxy_pass http://127.0.0.1:8002", nginx)
        self.assertIn("proxy_set_header Upgrade $http_upgrade", nginx)
        self.assertIn("coturn/coturn:", compose)
        self.assertIn("restart: unless-stopped", compose)
        self.assertNotIn("mqtt", compose.lower())
        self.assertIn("127.0.0.1:8002", (CLICK_ROOT / "nginx" / "README.md").read_text(encoding="utf-8"))
        self.assertIn("Certbot", (CLICK_ROOT / "nginx" / "README.md").read_text(encoding="utf-8"))

        main = (CLICK_ROOT / "backend" / "control_plane" / "main.py").read_text(encoding="utf-8")
        for route in ('"/dashboard"', '"/devices"', '"/management"'):
            self.assertIn(route, main)

    def test_auth_bootstrap_defaults_are_not_hardcoded_in_form(self):
        config = (CLICK_ROOT / "backend" / "control_plane" / "config.py").read_text(encoding="utf-8")
        login = (CLICK_ROOT / "frontend" / "login.html").read_text(encoding="utf-8")
        login_js = (CLICK_ROOT / "frontend" / "js" / "login.js").read_text(encoding="utf-8")
        env = (CLICK_ROOT / ".env.example").read_text(encoding="utf-8")
        self.assertIn("auth_enabled: bool = True", config)
        self.assertIn('bootstrap_admin_username: str | None = None', config)
        self.assertIn("bootstrap_admin_password: str | None = Field(default=None", config)
        self.assertIn('id="username"', login)
        self.assertIn('placeholder="Nhập tên tài khoản"', login)
        self.assertIn('id="loginForm"', login)
        self.assertIn('method="post"', login.lower())
        self.assertIn('action="/api/auth/login"', login)
        self.assertIn("history.replaceState", login_js)
        self.assertNotIn("unpkg.com/react", login)
        self.assertIn("BOOTSTRAP_ADMIN_USERNAME=admin", env)
        self.assertIn("BOOTSTRAP_ADMIN_PASSWORD=REPLACE_WITH_A_LONG_RANDOM_PASSWORD", env)
        self.assertNotIn("Admin@123", env)

    def test_frontend_keeps_css_and_js_separate(self):
        html = (CLICK_ROOT / "frontend" / "app.html").read_text(encoding="utf-8")
        self.assertNotIn("<style", html.lower())
        self.assertNotIn("<script>", html.lower())
        self.assertIn("/assets/dashboard/base.min.css", html)
        self.assertIn("/assets/dashboard/devices.min.css", html)
        self.assertIn("/assets/dashboard/admin.min.css", html)
        self.assertIn("/assets/dashboard/terminal.min.css", html)
        self.assertIn("/assets/dashboard/main.min.js", html)
        dashboard_js = (CLICK_ROOT / "frontend" / "js" / "dashboard" / "view.js").read_text(encoding="utf-8")
        dashboard_main = (CLICK_ROOT / "frontend" / "js" / "dashboard" / "main.js").read_text(encoding="utf-8")
        terminal_css = (CLICK_ROOT / "frontend" / "css" / "dashboard" / "terminal.css").read_text(encoding="utf-8")
        self.assertIn("Aitogy", dashboard_js)
        self.assertIn("accountEmail", dashboard_js)
        self.assertIn("event.target.closest('[data-close-dialog]')", dashboard_main)
        self.assertIn(".terminal-dialog[open]", terminal_css)
        admin_js = (CLICK_ROOT / "frontend" / "js" / "dashboard" / "admin.js").read_text(encoding="utf-8")
        self.assertIn("data-project-id", admin_js)
        self.assertIn("data-member-role", admin_js)
        self.assertIn("/invitations", admin_js)
        self.assertNotIn("Personal", html)
        self.assertNotIn("settings-placeholder", html)

    def test_frontend_matches_public_assets_layout(self):
        main = (CLICK_ROOT / "backend" / "control_plane" / "main.py").read_text(encoding="utf-8")
        landing = (CLICK_ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
        self.assertIn('app.mount("/assets", StaticFiles(directory=public_root)', main)
        self.assertIn('public_root / "index.html"', main)
        self.assertIn("/assets/landing.min.css", landing)
        self.assertIn("/assets/landing.min.js", landing)
        self.assertNotIn("<section", landing.lower())
        self.assertTrue((CLICK_ROOT / "frontend" / "dist" / "index.html").exists())
        self.assertTrue((CLICK_ROOT / "frontend" / "css" / "landing.css").exists())
        self.assertTrue((CLICK_ROOT / "frontend" / "js" / "landing.js").exists())
        self.assertTrue((CLICK_ROOT / "frontend" / "dist" / "landing.min.css").exists())
        self.assertTrue((CLICK_ROOT / "frontend" / "dist" / "landing.min.js").exists())
        self.assertTrue((CLICK_ROOT / "frontend" / "dist" / "dashboard" / "main.min.js").exists())
        self.assertTrue((CLICK_ROOT / "frontend" / "dist" / "dashboard" / "management.min.js").exists())
        self.assertTrue((CLICK_ROOT / "frontend" / "dist" / "dashboard" / "admin.min.js").exists())
        self.assertTrue((CLICK_ROOT / "frontend" / "dist" / "dashboard" / "admin.min.css").exists())
        self.assertTrue((CLICK_ROOT / "frontend" / "dist" / "dashboard" / "shell-window.min.js").exists())
        self.assertTrue((CLICK_ROOT / "frontend" / "dist" / "dashboard" / "terminal.min.css").exists())
        built_main = (CLICK_ROOT / "frontend" / "dist" / "dashboard" / "main.min.js").read_text(encoding="utf-8")
        self.assertIn("from './api.min.js'", built_main)
        self.assertFalse((CLICK_ROOT / "frontend" / "dist" / "dashboard" / "main.js").exists())
        self.assertTrue((CLICK_ROOT / "frontend" / "js" / "dashboard" / "management.js").exists())
        self.assertTrue((CLICK_ROOT / "frontend" / "css" / "dashboard" / "base.css").exists())
        self.assertTrue((CLICK_ROOT / "frontend" / "js" / "dashboard" / "main.js").exists())
        self.assertFalse((CLICK_ROOT / "frontend" / "css" / "dashboard.css").exists())
        self.assertFalse((CLICK_ROOT / "frontend" / "js" / "dashboard.js").exists())
        self.assertFalse((CLICK_ROOT / "frontend" / "templates").exists())
        self.assertFalse((CLICK_ROOT / "frontend" / "static").exists())

    def test_admin_features_are_wired_to_existing_workspace_backend(self):
        backend = (CLICK_ROOT / "backend" / "control_plane" / "main.py").read_text(encoding="utf-8")
        workspace = (CLICK_ROOT / "backend" / "control_plane" / "workspace_routes.py").read_text(encoding="utf-8")
        schemas = (CLICK_ROOT / "backend" / "control_plane" / "schemas.py").read_text(encoding="utf-8")
        entities = (CLICK_ROOT / "backend" / "control_plane" / "entities.py").read_text(encoding="utf-8")
        admin_js = (CLICK_ROOT / "frontend" / "js" / "dashboard" / "admin.js").read_text(encoding="utf-8")
        self.assertIn("device.inventory = {**(device.inventory or {}), **reported_inventory}", backend)
        self.assertIn("_strip_nul", backend)
        self.assertIn("username: str", schemas)
        self.assertIn("username: Mapped[str]", entities)
        self.assertIn('@router.post("/networks/{network_id}/users"', workspace)
        self.assertIn('@router.get("/networks/{network_id}/invitations")', workspace)
        self.assertIn("inviteMode", admin_js)
        self.assertIn("payload.username", admin_js)

    def test_python_sources_parse(self):
        for root in (CLICK_ROOT / "backend", AGENT_ROOT):
            for path in root.rglob("*.py"):
                ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


if __name__ == "__main__":
    unittest.main()
