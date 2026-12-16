# Monitoring ESP32

Trong **Thiết bị → Monitoring**, thiết bị được nhóm theo dự án và cụm đã gán trong Connect. Quản trị viên có thể mở nhóm **Chưa phân dự án** để gán thiết bị vào dự án và cụm.

## Rover

OTA sử dụng bản phát hành Rover mới nhất trong **Quản trị → Firmware**. Rover cần được thiết lập và kết nối MQTT. Connect chờ thiết bị xác nhận cài đặt trước khi báo thành công.

## Water Level

Firmware nằm trong thư mục `water_level/esp32`. Build môi trường PlatformIO `esp32dev`. Có thể đặt macro chuỗi `WATER_LEVEL_VERSION` khi build để thiết bị báo phiên bản tương ứng.

1. Nạp firmware hỗ trợ OTA qua USB lần đầu. Dùng phân vùng có hai slot OTA như cấu hình PlatformIO mặc định của dự án.
2. Cho Water Level kết nối tới broker Connect đang nghe. Dùng lệnh serial `MQTT <host> <port>` nếu cần đổi broker. Với broker yêu cầu đăng nhập, đặt thông tin riêng cho thiết bị qua serial bằng `MQTT AUTH <user> <pass>`. Khởi động lại để áp dụng. Firmware Water Level hiện dùng MQTT TCP.
3. Khi thiết bị xuất hiện trong Monitoring, quản trị viên hệ thống chọn **Sao chép khóa OTA**, rồi dán lệnh qua serial trên đúng thiết bị.
4. Sau heartbeat xác nhận OTA sẵn sàng, chọn **Cập nhật OTA** và tải lên `firmware.bin` dành cho Water Level.

Broker cần cho thiết bị phát `water_level/<id>/telemetry`, `water_level/<id>/monitoring` và `pi/devices/<id>/events`, đồng thời nhận `pi/devices/<id>/commands`. Cấp các quyền theo ID thiết bị. Gói lệnh OTA cần hỗ trợ bản tin MQTT trên 4 KiB.
