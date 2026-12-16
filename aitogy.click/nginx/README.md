# Nginx cho connect.aitogy.com

Nginx chạy trên máy Windows production `aitogy.click`; đây không phải thành phần
của agent Linux hoặc dịch vụ đường hầm.

Nginx có ba nhiệm vụ:

1. kết thúc kết nối HTTPS bằng chứng chỉ Certbot;
2. chuyển tiếp lưu lượng HTTP/API thông thường tới `127.0.0.1:8002`;
3. chuyển tiếp `/ws/` cùng các header HTTP Upgrade để WebSocket của trình duyệt
   và agent tới được hệ thống điều khiển FastAPI.

Các tệp:

- `connect.aitogy.com.conf`: cấu hình máy chủ ảo để đưa vào `C:\nginx-1.28.0\conf\nginx.conf`;
- `apply-connect-config.ps1`: công cụ chạy một lần để thêm máy chủ ảo và tạo bản sao lưu;
- `certbot-deploy-hook.bat`: tải lại Nginx sau khi Certbot gia hạn chứng chỉ.

Luồng kết nối production:

```text
trình duyệt / agent → HTTPS connect.aitogy.com → Nginx → 127.0.0.1:8002 → FastAPI
agent → MQTT 45.117.179.125:1883
```
