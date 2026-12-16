# Backend Aitogy Connect

Thư mục này chứa hệ thống điều khiển FastAPI phục vụ `connect.aitogy.com`.

- PostgreSQL lưu người dùng, thiết bị, lệnh và sự kiện của agent.
- MQTT tại `45.117.179.125` là kênh chính để điều khiển và truyền dữ liệu trạng thái.
- WebSocket là kênh dự phòng của agent và kênh trao đổi tín hiệu WebRTC.
- Trạng thái hiện diện được theo dõi theo từng agent; heartbeat quá hạn được xử lý trước khi gửi lệnh.
- Cấu hình ICE cho STUN/TURN được trả về cho phiên WebRTC của trình duyệt; dữ liệu shell không đi qua API HTTP.

Chạy cục bộ từ thư mục `aitogy.click` bằng `python -m backend`.
