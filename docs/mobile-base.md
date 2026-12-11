# Base di động: nạp firmware qua USB và theo dõi cổng nối tiếp

Mở `/mobile-base` bằng Chrome hoặc Edge trên máy tính qua HTTPS; localhost cũng
hoạt động. Quyền truy cập USB thuộc về máy chạy trình duyệt, nên máy chủ Connect
không cần trình điều khiển cổng nối tiếp hoặc dịch vụ phụ trợ cục bộ. Đóng các ứng
dụng khác đang giữ cổng trước khi kết nối. Chọn cổng USB sẽ mở màn hình theo dõi
nối tiếp ở 115200 baud. Màn hình hỗ trợ đổi baud, gửi lệnh ATG kết thúc bằng ký tự
xuống dòng, xóa nội dung và tải 1 MB nhật ký gần nhất.

Dựng dự án firmware `cors/geodetic/esp32`:

```sh
pio run -e tdm240x_dev_general
```

Chọn cùng lúc ba tệp từ `.pio/build/tdm240x_dev_general/`:

- `bootloader.bin`
- `partitions.bin`
- `firmware.bin`

Connect kiểm tra header ảnh ESP32, kích thước tệp và bố cục phân vùng theo cấu hình
TDM240x hiện tại trước khi cho phép nạp. Tệp được giữ trong bộ nhớ trình duyệt;
ứng dụng không tải firmware hoặc nhật ký nối tiếp lên máy chủ.

Trình nạp dùng `esptool-js` 0.7.1 của Espressif, được lưu tại `frontend/js/vendor/`
và phục vụ từ `/assets/vendor/` kèm giấy phép Apache 2.0. Bootloader được ghi vào
`0x1000`, bảng phân vùng vào `0x8000`, ứng dụng vào `0x10000`. Trình nạp vô hiệu hóa
lựa chọn OTA bằng cách ghi ảnh 8 KB đã xóa vào `0xe000`, để bootloader hiện có chọn
app0 ngay cả khi OTA trước đó đã chọn app1. Trình nạp không yêu cầu xóa toàn chip.
NVS tại `0x9000` và trạng thái agent tại `0x3d0000` nằm ngoài các vùng ghi. Nếu đổi
bố cục phân vùng, phải cập nhật cấu hình và kiểm tra việc giữ nguyên những vùng này.

Màn hình theo dõi giải phóng bộ đọc và cổng nối tiếp trước khi nạp. Ghi xong,
Connect yêu cầu reset phần cứng, đóng kết nối bootloader và mở lại màn hình theo
dõi. Ghi thành công không chứng minh firmware đã khởi động: cần xem nhật ký khởi
động và hoạt động thiết bị. Nếu không tự vào bootloader được, giữ BOOT trong lúc
kết nối; một số bo mạch còn cần RESET thủ công sau đó.

Kiểm tra header và phân vùng chỉ xác nhận định dạng tương thích, không xác nhận
nguồn firmware. Chọn toàn bộ ảnh từ cùng một bản dựng đáng tin cậy. Việc nạp USB
và khởi động thực tế vẫn cần được kiểm tra trên bo mạch đích.
