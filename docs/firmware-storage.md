# Lưu trữ firmware

Các bản phát hành ứng dụng Base 4G và Rover được lưu trong PostgreSQL, lần lượt ở
hai bảng `base_firmware_releases` và `rover_firmware_releases`. Mỗi phiên bản có
nội dung BIN dạng BYTEA, SHA-256, kích thước và thông tin tải lên riêng. Phiên bản
mới không ghi đè phiên bản cũ. Cần đưa cả hai bảng vào bản sao lưu DB. Truy vấn danh
sách không đọc dữ liệu nhị phân; khi tải từng phiên bản, backend đọc BIN từ DB.

Upload thủ công và đồng bộ GitHub đều ghi BIN ứng dụng trực tiếp vào DB.
`BASE_FIRMWARE_RELEASES_URL` và `ROVER_FIRMWARE_RELEASES_URL` quy định nguồn tải.
Bản Rover từ GitHub vẫn phải có manifest hợp lệ, kích thước và SHA-256 khớp nhau.
OTA Rover giữ BIN đọc từ DB trong bộ nhớ rồi gửi các khối MQTT theo thứ tự, không
tạo file firmware tạm. Cơ chế ký lệnh và kiểm tra ảnh firmware được giữ nguyên.

## Chuyển kho cũ sang DB

Khi khởi động, Connect nhập `latest.json` và `firmware.bin` Base cũ từ
`AITOGY_FIRMWARE_DIR`. Các file Base này được giữ lại để hỗ trợ khôi phục phiên bản
backend cũ. Những phiên bản đã bị ghi đè trước đây không thể khôi phục từ thư mục
này. Bootloader và bảng phân vùng dùng để nạp USB vẫn có đường dẫn tải tương thích.

Với Rover, backend quét mọi phiên bản trong `AITOGY_ROVER_FIRMWARE_DIR/releases`,
nhập BIN, commit giao dịch DB, đọc lại dữ liệu đã lưu và kiểm tra SHA-256 trước khi
xóa BIN nguồn. Checksum và kích thước trong metadata của bản mới nhất cũng được
kiểm tra nếu có. Các dấu `.deleted` cũ được chuyển thành dấu xóa trong DB.
Sau đó backend dọn các thư mục phiên bản đã trống và metadata mới nhất đã lỗi thời.
Upload mới, tải xuống, OTA và đồng bộ GitHub không dùng thư mục làm nguồn dự phòng.

Nếu bị gián đoạn, lần nhập tiếp theo sẽ tiếp tục an toàn: các phiên bản đã commit
không bị ghi lại; BIN chưa lưu hoặc chưa xác minh thành công vẫn nằm trên đĩa để
thử lại. Metadata hoặc checksum không hợp lệ sẽ dừng nhập, không xóa file nguồn.
Backend không truy cập theo liên kết tượng trưng hoặc thư mục không nhận diện được.
Khi triển khai, cần dừng các tiến trình backend cũ để tránh ghi file trong lúc nhập.

## Xóa phiên bản và quay lại backend cũ

Cả hai kho đều cho quản trị viên xóa phiên bản sau khi xác nhận. Thao tác này xóa
nội dung BIN khỏi DB, chỉ giữ dấu xóa nhỏ để đồng bộ hoặc bản sao thư mục cũ không
phục hồi phiên bản đó. Cần phát hành phiên bản mới thay vì dùng lại version đã xóa.
Phiên bản ngữ nghĩa cao nhất còn lại được chọn làm mặc định; với nhãn không theo
phiên bản ngữ nghĩa, hệ thống dùng thứ tự tải lên. Kho trống sẽ không có bản cập nhật.
Tiến trình đang gửi OTA Rover sẽ chặn xóa phiên bản nó đang gửi. Luồng OTA đã giữ
BIN trong bộ nhớ vẫn độc lập với thay đổi kho từ một tiến trình backend khác.

Có thể mở rộng schema bằng Alembic `0008_base_firmware_releases` và
`0009_rover_firmware_releases`, chạy `002_schema.sql`, hoặc dùng cấu hình tự tạo
schema hiện có.

Trước khi quay lại backend dùng file, cần xuất mỗi BIN Rover còn hiệu lực từ DB
về `releases/<version>/firmware.bin`, kiểm tra SHA-256 và tạo lại `latest.json` từ
metadata của phiên bản được chọn. Cũng cần xuất BIN Base mới nhất và metadata nếu
bản đó được tải lên sau khi chuyển Base sang DB. Dừng backend trong lúc xuất và
giữ bản sao lưu DB. Chỉ xóa bảng mới sau khi đã xác minh việc xuất và khôi phục;
hạ phiên bản schema sẽ xóa các BIN và dấu xóa đang lưu trong các bảng đó.
