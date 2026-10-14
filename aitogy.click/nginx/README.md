# Nginx for connect.aitogy.com

Nginx runs on the Windows production host `aitogy.click`; it is not part of
the Linux agent and it is not the tunnel service.

It has three jobs:

1. terminate HTTPS using the Certbot certificate;
2. proxy normal HTTP/API traffic to `127.0.0.1:8002`;
3. proxy `/ws/` with the HTTP Upgrade headers so browser and agent WebSockets
   reach the FastAPI control plane.

Files:

- `connect.aitogy.com.conf`: virtual-host configuration to include in `C:\nginx-1.28.0\conf\nginx.conf`;
- `apply-connect-config.ps1`: one-time helper that inserts the virtual host and creates a backup;
- `certbot-deploy-hook.bat`: reloads Nginx after Certbot renews the certificate.

The production flow is:

```text
browser / agent → HTTPS connect.aitogy.com → Nginx → 127.0.0.1:8002 → FastAPI
agent → MQTT aitogy.asia:1883
```
