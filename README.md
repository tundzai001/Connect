# Aitogy Connect

Hệ thống điều khiển tự triển khai cho thiết bị Linux, theo mô hình Raspberry Pi Connect.

## Phân chia thành phần khi vận hành

```text
Trình duyệt ── HTTPS / tín hiệu WebSocket ── connect.aitogy.com
                                             │
                                             ├── PostgreSQL: người dùng, thiết bị, lệnh, sự kiện
                                             ├── MQTT điều khiển/trạng thái chính ── 45.117.179.125
                                             └── STUN kết nối trực tiếp + TURN dự phòng ── 45.117.179.125

Agent Linux ── heartbeat/lệnh MQTT
            └─ điều khiển WebSocket + điểm kết nối shell WebRTC
```

`connect.aitogy.com` phục vụ giao diện và API FastAPI. `45.117.179.125` chứa hạ tầng
MQTT và TURN. Agent không chạy Flask, máy chủ web cục bộ, zrok, nginx hoặc đường
hầm công khai.

API production lắng nghe tại `127.0.0.1:8002`; cấu hình máy chủ proxy ngược HTTPS
hiện có của `connect.aitogy.com` trỏ tới cổng cục bộ này. Production chạy trực tiếp
bằng `server.py` trên máy chủ. Docker chỉ dùng cho hạ tầng truyền dữ liệu tại
`45.117.179.125`.

MQTT được chọn theo từng agent, không chỉ theo trạng thái broker: lệnh hoặc gói
tín hiệu chỉ dùng MQTT khi agent đó còn heartbeat MQTT mới. Nếu không, gói được
gửi qua WebSocket đã xác thực của agent. Cách này tránh việc broker còn kết nối
che khuất thiết bị đã mất kết nối.

## Đăng ký agent

Agent tự tạo và lưu ID thiết bị ổn định. Để đăng ký không cần thao tác trực tiếp
trên giao diện thiết bị, chọn **Ghép nối agent** trên bảng điều khiển, chép lệnh
dùng một lần sang Pi rồi khởi động lại `agent_connect`. Agent gọi
`POST /api/devices/register`, nhận token thiết bị ngẫu nhiên cùng khóa lệnh suy ra
riêng cho thiết bị, lưu vào các tệp riêng có quyền 600 (`/agent_connect/device.token`
và `command.key`), rồi khởi chạy MQTT cùng WSS dự phòng đã xác thực. Metadata dễ
đọc nằm trong `agent.json`; khởi động lại dịch vụ dùng lại các tệp này, không cấp
thông tin xác thực mới. Token ghép nối chỉ dùng một lần và không được lưu dưới
dạng rõ trong PostgreSQL. Với agent đã kết nối nhưng chưa thiết lập, thao tác
**Thiết lập agent** thực hiện cùng quy trình trao đổi thông tin xác thực qua MQTT.

## Khởi chạy ứng dụng web Click

Cần Python 3.11+ và PostgreSQL.

```bash
cd aitogy.click
python -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
cp .env.example .env
python -m alembic -c backend/alembic.ini upgrade head
python server.py
```

Trên Windows PowerShell:

```powershell
Set-Location aitogy.click
.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
Copy-Item .env.example .env
python -m alembic -c backend/alembic.ini upgrade head
python server.py
```

`python -m backend` có tác dụng tương đương. Giao diện được phục vụ tại
`http://127.0.0.1:8002`. Xác thực bật mặc định. Cần đặt `JWT_SECRET` ở production.
Lần khởi động đầu tạo quản trị viên khởi tạo trong PostgreSQL khi đã cấu hình
`BOOTSTRAP_ADMIN_USERNAME` và `BOOTSTRAP_ADMIN_PASSWORD`. Vẫn chấp nhận
`BOOTSTRAP_ADMIN_EMAIL` làm tên cấu hình tương thích cũ. Dùng mật khẩu riêng biệt
và thay ngay nếu mật khẩu từng bị lộ.

## PostgreSQL với pgAdmin

Mở [`aitogy.click/backend/sql/001_create_database.sql`](aitogy.click/backend/sql/001_create_database.sql)
khi đang kết nối tới DB quản trị và chạy tệp này. Sau đó kết nối lại pgAdmin tới
DB `aitogy` và chạy [`aitogy.click/backend/sql/002_schema.sql`](aitogy.click/backend/sql/002_schema.sql).
Thay mọi mật khẩu mẫu trước khi thực thi. Đưa chuỗi kết nối nhận được vào `.env`
với tên `DATABASE_URL`.

Ở production, đặt `ENVIRONMENT=production`. Chạy Alembic trước khi khởi động server.
Server kiểm tra revision khi khởi động và báo lỗi nếu DB chưa cập nhật.
Nếu khởi tạo qua pgAdmin, tệp SQL ghi
revision `0006_base_permissions` cho DB mới và các revision cũ đã nhận diện; không
thay đổi revision chưa biết.

Sau khi cập nhật backend, chạy `python -m alembic -c backend/alembic.ini upgrade head`
từ thư mục `aitogy.click` với cùng `DATABASE_URL` của dịch vụ. Các revision
`0008_base_firmware_releases` và `0009_rover_firmware_releases` tạo kho firmware
cho Base và Rover. Revision `0010_pairing_device_type` lưu vai trò Pi trong token.
Revision `0011_direct_device_project` hỗ trợ thiết bị thuộc dự án không có cụm.
Có thể kiểm tra revision bằng
`python -m alembic -c backend/alembic.ini current`.

Backend tắt chế độ Quick Edit của bảng điều khiển Windows khi khởi động để việc
chọn văn bản trong CMD không làm máy chủ tạm dừng. Nhật ký có xoay vòng được ghi
vào `logs/server.log`.

Toàn bộ cấu hình backend nằm trong `aitogy.click/.env.example`.
`AGENT_VERSION=1.2.8` là phiên bản agent yêu cầu để đồng bộ. Thăm dò bảng điều
khiển thành công mặc định không ghi nhật ký; lỗi và thao tác điều khiển vẫn hiển
thị. Đặt `ACCESS_LOG_POLLING_ENABLED=true` để xem lưu lượng thăm dò, hoặc
`ACCESS_LOG_ENABLED=false` để tắt toàn bộ nhật ký truy cập HTTP. `LOG_LEVEL=info`
điều khiển mức chi tiết nhật ký ứng dụng; `LOG_USE_COLORS=false` tránh mã ANSI trong
Windows CMD. Khởi động lại backend sau khi sửa `.env`.

Để tiến trình tiếp tục chạy sau khi phiên đăng nhập Windows đóng, dùng Task
Scheduler với `.venv\Scripts\python.exe`, đối số `server.py` và thư mục gốc kho mã
ở ô `Start in`. Ứng dụng đọc `.env` từ thư mục gốc đó.

Xem cách lưu BIN theo phiên bản, nhập kho cũ vào DB và khôi phục tại
[Hướng dẫn lưu trữ firmware](docs/firmware-storage.md).

## Cổng mạng

`connect.aitogy.com` dùng [`aitogy.click/nginx/connect.aitogy.com.conf`](aitogy.click/nginx/connect.aitogy.com.conf)
và chuyển tiếp cả HTTP lẫn WebSocket tới `127.0.0.1:8002`.

- `aitogy.click`: mở TCP `80`, `443`; chỉ cho `8002` lắng nghe trên loopback.
- Kết nối đi từ `aitogy.click`: cho phép TCP `1883` tới `45.117.179.125` để dùng MQTT.
- `45.117.179.125`: mở TCP `1883`, TCP/UDP `3478`, TCP `5349` và dải cổng chuyển tiếp
  UDP của coturn `49152-65535`. Cổng `5349` chỉ cần khi bật TURN qua TLS.
  Cấu hình mặc định dùng TURN UDP/TCP qua `3478`. Muốn dùng `turns:` qua địa chỉ IP,
  chứng chỉ máy chủ phải có địa chỉ IP đó trong Subject Alternative Name.

Agent kết nối tới `45.117.179.125:1883` để dùng MQTT và tới
`wss://connect.aitogy.com/ws/agent/...` để dự phòng và trao đổi tín hiệu. Trình duyệt
và agent thử WebRTC trực tiếp trước, sau đó dùng TURN tại `45.117.179.125`; nếu ICE
vẫn thất bại, shell chuyển sang đường hầm WSS đã xác thực trên Connect.

## Khởi chạy hạ tầng truyền dữ liệu trên 45.117.179.125

Broker MQTT tại cổng `1883` đã được thiết lập và không được tạo thêm ở đây.
Chỉ khởi chạy coturn từ thư mục hạ tầng:

```bash
cd 45.117.179.125/infrastructure
cp turn/coturn.conf.example turn/coturn.conf
# Đặt bí mật TURN, IP công khai và chứng chỉ TLS trước khi khởi chạy.
docker compose up -d
docker compose ps
```

Dịch vụ Compose dùng mạng của máy chủ cho dải UDP chuyển tiếp TURN và cấu hình
`restart: unless-stopped`. Dịch vụ không phụ thuộc tiến trình web Click nên máy
chủ web gặp sự cố không làm container Asia dừng.

## Agent Linux

Tập lệnh cài đặt chạy mã từ thư mục chứa kho agent đã sao chép, tạo môi trường ảo
ở đó, cài thư viện Python và tạo/khởi chạy dịch vụ đơn giản `agent_connect.service`.
Trạng thái vận hành tách riêng tại `/agent_connect`. `credentials.json` là gói
thông tin xác thực riêng tư, được cập nhật nguyên tử; `agent.json`, `device.token`
và `command.key` vẫn là bản sao tương thích. `commands.json` lưu ý định và kết quả
lệnh với số lượng giới hạn; `pairing.token` được dùng một lần khi đăng ký. Khi
nâng cấp, tập lệnh chép thư mục trạng thái `/var/lib/agent_connect` hiện có sang
`/agent_connect` một lần để thiết bị giữ nguyên thông tin xác thực.

Phiên bản phát hành tại thiết bị được khai báo trực tiếp trong `agent/agent.py`
là `AGENT_VERSION = "1.2.8"` và được báo trong dữ liệu kiểm kê cùng heartbeat.
Biến môi trường không thể ghi đè phiên bản này. Muốn triển khai phiên bản mới,
cập nhật mã nguồn và khởi động lại `agent_connect` trên từng thiết bị.

Đặt `AITOGY_MQTT_PASSWORD` trong `/etc/agent_connect.env` trước khi chạy dịch vụ.
Trình cài đặt đọc tệp này; giữ tệp ngoài kho mã và giới hạn quyền bằng
`sudo chmod 600 /etc/agent_connect.env`.

Kết nối WebSocket của agent tới máy từ xa bắt buộc dùng WSS. WS không mã hóa vẫn
được dùng trên loopback để phát triển cục bộ. Hệ thống cũ cần WebSocket LAN không
mã hóa có thể tạm đặt `AITOGY_ALLOW_INSECURE_WS=true` trong môi trường agent khi
chuyển sang WSS; cách này làm token thiết bị lộ trên mạng. Khởi động lại agent
sau khi sửa môi trường.

```bash
cd agent
sudo bash setup-service.sh
sudo journalctl -u agent_connect -f
```

Sau khi cài đặt, hai thư mục có vai trò riêng. Đường dẫn mã là thư mục được tạo
bởi `git clone`:

```bash
git clone https://github.com/tundzai001/Connect.git

cd Connect/agent                # agent.py, requirements.txt, venv
cd /agent_connect                # agent.json, device.token, command.key
```

Lệnh ghép nối ghi `/var/lib/agent_connect/pairing.token`, sửa chủ sở hữu và quyền,
rồi khởi động lại dịch vụ. Agent xóa tệp đó sau khi đăng ký thành công.

Dịch vụ chạy trực tiếp từ thư mục agent. Agent suy ra ID thiết bị ổn định từ danh
tính máy Linux và lưu metadata cùng thông tin xác thực trong
`/var/lib/agent_connect`. MQTT truyền heartbeat, dữ liệu kiểm kê và lệnh;
WebSocket luôn sẵn để dự phòng/trao đổi tín hiệu; shell tương tác được thương
lượng qua WebRTC và chỉ dùng TURN khi kết nối trực tiếp thất bại.

## Cấu trúc dự án

```text
aitogy.click/server.py                    điểm khởi chạy production trực tiếp
aitogy.click/backend/control_plane/       FastAPI, PostgreSQL, MQTT và tín hiệu kết nối
aitogy.click/backend/sql/                 SQL khởi tạo qua pgAdmin
aitogy.click/frontend/index.html         khung trang giới thiệu, nguồn dựng công khai
aitogy.click/frontend/app.html           khung bảng điều khiển đã xác thực
aitogy.click/frontend/login.html         khung trang đăng nhập
  aitogy.click/frontend/css/               mã nguồn kiểu giao diện, bảng điều khiển ở css/dashboard
  aitogy.click/frontend/js/                mã nguồn giao diện, bảng điều khiển ở js/dashboard
aitogy.click/frontend/assets/            nguồn hình vector và đa phương tiện
aitogy.click/frontend/dist/              tài nguyên duy nhất công khai cho trình duyệt (/assets)
aitogy.click/scripts/build_frontend.py   bước dựng/sao chép tài nguyên công khai
agent/agent.py                            chương trình agent Linux trong một tệp
agent/requirements.txt                    thư viện Python riêng cho agent
agent/setup-service.sh                    tạo agent_connect.service
aitogy.click/nginx/                      proxy ngược HTTPS và móc triển khai Certbot
45.117.179.125/infrastructure/turn/         cấu hình STUN/TURN
45.117.179.125/infrastructure/docker-compose.yml  môi trường Docker Asia
tests/                                    kiểm tra hợp đồng kiến trúc
```
