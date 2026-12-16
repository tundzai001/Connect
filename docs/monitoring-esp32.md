# Monitoring

Trong **Thiết bị → Monitoring**, thiết bị được nhóm theo dự án và cụm đã gán trong Connect. Quản trị viên có thể mở nhóm **Chưa phân dự án** để gán thiết bị vào dự án và cụm.

Base GNSS cố định có danh sách riêng tại **Thiết bị → Base GNSS**. Base 4G thuộc mục **Base di động**.

Với Pi mới, khởi động agent đã cấu hình kết nối Connect. Trong **Dashboard → Pi / Linux chưa thiết lập**, chọn đúng ID đang kết nối, chọn **Base GNSS** hoặc **Monitoring**. Với Monitoring, chọn dự án và chọn thêm cụm nếu dự án đã có cụm. Bấm **Thiết lập** để Connect gửi thông tin ghép nối trực tiếp qua kênh điều khiển. Agent xác nhận xong thì thiết bị xuất hiện ở khu tương ứng.

Để chuyển một Pi đã ghép nối đang chạy agent quan trắc vào Monitoring, quản trị viên hệ thống mở mục **Nhãn** của thiết bị và thêm `device_type=environment_monitoring`. Giữ lại các nhãn đang có. Nếu chưa gán dự án, chuyển thiết bị từ **Chưa phân dự án** vào dự án hoặc cụm đích. Pi đã thiết lập có nút **Mở SSH** trong thẻ thiết bị.

## Rover

OTA sử dụng bản phát hành Rover mới nhất trong **Quản trị → Firmware**. Rover cần được thiết lập và kết nối MQTT. Connect chờ thiết bị xác nhận cài đặt trước khi báo thành công.

## Water Level

Firmware nằm trong dự án Water Level riêng, tại thư mục `esp32`. Build môi trường PlatformIO `esp32dev`. Có thể đặt macro chuỗi `WATER_LEVEL_VERSION` khi build để thiết bị báo phiên bản tương ứng.

1. Nạp firmware hỗ trợ OTA qua USB lần đầu. Dùng phân vùng có hai slot OTA như cấu hình PlatformIO mặc định của dự án.
2. Cho Water Level kết nối tới broker Connect đang nghe. Dùng lệnh serial `MQTT <host> <port>` nếu cần đổi broker. Khởi động lại để áp dụng. Firmware Water Level hiện dùng MQTT TCP.
3. Khi thiết bị xuất hiện trong Monitoring, quản trị viên hệ thống chọn **Sao chép khóa OTA**, rồi dán lệnh qua serial trên đúng thiết bị.
4. Sau heartbeat xác nhận OTA sẵn sàng, chọn **Cập nhật OTA** và tải lên `firmware.bin` dành cho Water Level.

Broker cần cho thiết bị phát `water_level/<id>/telemetry`, `water_level/<id>/monitoring` và `pi/devices/<id>/events`, đồng thời nhận `pi/devices/<id>/commands`. Cấp các quyền theo ID thiết bị. Gói lệnh OTA cần hỗ trợ bản tin MQTT trên 4 KiB.
