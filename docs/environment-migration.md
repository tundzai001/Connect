# Đưa tệp cấu hình môi trường production ra khỏi Git

`aitogy.click/.env` từng được Git theo dõi và đã được loại khỏi kho mã. Các giá trị
vẫn còn trong lịch sử Git. Cần thay mọi thông tin xác thực còn hiệu lực từng lưu
ở đó, gồm bí mật của DB, xác thực, MQTT, agent và TURN. Phối hợp việc thay đổi với
các dịch vụ và agent liên quan.

Trước khi triển khai commit loại bỏ tệp này, sao lưu `.env` production ra ngoài
thư mục làm việc và giới hạn quyền truy cập. Triển khai commit rồi khôi phục tệp
trước khi chạy backend. Kiểm tra backend đọc đúng cấu hình và các dịch vụ phụ thuộc
vẫn xác thực được. Giữ bản sao lưu cho tới khi xác minh xong cả triển khai và thay
thông tin xác thực.

Lệnh chuẩn bị `git rm --cached` không xóa bản cục bộ; tuy nhiên, một lần cập nhật
Git sang commit xóa tệp có thể xóa bản đang được theo dõi. Không commit lại tệp đã
khôi phục. Khi cài mới, có thể bắt đầu từ `aitogy.click/.env.example` và cung cấp
bí mật thông qua hệ thống triển khai.
