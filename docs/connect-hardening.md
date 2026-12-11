# Rà soát độ tin cậy và phân quyền Connect

## Các thay đổi

- Hạ quyền thành viên, gỡ quyền shell và xóa thành viên sẽ thu hồi quyền đã cấp
  cho trình duyệt, không xóa thông tin xác thực của agent. Gỡ liên kết hoặc xóa
  dự án/cụm vẫn giữ cơ chế thu hồi thiết bị hiện có.
- Thành viên phải được cấp quyền shell rõ ràng để nhận quyền và mở kết nối shell.
  Chủ dự án và quản trị viên giữ quyền truy cập; người chỉ xem không được mở shell.
  Shell chạy dưới tài khoản dịch vụ agent đã cấu hình.
- Endpoint lệnh chung chỉ chấp nhận `ping`, `agent.info` và `system.info`.
  Đổi tên, thiết lập, thu hồi và trao đổi tín hiệu dùng thao tác chuyên biệt cùng
  kiểm tra quyền tương ứng.
- Đổi tên chỉ hoàn tất sau khi agent xác nhận. Gửi thất bại không đổi tên bản ghi
  DB trước. Giao diện giữ dữ liệu nhập và báo lỗi thay vì đóng ngay hộp thoại.
- Bỏ qua kết quả lệnh không rõ nguồn, sai thiết bị hoặc lặp lại khi đã kết thúc.
  Phát lại ACK tên cũ không thể ghi đè lần đổi tên mới đã hoàn tất. Cập nhật kết
  quả khóa dòng lệnh; thành công yêu cầu `ok: true`.
- Thay kết nối WebSocket sẽ dừng phiên agent trước mà không xóa thông tin xác
  thực. Hủy kết nối sẽ chờ cả hai tác vụ I/O socket kết thúc. Agent vẫn tắt được
  khi chưa khởi chạy tác vụ WebSocket.
- Hàng đợi WebSocket và MQTT giới hạn 256 thông điệp. Hàng đợi socket backend đầy
  sẽ từ chối lưu lượng thêm; thông điệp ngắt kết nối được ưu tiên. Đầu ra socket
  của agent điều tiết theo khả năng tiếp nhận của bên nhận.
- Lỗi trước thời điểm công bố trạng thái chính thức sẽ trả lệnh thất bại và khôi
  phục tên cùng thông tin xác thực trong bộ nhớ. Lỗi fsync sau công bố giữ trạng
  thái chờ tới khi xác nhận được thế hệ dữ liệu đã lưu bền vững. Thu hồi thông tin
  xác thực vẫn đóng phiên nếu cập nhật đĩa thất bại. Lỗi đĩa hoặc quyền cần người
  vận hành can thiệp.
- Các điều khiển phân quyền khôi phục giá trị cũ sau khi lưu thất bại và hiển thị
  lỗi hỗ trợ khả năng tiếp cận. Phản hồi danh sách thiết bị cũ không ghi đè kết quả
  lọc mới. Tab trình duyệt bị ẩn sẽ dừng thăm dò định kỳ.
- Lưới trang quản trị chuyển thành một cột trên màn hình hẹp.

## Kiểm tra

Chạy sau khi cài các thư viện phụ thuộc của backend và agent:

```sh
python -m unittest discover -s tests
node --test tests/test_dashboard_*.mjs
python aitogy.click/scripts/build_frontend.py
```

Kiểm tra trình duyệt đã thử lỗi/thử lại khi đổi tên và phân quyền với API mô phỏng,
gồm khung nhìn rộng 375 px và chế độ giảm chuyển động. Những kiểm tra này không
thay đổi người dùng, quyền hoặc thiết bị production.

## Khả năng phục hồi bổ sung trong agent 1.2.8

- Thiết lập khóa dòng thiết bị PostgreSQL và commit hash token cùng lệnh trong
  một giao dịch. Các yêu cầu cùng tên đồng thời dùng lại lệnh đang xử lý; tên
  xung đột nhận HTTP 409. ID yêu cầu từ máy khách cũng dùng lại lệnh gốc sau khi
  mất phản hồi hoặc backend khởi động lại.
- Đăng ký bằng token ghép nối suy ra thông tin xác thực ổn định theo token và
  thiết bị. Thử lại sau mất phản hồi trả về thông tin gốc trong thời gian token
  còn hiệu lực; không thể nhận thiết bị khác hoặc phục hồi thông tin đã thu hồi.
  Ghép nối không ghi đè lượt kích hoạt đang chạy từ giao diện. Tạo thiết bị ở lần
  kết nối đầu dùng thao tác thêm-hoặc-cập-nhật của PostgreSQL.
- Agent thử lại lỗi ghép nối tạm thời mà không chặn khởi động MQTT. Lưu thất bại
  giữ token ghép nối để thử lại; token sai hoặc hết hạn dừng thử tự động và cần
  token mới.
- Giao diện lưu ID yêu cầu vào bộ nhớ phiên trước khi POST. Tải lại tab sẽ tiếp
  tục yêu cầu đó. Gửi thất bại tạm thời thử lại lệnh gốc thay vì đổi thông tin
  xác thực.
- Kết quả lệnh được lưu bền vững trước khi gửi ACK. Kết nối lại MQTT/WebSocket
  phát lại kết quả đã lưu, kể cả sau khởi động lại hoặc lệnh hết hạn. Các lần gửi
  lặp được xử lý tuần tự trên agent và trả kết quả đã lưu, không lặp hành động.
  Nhật ký giữ 512 mục.
- Ý định lệnh đã xác thực được lưu trước khi thực thi. Nếu sập sau khi commit
  tên/thông tin xác thực nhưng trước khi lưu kết quả, agent tự phục hồi khi kết
  nối lại bằng cách đối chiếu trạng thái đã lưu với ý định ban đầu. Hành động bị
  gián đoạn chưa rõ kết quả sẽ báo không xác định, không tự thực thi lại.
- `credentials.json` commit danh tính, tên và cả hai thông tin xác thực một cách
  nguyên tử, dùng quyền riêng tư và fsync. Lỗi bản sao tương thích không vô hiệu
  hóa commit chính thức đã thành công. Gói thông tin hoặc nhật ký không đọc được
  sẽ từ chối hoạt động thay vì tin bí mật cũ hoặc quên ID.
- ACK thiết lập từ thế hệ cũ và heartbeat sai thông tin xác thực không thể kích
  hoạt yêu cầu mới hơn. Tên được cập nhật từ ACK kích hoạt thành công.

## Kiểm tra tích hợp

`tests/test_provision_postgres.py` chỉ chạy khi được cấp rõ ràng một DB PostgreSQL
biệt lập có tên kết thúc bằng `_connect_test`:

```sh
CONNECT_TEST_DATABASE_URL=postgresql+asyncpg://USER@127.0.0.1:PORT/DB_connect_test \
  python -m unittest discover -s tests
```

Kiểm tra trên PostgreSQL thật bao gồm 20 yêu cầu đồng thời, mất phản hồi, tên xung
đột, hủy sau commit, gửi thất bại, hoàn tác thêm bản ghi thất bại, backend khởi
động lại, từ chối ACK/heartbeat cũ, phục hồi ACK sau khi agent khởi động lại và
lệnh hết hạn, mất phản hồi token ghép nối và thử lại, xung đột ghép nối với kích
hoạt, và kết nối đầu đồng thời. Kiểm tra trình duyệt còn bao gồm mất phản hồi
POST, tải lại trang và thử lại bằng cùng ID yêu cầu.

## Triển khai và quay lại phiên bản cũ

Cập nhật backend và agent lên 1.2.8. Nhật ký lệnh chỉ có ID và tệp xác thực cũ tự
chuyển đổi mà không đổi danh tính thiết bị. Backend có thể nhận thông điệp agent
cũ trong giai đoạn triển khai; phát lại kết quả cần agent mới.

Agent mới luôn đọc `credentials.json` khi có tệp này. Trước khi hạ phiên bản,
dừng dịch vụ, kiểm tra/xuất gói thông tin sang các tệp xác thực cũ và `agent.json`,
rồi xuất ID nhật ký sang danh sách JSON định dạng cũ. Không chạy chương trình cũ
trực tiếp với nhật ký phiên bản 2. Giữ bản sao lưu riêng tư của toàn bộ thư mục
trạng thái; không in thông tin xác thực vào nhật ký.

## Kiểm tra khi triển khai

ACL của broker, hành vi khi mất điện thật, tải của toàn bộ thiết bị, và thời hạn
lưu dữ liệu trạng thái/nhật ký kiểm toán vẫn cần xác minh ở môi trường triển khai.
Cổng 1883 vẫn là kênh đã cấu hình. Bộ quản lý WebSocket vẫn chỉ nằm trong một tiến
trình backend. Các kiểm tra môi trường này khác với kiểm tra hồi quy phục hồi ở
trên; tài liệu này không khẳng định đã thực hiện triển khai.
