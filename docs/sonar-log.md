# Nhật ký quyết định Sonar

Đối chiếu trạng thái SonarCloud ngày 14/11/2026. Danh sách ghi các quyết định đang có hiệu lực, không gồm vấn đề đã sửa hoặc đã mở lại.

Dự án: `tundzai001_Connect`. Các quyết định có thể xem lại nếu code hoặc yêu cầu thay đổi. Vấn đề thăm dò định kỳ có mã mới sau khi chuyển file API; mã cũ là `AaHVdMDfZOqweJPoi9LO`.

## Đã chấp nhận (16)

| Vấn đề | Quy tắc | Tệp | Lý do |
| --- | --- | --- | --- |
| `AaHVdMF4ZOqweJPoi9Na` | `css:S9423` | `aitogy.click/frontend/css/tokens.css` | Ưu tiên giảm chuyển động cần ghi đè animation, transition hoặc cuộn của component. |
| `AaHVdMF4ZOqweJPoi9Nb` | `css:S9423` | `aitogy.click/frontend/css/tokens.css` | Ưu tiên giảm chuyển động cần ghi đè animation, transition hoặc cuộn của component. |
| `AaHVdMF4ZOqweJPoi9Nc` | `css:S9423` | `aitogy.click/frontend/css/tokens.css` | Ưu tiên giảm chuyển động cần ghi đè animation, transition hoặc cuộn của component. |
| `AaHVdMFWZOqweJPoi9MA` | `css:S9423` | `aitogy.click/frontend/css/landing.css` | Ưu tiên giảm chuyển động cần ghi đè animation, transition hoặc cuộn của component. |
| `AaHVdMFWZOqweJPoi9MB` | `css:S9423` | `aitogy.click/frontend/css/landing.css` | Ưu tiên giảm chuyển động cần ghi đè animation, transition hoặc cuộn của component. |
| `AaHVdMFWZOqweJPoi9MC` | `css:S9423` | `aitogy.click/frontend/css/landing.css` | Ưu tiên giảm chuyển động cần ghi đè animation, transition hoặc cuộn của component. |
| `AaHVdMFzZOqweJPoi9NZ` | `css:S9423` | `aitogy.click/frontend/css/theme-transition.css` | Ưu tiên giảm chuyển động cần ghi đè animation, transition hoặc cuộn của component. |
| `AaHVdMF9ZOqweJPoi9Nd` | `css:S9423` | `aitogy.click/frontend/css/public-header.css` | Ưu tiên giảm chuyển động cần ghi đè animation, transition hoặc cuộn của component. |
| `AaHVdMFWZOqweJPoi9L8` | `css:S9423` | `aitogy.click/frontend/css/landing.css` | Thuộc tính hidden phải ghi đè các quy tắc display của component. |
| `AaHYEDlKJGibiNvJ9iXV` | `javascript:S9382` | `aitogy.click/frontend/js/api.js` | Polling cần chờ tuần tự giữa các yêu cầu và dừng theo deadline. |
| `AaGk3F-SRvGsExkk6sl1` | `python:S5332` | `agent/agent.py` | WSS là mặc định; WS chỉ cho loopback hoặc LAN khi bật tùy chọn tương thích. Tùy chọn LAN không mã hóa. |
| `AaHVdMEqZOqweJPoi9Ly` | `javascript:S1874` | `aitogy.click/frontend/js/dashboard/mobile-base.js` | Giữ returnValue để trình duyệt cũ vẫn hiện cảnh báo trước khi rời trang lúc đang nạp. |
| `AaHVdMHZZOqweJPoi9O7` | `plsql:S1192` | `aitogy.click/backend/sql/002_schema.sql` | Giá trị mặc định phải xuất hiện trong từng định nghĩa cột của SQL schema độc lập. |
| `AaHVdMGxZOqweJPoi9OG` | `python:S7503` | `aitogy.click/backend/control_plane/mqtt_control.py` | Giữ giao diện async cho vòng đời dịch vụ; Paho tự quản lý vòng lặp của nó. |
| `AaHVdMGxZOqweJPoi9OH` | `python:S7503` | `aitogy.click/backend/control_plane/mqtt_control.py` | Giữ giao diện async cho vòng đời dịch vụ; Paho tự quản lý vòng lặp của nó. |
| `AaHVdMGxZOqweJPoi9OI` | `python:S7503` | `aitogy.click/backend/control_plane/mqtt_control.py` | Giữ giao diện async của transport cho các caller gửi lệnh và tín hiệu. |

## Cảnh báo nhận diện sai (21)

| Vấn đề | Quy tắc | Tệp | Lý do |
| --- | --- | --- | --- |
| `AaGk3F9dRvGsExkk6slY` | `jssecurity:S8475` | `aitogy.click/frontend/js/dashboard/shell-window.js` | Dữ liệu cache chỉ nhận từ cửa sổ cùng nguồn; nội dung được hiển thị bằng textContent và server kiểm tra quyền. |
| `AaGk3F9WRvGsExkk6slS` | `jssecurity:S8475` | `aitogy.click/frontend/js/dashboard/shell.js` | ID được mã hóa trong URL; tên được hiển thị bằng textContent và server kiểm tra quyền thiết bị. |
| `AaGk3F-SRvGsExkk6sl0` | `python:S4790` | `agent/agent.py` | HMAC-SHA1 là một phần giao thức xác thực TURN REST của coturn. |
| `AaGk3F7dRvGsExkk6slN` | `python:S4790` | `aitogy.click/backend/control_plane/turn.py` | HMAC-SHA1 là một phần giao thức xác thực TURN REST của coturn. |
| `AaGk3F9DRvGsExkk6slO` | `pythonsecurity:S5145` | `aitogy.click/backend/control_plane/main.py` | Giá trị log dùng định dạng repr của Python, escape ký tự xuống dòng và carriage return. |
| `AaHVo9PfEEwCT0fbV5iu` | `python:S8415` | `aitogy.click/backend/control_plane/main.py` | Sonar trỏ vào hàm dùng chung, không phải route; các route HTTP gọi hàm đã khai báo mã lỗi tương ứng trong OpenAPI. |
| `AaHVo9PfEEwCT0fbV5it` | `python:S8415` | `aitogy.click/backend/control_plane/main.py` | Sonar trỏ vào hàm dùng chung, không phải route; các route HTTP gọi hàm đã khai báo mã lỗi tương ứng trong OpenAPI. |
| `AaHVo9RPEEwCT0fbV5iw` | `python:S8415` | `aitogy.click/backend/control_plane/workspace_routes.py` | Sonar trỏ vào hàm dùng chung, không phải route; các route HTTP gọi hàm đã khai báo mã lỗi tương ứng trong OpenAPI. |
| `AaHVo9RPEEwCT0fbV5ix` | `python:S8415` | `aitogy.click/backend/control_plane/workspace_routes.py` | Sonar trỏ vào hàm dùng chung, không phải route; các route HTTP gọi hàm đã khai báo mã lỗi tương ứng trong OpenAPI. |
| `AaHVdMGeZOqweJPoi9N6` | `python:S8415` | `aitogy.click/backend/control_plane/main.py` | Sonar trỏ vào hàm dùng chung, không phải route; các route HTTP gọi hàm đã khai báo mã lỗi tương ứng trong OpenAPI. |
| `AaHVdMGeZOqweJPoi9N8` | `python:S8415` | `aitogy.click/backend/control_plane/main.py` | Sonar trỏ vào hàm dùng chung, không phải route; các route HTTP gọi hàm đã khai báo mã lỗi tương ứng trong OpenAPI. |
| `AaHVdMGeZOqweJPoi9Nw` | `python:S8415` | `aitogy.click/backend/control_plane/main.py` | Sonar trỏ vào hàm dùng chung, không phải route; các route HTTP gọi hàm đã khai báo mã lỗi tương ứng trong OpenAPI. |
| `AaHVdMG4ZOqweJPoi9ON` | `python:S8415` | `aitogy.click/backend/control_plane/workspace_routes.py` | Sonar trỏ vào hàm dùng chung, không phải route; các route HTTP gọi hàm đã khai báo mã lỗi tương ứng trong OpenAPI. |
| `AaHVdMG4ZOqweJPoi9OW` | `python:S8415` | `aitogy.click/backend/control_plane/workspace_routes.py` | Sonar trỏ vào hàm dùng chung, không phải route; các route HTTP gọi hàm đã khai báo mã lỗi tương ứng trong OpenAPI. |
| `AaHVdMG4ZOqweJPoi9OV` | `python:S8415` | `aitogy.click/backend/control_plane/workspace_routes.py` | Sonar trỏ vào hàm dùng chung, không phải route; các route HTTP gọi hàm đã khai báo mã lỗi tương ứng trong OpenAPI. |
| `AaHVdMG4ZOqweJPoi9OO` | `python:S8415` | `aitogy.click/backend/control_plane/workspace_routes.py` | Sonar trỏ vào hàm dùng chung, không phải route; các route HTTP gọi hàm đã khai báo mã lỗi tương ứng trong OpenAPI. |
| `AaHVdMG4ZOqweJPoi9OQ` | `python:S8415` | `aitogy.click/backend/control_plane/workspace_routes.py` | Sonar trỏ vào hàm dùng chung, không phải route; các route HTTP gọi hàm đã khai báo mã lỗi tương ứng trong OpenAPI. |
| `AaHVdMG4ZOqweJPoi9OS` | `python:S8415` | `aitogy.click/backend/control_plane/workspace_routes.py` | Sonar trỏ vào hàm dùng chung, không phải route; các route HTTP gọi hàm đã khai báo mã lỗi tương ứng trong OpenAPI. |
| `AaHVdMG4ZOqweJPoi9Ob` | `python:S8415` | `aitogy.click/backend/control_plane/workspace_routes.py` | Sonar trỏ vào hàm dùng chung, không phải route; các route HTTP gọi hàm đã khai báo mã lỗi tương ứng trong OpenAPI. |
| `AaHVdMG4ZOqweJPoi9Oc` | `python:S8415` | `aitogy.click/backend/control_plane/workspace_routes.py` | Sonar trỏ vào hàm dùng chung, không phải route; các route HTTP gọi hàm đã khai báo mã lỗi tương ứng trong OpenAPI. |
| `AaHVdMFJZOqweJPoi9L3` | `javascript:S2486` | `aitogy.click/frontend/js/landing-3d.js` | Khối catch đã giải thích việc bỏ qua WebGL không khả dụng để phần còn lại của trang hoạt động. |

## Đã mở lại

Sáu vấn đề độ phức tạp đã được mở lại theo yêu cầu tách hàm; chúng không nằm trong danh sách đã chấp nhận.

- `AaHVdMEAZOqweJPoi9LU` — `aitogy.click/frontend/js/dashboard/main.js`
- `AaHVdMEbZOqweJPoi9Lq` — `aitogy.click/frontend/js/dashboard/admin.js`
- `AaHVdMG4ZOqweJPoi9OL` — `aitogy.click/backend/control_plane/workspace_routes.py`
- `AaHVdMGeZOqweJPoi9Nn` — `aitogy.click/backend/control_plane/main.py`
- `AaHVdMH7ZOqweJPoi9PL` — `agent/agent.py`
- `AaHVdMHlZOqweJPoi9O_` — `aitogy.click/scripts/generate_blender_connect.py`
