# Chiếu màn hình điện thoại và máy tính bảng lên laptop

App Windows 11 chiếu Galaxy S25 Ultra và Xiaomi Pad lên laptop (cùng lúc được), điều khiển bằng chuột và bàn phím,
có âm lượng riêng trên laptop. Bên dưới dùng [scrcpy](https://github.com/Genymobile/scrcpy) và ADB.

## Cài đặt

1. Cần Windows 11 và [Python 3.9+](https://www.python.org/downloads/) bản cài từ python.org (có sẵn tkinter). Không cần cài thêm gói pip.
2. Tải mã nguồn về, bấm đúp `Chieu-Man-Hinh.bat`.
3. Lần đầu, bấm **Tải scrcpy** trong app. App tải bản chính thức từ GitHub, kiểm tra SHA-256 rồi đặt vào `tools\`.

## Dùng hằng ngày

1. Bấm đúp `Chieu-Man-Hinh.bat`.
2. Cắm cáp USB (hoặc dùng Wi-Fi, xem bên dưới), bấm **Kết nối** ở thẻ của máy.
3. Bấm **Chiếu màn hình**.

Thanh dọc bám cạnh cửa sổ chiếu có: âm lượng, tắt tiếng, Quay lại, Màn hình chính, Ứng dụng gần đây, xoay,
toàn màn hình, tắt màn hình máy, chơi game, dừng chiếu. Khi toàn màn hình, đưa chuột sát mép phải để hiện thanh này.

App tự nhớ cho từng máy: âm lượng, độ phân giải, vị trí và cỡ cửa sổ, đang toàn màn hình hay không, tắt màn hình máy,
bố cục nút và độ nhạy chuột của từng game. Thoát toàn màn hình: Alt+F.

## Chuẩn bị máy (làm một lần)

**Samsung Galaxy S25 Ultra**
1. Cài đặt > Thông tin điện thoại > Thông tin phần mềm, chạm 7 lần vào **Số hiệu bản tạo**.
2. Cài đặt > Tuỳ chọn nhà phát triển, bật **Gỡ lỗi USB**. Nếu không bật được, tắt **Trình chặn tự động**
   trong Cài đặt > Bảo mật và quyền riêng tư.

**Xiaomi Pad**
1. Cài đặt > Giới thiệu máy tính bảng, chạm 7 lần vào **Phiên bản hệ điều hành**.
2. Trong Tuỳ chọn nhà phát triển, bật **Gỡ lỗi USB** và **Gỡ lỗi USB (Cài đặt bảo mật)**.
3. **Khởi động lại máy.** Thiếu bước 2 hoặc 3 thì chỉ xem được, chuột không điều khiển được.

Lần đầu cắm cáp, mở khoá máy và bấm **Cho phép** (tick "Luôn cho phép từ máy tính này").

Tắt "Gỡ lỗi USB" khi không dùng nữa nếu hay cắm máy vào máy tính lạ.

## Dùng Wi-Fi

- **Có cáp một lần:** kết nối bằng USB, bấm **Dùng Wi-Fi**, rồi rút cáp. App nhớ địa chỉ cho lần sau.
  Máy khởi động lại thì phải cắm cáp làm lại bước này.
- **Không cần cáp:** bấm **Cách kết nối thiết bị** ở góc phải và làm theo cột bên phải (Gỡ lỗi không dây).

## Âm thanh

- Thanh âm lượng của mỗi máy chỉ chỉnh tiếng của máy đó trên laptop, không đụng tới âm lượng chung của Windows
  hay âm lượng trên điện thoại.
- **Có tiếng cả khi máy tắt tiếng** (bật sẵn, cần Android 13 trở lên): lấy tiếng trực tiếp từ ứng dụng. Trong lúc
  chiếu, tiếng chỉ phát ở laptop. Một số ứng dụng cấm thu tiếng thì sẽ im lặng; khi đó thử tắt tuỳ chọn này.

## Độ phân giải

Mặc định **Gốc**: đúng độ phân giải và tỉ lệ màn hình của máy. App nhớ độ phân giải, vị trí và cỡ cửa sổ của từng máy.
Wi-Fi bị giật thì chọn 1920 px hoặc 1280 px (cạnh dài), tỉ lệ vẫn giữ nguyên.

S25 Ultra thường để sẵn FHD+ (2340 x 1080). Muốn chiếu 3120 x 1440 thì đổi trên điện thoại:
Cài đặt > Màn hình > Độ phân giải màn hình > QHD+.

## Chuột và bàn phím

- Chuột trái: chạm, giữ và kéo để vuốt. Lăn chuột: cuộn. Chuột phải: Quay lại. Chuột giữa: Màn hình chính.
- Bấm vào ô nhập trên máy rồi gõ bằng bàn phím laptop. Ctrl+V dán nội dung vừa copy ở laptop.
- **Tiếng Việt:** Unikey/EVKey không gửi được chữ có dấu vào cửa sổ chiếu. Gõ ở laptop, copy, rồi Ctrl+V.

## Chơi game bằng phím và chuột

Mặc định tắt. Mở game trên máy rồi bấm nút **tay cầm** trên thanh dọc để bật, bấm lần nữa để tắt.

1. **Cài nút:** hình game mờ đi và hiện các nút. Kéo từng nút tới đúng chỗ của nó trong game. Bấm vào nút rồi bấm phím
   để đổi phím, bấm × để xoá, **Thêm nút** để thêm. Lăn chuột trên cần WASD để chỉnh cỡ.
2. **Chơi:** bấm **Chơi** hoặc F8. Phím Ctrl khoá chuột để xoay góc nhìn, bấm lần nữa để hiện con trỏ (bấm menu, sảnh).
   F8 hoặc Esc quay lại cài nút. Chuyển sang cửa sổ khác thì tự dừng.
3. **Tự hiện chuột:** bấm phím Balo hoặc Bản đồ thì con trỏ tự hiện, bấm lại phím đó thì khoá chuột. Muốn nút khác cũng vậy
   thì chọn nút ở màn cài nút rồi gạt công tắc. Nếu đóng balo bằng cách bấm X trong game thì bấm Ctrl để khoá chuột.
4. **Lăn chuột để phóng to:** đang khoá chuột và ngắm ống 6x, 8x trong PUBG thì lăn lên là phóng to, lăn xuống là thu nhỏ. Cần đặt nút
   **Lăn chuột** ở màn cài nút đúng lên nút "Điều chỉnh" của game. Đang hiện con trỏ thì lăn chuột phóng to bản đồ ngay chỗ con trỏ.
5. **Độ nhạy chuột:** ở màn cài nút, gõ số vào ô rồi Enter (gõ được số lẻ như 4,5), bấm − / + hoặc kéo thanh trượt. Trong lúc
   chơi, bấm phím `-` / `=` để giảm / tăng. Dưới mức 10 thì mỗi lần bấm đổi 0,5. Mức từ 1 tới 200, mặc định 50 là ngón tay đi đúng
   bằng quãng đường của chuột.
   **Độ nhạy khi ngắm** là số riêng, dùng khi nút Ngắm trong PUBG đang vàng. Bấm `-` / `=` lúc đang ngắm thì chỉ đổi số này.
   Kéo xuống để ghìm súng thấy thiếu lực thì tăng, tâm nhảy quá tay thì giảm.
6. **Hiện phím trên hình:** lúc chơi, cạnh mỗi nút có tên phím của nó. Tắt, bật bằng công tắc ở màn cài nút.
7. **Một phím cho nhiều nút (ví dụ F):** dành cho nút lúc hiện lúc không như mở cửa, lên xe. Đứng cạnh cửa cho biểu tượng hiện ra,
   bấm F8, **Thêm nút**, gán phím F, kéo đè đúng lên biểu tượng rồi gạt công tắc **chụp mẫu**. Nên chụp thêm một mẫu ở chỗ nền khác.
   Khi bấm F, app xem biểu tượng nào đang hiện thì chạm nút đó, không thấy cái nào thì chạm nút Nhặt.
8. **Lái xe:** bấm **Nút lái xe** ở màn cài nút để đặt nút. Có sẵn W A S D, Space phanh, Shift tăng tốc, F xuống xe, H còi. Lúc chơi bấm F7 để đổi giữa đi bộ và lái xe.
   Chụp mẫu nút "Xuống xe" thì app tự đổi khi lên, xuống xe.
9. **Nhìn quanh:** giữ chuột giữa rồi rê chuột để nhìn quanh mà không đổi hướng chạy. Đặt nút **Nhìn quanh** đúng lên hình con mắt.

Phóng to, thu nhỏ hay toàn màn hình thì các nút tự to nhỏ và nằm đúng chỗ theo hình game, chỉ cần cài một lần.
Để thoát toàn màn hình khi đang chơi: bấm F8, đưa chuột sát mép phải rồi bấm nút **Toàn màn hình**.
Mỗi game trên mỗi máy nhớ một bố cục và độ nhạy riêng. PUBG Mobile có sẵn bộ nút, vị trí chỉ là gợi ý nên cần kéo lại cho khớp.
Một phím là một cú chạm: không có tự ngắm, tự ghìm tâm hay bắn tự động.

**Rủi ro khoá tài khoản:** game có thể coi phím chuột trên điện thoại, máy tính bảng là thiết bị trái phép. App không che giấu
việc này và không bảo đảm an toàn cho tài khoản. Nên thử bằng tài khoản phụ.

## Độ trễ

App đặt sẵn bộ mã hoá ở chế độ trễ thấp. Đo trên Xiaomi Pad 8 qua USB ở 3200 x 2136 khi hình chuyển động liên tục, trễ từ lúc
máy vẽ tới lúc laptop nhận là khoảng 24 ms (trước đó khoảng 186 ms), chưa tính thời gian giải mã và hiển thị trên laptop.
Muốn nhanh nữa: dùng cáp USB thay cho Wi-Fi và chọn 1920 px (khoảng 14 ms).

## Sự cố

| Hiện tượng | Cách xử lý |
|---|---|
| Không tìm thấy máy | Kiểm tra Gỡ lỗi USB, dùng cáp truyền dữ liệu, mở khoá máy. Samsung không nhận thì cài Samsung Android USB Driver |
| Không hiện hộp "Cho phép" | Tuỳ chọn nhà phát triển > Thu hồi uỷ quyền gỡ lỗi USB, rồi cắm lại cáp |
| Xem được nhưng chuột không ăn (Xiaomi) | Bật "Gỡ lỗi USB (Cài đặt bảo mật)" rồi khởi động lại máy |
| Không có tiếng | Trong Cài đặt nhanh của máy, bật "Quyền truy cập micrô", rồi chiếu lại |
| Chỉ thấy thanh trạng thái, phần còn lại đen (app phim, ngân hàng) | Ứng dụng đó cấm quay/chiếu màn hình, Android tự bôi đen. App sẽ hiện thông báo ngay trên cửa sổ chiếu. Mở ứng dụng khác thì chiếu bình thường |
| Đang 120 fps tụt xuống 60 một lúc rồi lên lại (Xiaomi) | Vỏ máy khoảng 45 độ là HyperOS ép màn hình về 60 Hz. Bật **Giữ 120 Hz khi nóng, cả khi không chiếu** ở thẻ của máy. Phần này chạy ngay trên máy nên rút cáp vẫn giữ; máy khởi động lại thì nối với app một lần để bật lại. Máy sẽ nóng hơn; app chỉ bỏ giới hạn tần số màn hình, các lớp bảo vệ nhiệt khác của máy vẫn chạy. Muốn mát hơn: chọn 1920 px, tắt màn hình máy, tháo ốp, để quạt |
| Muốn xem hình chiếu được bao nhiêu FPS | Số ở góc trên trái hình là số khung hình laptop vẽ mỗi giây. Hình đứng yên thì số thấp là bình thường. Ẩn, hiện bằng nút đồng hồ trên thanh dọc |
| Lỗi khác | Xem `logs\app.log`, `logs\s25ultra.log`, `logs\xiaomipad.log` |

Bản dòng lệnh cũ cho S25 Ultra vẫn dùng được: `python s25_mirror.py --help`.

## Giấy phép

Mã nguồn dùng giấy phép [MIT](LICENSE). scrcpy là dự án riêng, dùng giấy phép Apache 2.0, được tải từ trang chính thức và không nằm trong kho này.
