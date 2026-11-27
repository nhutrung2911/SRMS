# SRMS - FastAPI Backend (Python)

Backend mới thay thế Laravel cho hệ thống **Smart Revenue Management System (SRMS)**, xây dựng trên nền tảng **FastAPI** và **Python 3.14**.

---

## 🌟 Điểm nổi bật
- **Tốc độ cao & Bất đồng bộ (Async)**: Xử lý nhanh gấp 3–5 lần so với PHP truyền thống.
- **Tương thích 100% dữ liệu cũ**: Kết nối trực tiếp vào MySQL `srms`, sử dụng nguyên vẹn mật khẩu và dữ liệu sẵn có.
- **Bảo mật & Phân quyền chuẩn 5 Role**:
  - `admin`: Toàn quyền hệ thống.
  - `director`: Xem toàn bộ Analytics, Dashboard, Activity Logs (chỉ xem, không sửa dữ liệu).
  - `manager`: Hủy/Hoàn tiền đơn hàng, điều chỉnh kho, tạo khuyến mãi, duyệt AI Recommendation.
  - `staff`: Tạo đơn hàng, chuyển trạng thái tiến độ, tạo khách hàng inline (bị chặn khỏi Customer Analytics/RFM và Activity Logs).
  - `customer_service`: Chỉ truy cập phân hệ Khách hàng, cập nhật thông tin liên hệ.
- **ACID Transaction**: Xử lý đặt hàng, khóa dòng dữ liệu kho (`lockForUpdate`), trừ kho và khôi phục kho khi hoàn tiền.
- **Tự động sinh tài liệu Swagger UI**: Truy cập ngay tại `http://127.0.0.1:8000/docs`.

---

## 🚀 Cách chạy ở Local

### 1. Khởi động nhanh (Khuyên dùng)
Chạy file script ở thư mục gốc:
```bash
d:\SRMS\start_fastapi.bat
```
Script sẽ tự động khởi động:
- Backend FastAPI tại `http://127.0.0.1:8000`
- Frontend React tại `http://127.0.0.1:5173`

### 2. Khởi động thủ công Backend
```bash
cd fastapi_backend
.\.venv\Scripts\activate
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

---

## ☁️ Hướng dẫn Deploy MIỄN PHÍ 100% (0 ĐỒNG)

### 1. Database (MySQL Serverless 25GB miễn phí vĩnh viễn)
1. Đăng ký tài khoản miễn phí tại **[TiDB Cloud](https://tidbcloud.com/)** (không cần thẻ tín dụng).
2. Tạo cụm **Serverless Tier** (chọn khu vực Singapore/Tokyo).
3. Lấy thông tin kết nối (`host`, `user`, `password`, `port`) và import file database `srms` vào.

### 2. Backend FastAPI (Render.com hoặc Koyeb)
1. Đẩy code lên GitHub.
2. Vào **[Render.com](https://render.com/)**, chọn **New > Web Service** và liên kết với repo GitHub.
3. Cấu hình:
   - **Root Directory**: `fastapi_backend`
   - **Environment**: `Python 3`
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
4. Cài đặt các biến môi trường (`Environment Variables`):
   - `DB_HOST`: Host của TiDB Cloud
   - `DB_PORT`: 4000
   - `DB_DATABASE`: srms
   - `DB_USERNAME`: User của TiDB Cloud
   - `DB_PASSWORD`: Password của TiDB Cloud
   - `SECRET_KEY`: Khóa bí mật JWT bất kỳ

### 3. Frontend React (Vercel)
1. Vào **[Vercel.com](https://vercel.com/)**, Import repo GitHub.
2. Cấu hình:
   - **Root Directory**: `project`
   - **Framework Preset**: `Vite`
3. Trong cấu hình Vite hoặc biến môi trường `VITE_API_URL`, trỏ về domain Render của FastAPI (ví dụ: `https://srms-api.onrender.com`).
4. Bấm **Deploy**. Toàn bộ hệ thống chạy online **hoàn toàn miễn phí 0đ**!
