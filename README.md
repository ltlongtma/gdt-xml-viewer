# gdt-xml-viewer – Xem hồ sơ thuế XML trên macOS

Mở file XML tải từ cổng thuế điện tử (tờ khai, thông báo của cơ quan thuế, hóa đơn điện tử) thành trang dễ đọc và kiểm tra chữ ký số. Dùng thay iTaxViewer, vốn chỉ chạy trên Windows.

## Làm được gì

- Hiển thị các trường có dữ liệu thành bảng, nhãn tiếng Việt. Ngày ghi dd/mm/yyyy, giá trị đúng/sai ghi Có/Không, số tiền ghi 1.234.567. Trường trống được ẩn.
- Kiểm tra từng chữ ký số:
  - nội dung có bị sửa sau khi ký hay không;
  - chứng thư có dẫn về CA gốc tin cậy hay không (Vietnam National Root CA cho chứng thư doanh nghiệp, RootCA chuyên dùng Chính phủ G2 cho cơ quan thuế);
  - chứng thư còn hiệu lực tại thời điểm ký hay không.
- Cảnh báo khi thông báo thuế không có chữ ký hợp lệ của cơ quan nhà nước.
- Cảnh báo khi file có trường nằm ngoài phần được ký. Các trường này được tô vàng vì có thể đã bị thêm hoặc sửa mà chữ ký không phát hiện.

## Cài đặt

Cần macOS và [uv](https://docs.astral.sh/uv/).

```sh
brew install uv
git clone https://github.com/ltlongtma/gdt-xml-viewer.git
cd gdt-xml-viewer
./install.sh
```

Lệnh cài tạo app `~/Applications/Xem hồ sơ thuế.app`. Muốn cập nhật thì chạy `git pull`, sau đó chạy lại `./install.sh`.

## Sử dụng

- Chuột phải file `.xml`, chọn **Open With → Xem hồ sơ thuế**.
- Muốn bấm đúp là mở: chọn file, **Get Info → Open with → Xem hồ sơ thuế → Change All**. Thiết lập này áp dụng cho mọi file `.xml`.
- Lần đầu mở file trong Downloads hoặc Desktop, macOS có thể hỏi quyền truy cập thư mục. Chọn **Allow**.
- Dùng dòng lệnh: `uv run --script gdtview.py file.xml`.

Trang HTML được tạo trong thư mục tạm của macOS rồi mở bằng trình duyệt. Muốn lưu PDF thì bấm ⌘P, chọn **Save as PDF**.

## Giới hạn

- Đây không phải công cụ chính thức của cơ quan thuế. Bản gốc có giá trị pháp lý vẫn là file XML có chữ ký số.
- Không kiểm tra chứng thư đã bị thu hồi hay chưa (CRL/OCSP).
- Tờ khai có số liệu (01/GTGT, …) hiển thị theo mã chỉ tiêu [21], [22], … như trên mẫu giấy, chưa có tên từng chỉ tiêu.
- CA trung gian được tải theo địa chỉ ghi trong chứng thư (AIA) và lưu cache ở `~/Library/Caches/gdt-xml-viewer`. Đây là kết nối mạng duy nhất. Nội dung hồ sơ không rời khỏi máy.

## CA gốc đi kèm (`roots/`)

| File | CA | SHA-256 | Nguồn |
|---|---|---|---|
| `vietnam-national-root-ca.pem` | Vietnam National Root CA | `BA:C8:BF:60:9A:B4:20:A8:EE:17:80:D7:4F:4D:E5:C7:F7:18:49:59:D2:A7:37:5B:0A:75:E4:C2:9F:09:08:E7` | https://rootca.gov.vn/crt/vnrca256.p7b |
| `rootca-chuyen-dung-chinh-phu-g2.pem` | RootCA chuyên dùng Chính phủ G2 | `F0:4B:A4:B4:59:A7:C9:A1:B9:71:AD:9B:1C:B8:33:E6:95:A8:0C:79:AE:A6:3B:17:4B:66:A7:0E:DF:E2:FD:B8` | http://ca.gov.vn/pki/pub/crt/rootcag2.crt |

Muốn thêm CA gốc khác thì bỏ file `.pem` vào `roots/`, sau đó chạy lại `./install.sh`.

## Phát triển

```sh
uv run --script test_gdtview.py
```

Test chỉ dùng dữ liệu giả: tự sinh CA và chữ ký trong lúc chạy. Không commit hồ sơ thuế thật. `.gitignore` đã chặn `*.xml` và `*.html`.

## Ủng hộ

Tool miễn phí. Nếu thấy hữu ích, bạn có thể ủng hộ tác giả bằng cách quét mã dưới đây bằng app ngân hàng bất kỳ.

<img src=".github/donate-vietqr.svg" alt="VietQR Techcombank 8867866786 LUU TU LONG" width="240">

Techcombank · STK **8867866786** · LUU TU LONG

## Giấy phép

MIT
