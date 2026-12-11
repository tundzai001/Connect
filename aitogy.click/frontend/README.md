# Frontend Aitogy Connect

Thư mục này chỉ chứa giao diện, được phục vụ bởi hệ thống điều khiển FastAPI.

- `index.html` là khung trang giới thiệu; nội dung được dựng bởi `js/landing.js`.
- `app.html` là khung bảng điều khiển sau đăng nhập; các mô-đun bảng điều khiển dựng danh sách thiết bị.
- `login.html` là khung trang đăng nhập.
- `css/dashboard/` chứa kiểu giao diện chia theo chức năng: bố cục, bảng thiết bị và hộp thoại terminal.
- `js/dashboard/` chứa các mô-đun API, trạng thái, hiển thị thiết bị, truyền dữ liệu shell và điểm khởi chạy.
- `css/`, `js/` và `assets/` là mã nguồn; không nhúng CSS hoặc xử lý nghiệp vụ trực tiếp vào HTML.
- `dist/` là thư mục duy nhất được công khai và được ánh xạ tới `/assets`.

Dựng lại các tệp công khai sau khi sửa mã nguồn giao diện:

```powershell
python aitogy.click/scripts/build_frontend.py
```

Agent Linux không chạy máy chủ phục vụ trình duyệt.
