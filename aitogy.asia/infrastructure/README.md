# Hạ tầng truyền dữ liệu

Triển khai thư mục này lên `aitogy.asia` bằng Docker Compose:

- `turn/`: bộ chuyển tiếp STUN/TURN coturn.
- `docker-compose.yml`: khởi chạy coturn độc lập với máy chủ web.

Đường hầm shell dự phòng là kết nối WSS đã xác thực trên `connect.aitogy.com`;
máy này không cần thêm ứng dụng chuyển tiếp thứ hai.

MQTT đã được thiết lập tại `aitogy.asia:1883`; kho mã này chỉ sử dụng MQTT thông
qua thông tin xác thực trong `.env` của hệ thống điều khiển.

Thư mục bên cạnh `../agent` chứa mã nguồn và trình cài đặt agent Linux; đây không
phải dịch vụ chạy trong dự án Docker Compose này. Hệ thống điều khiển chạy trên
`connect.aitogy.com` và kết nối tới máy chủ này qua MQTT. Agent cũng kết nối trực
tiếp tới broker; WebSocket dự phòng và tín hiệu trình duyệt vẫn đi qua máy chủ
HTTPS của hệ thống điều khiển.

Thay mọi giá trị `REPLACE_*` và cài chứng chỉ TLS thật trước khi mở cổng dịch vụ.

```bash
cp turn/coturn.conf.example turn/coturn.conf
docker compose up -d
docker compose ps
```
