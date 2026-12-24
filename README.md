# SmartDoc Studio — Ứng dụng Xử lý Ảnh & Ghép PDF Offline (macOS 27 Liquid Glass)

Ứng dụng desktop viết bằng Python (`OpenCV`, `Pillow`, `NumPy` + giao diện **macOS 27 Liquid Glass** cục bộ), chạy **hoàn toàn offline** trên cả **Windows** và **macOS**, không cần internet.

## Tính năng nổi bật

1. **Tự động Crop mép & 4 góc tài liệu chuẩn Google Photos (Android)**
   - **Tự động nhận diện 4 góc ngay khi mở ảnh**: Kết hợp 4 thuật toán offline (xóa chữ nội bộ + biên đa kênh LAB/HSV, GrabCut phân tách tiền cảnh khỏi bàn gỗ/bàn sáng/lộn xộn, giao điểm 4 cạnh Hough Lines, và quét viền phẳng) rồi chấm điểm độ bám cạnh & tương phản để bắt chính xác mép tờ tài liệu.
   - **Trình chỉnh 4 góc có kính lúp phóng to 2.5×** (*Chỉnh 4 góc*): Hiển thị ảnh gốc với 4 chấm kéo góc + 4 điểm kéo cạnh + **kính lúp phóng đại ngay phía trên con trỏ** giống Google Photos Android, nhấn `Enter` để nắn phẳng phối cảnh sắc nét.
   - Luôn giữ nguyên ảnh gốc trong lịch sử để Hoàn tác (`⌘Z`/`Ctrl+Z`) hoặc xem so sánh (`Gốc`) bất cứ lúc nào.
2. **Giao diện macOS 27 Liquid Glass**
   - Các thanh công cụ nổi dạng viên thuốc trong suốt (`backdrop-filter`), viền phản xạ ánh sáng, hỗ trợ cả **Sáng (Light Liquid Glass)** và **Tối (Dark Liquid Glass)**, ẩn/hiện Sidebar & Inspector linh hoạt như Safari.
   - Hỗ trợ **kéo thả trực tiếp nhiều ảnh** từ Finder / Explorer vào cửa sổ ứng dụng.
3. **Xoay & Lật ảnh**
   - Xoay 90° trái/phải, 180°, lật ngang/dọc, **tự động cân thẳng (Auto Deskew)**, và xoay góc tinh chỉnh `-45°..+45°` có xem trước trực tiếp 60fps.
4. **Auto Tune & 4 Chế độ tài liệu**
   - **Auto Tune** 1 chạm, 4 chế độ tài liệu (*Màu sắc nét*, *Xám sạch*, *Đen trắng Scan*, *Nét chữ cao*), tinh chỉnh sáng/tương phản/sắc nét/bão hòa, và xử lý hàng loạt tất cả ảnh.
5. **Save / Save As / Save All & Ghép xuất PDF 1, 2, 4, 6 ảnh/trang**
   - Lưu ghi đè (`⌘S`/`Ctrl+S`), Lưu thành (`⌘⇧S`/`Ctrl+Shift+S`) ra `PNG/JPEG/WEBP/TIFF/BMP`, hoặc Lưu tất cả vào thư mục qua hộp thoại gốc của macOS/Windows.
   - Ghép nhiều ảnh & xuất file PDF offline theo bố cục **1, 2, 4, 6 ảnh/trang**, tùy chọn khổ giấy (`A4/Letter/A5/Legal`), hướng `Dọc/Ngang`, `150/200/300 DPI`, lề, khoảng cách, viền mảnh, đánh số trang và xem trước từng trang trực tiếp.

## Chạy ứng dụng

```bash
pip install -r requirements.txt
python3 main.py
```

*(Tùy chọn: cài thêm `pip install pywebview` nếu muốn mở bằng cửa sổ WebView gốc của macOS/Windows thay vì chế độ cửa sổ App độc lập.)*

## Đóng gói chạy độc lập (Windows `.exe` / macOS `.app`)

```bash
pip install pyinstaller
python3 build.py
```
