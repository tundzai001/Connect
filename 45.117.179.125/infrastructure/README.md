# Hạ tầng truyền dữ liệu

Triển khai thư mục này lên `45.117.179.125` bằng Docker Compose:

- `turn/`: bộ chuyển tiếp STUN/TURN coturn.
- `docker-compose.yml`: khởi chạy coturn độc lập với máy chủ web.

Đường hầm shell dự phòng là kết nối WSS đã xác thực trên `connect.aitogy.com`;
máy này không cần thêm ứng dụng chuyển tiếp thứ hai.

MQTT đã được thiết lập tại `45.117.179.125:1883`; kho mã này chỉ sử dụng MQTT thông
qua thông tin xác thực trong `.env` của hệ thống điều khiển.

Thư mục bên cạnh `../agent` chứa mã nguồn và trình cài đặt agent Linux; đây không
phải dịch vụ chạy trong dự án Docker Compose này. Hệ thống điều khiển chạy trên
`connect.aitogy.com` và kết nối tới máy chủ này qua MQTT. Agent cũng kết nối trực
tiếp tới broker; WebSocket dự phòng và tín hiệu trình duyệt vẫn đi qua máy chủ
HTTPS của hệ thống điều khiển.

Thay mọi giá trị `REPLACE_*`. Cấu hình mặc định ưu tiên TURN TLS qua TCP `5349`,
cùng các URL STUN/TURN qua cổng `3478`. Cài chứng chỉ có IP đó trong Subject Alternative Name.
Hook triển khai chứng chỉ lấy đường dẫn từ `RENEWED_LINEAGE` do Certbot cung cấp.

```bash
cp turn/coturn.conf.example turn/coturn.conf
docker compose up -d
docker compose ps
```
