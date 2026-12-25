# Kịch bản demo trước hội đồng (1 phút 45)

Khánh thao tác, Ngọc nói. Demo bắt đầu ở khoảng 4:40, ngay sau phần thiết kế và kết quả, kết thúc trước 6:25. Lời nói đầy đủ nằm ở `documents/bao-ve/01-kich-ban-bao-ve-10-phut.md`.

| Cảnh | Thời gian | Chứng minh điều gì |
|---|---|---|
| 1. Hỏi và xem nguồn | 0:45 | Câu trả lời kiểm chứng được |
| 2. So sánh RAG cơ bản và cải tiến | 0:50 | Khác biệt nằm ở những bước nào |
| Chuyển màn hình | 0:10 | |

Bị giục thì chỉ làm cảnh 1.

---

## 1. Khánh chuẩn bị trước

### Từ vài ngày trước
- [ ] Chạy hệ thống với `PTIT_AUTO_INGEST=false`, kho có Sổ tay sinh viên D26 đang hiệu lực.
- [ ] Bật **cả hai** bước, mặc định đều **tắt**: sửa dấu (`QUERY_CORRECTION_ENABLED`) và "Viết lại truy vấn bằng LLM" (`QUERY_REWRITE_USE_LLM`). Bước đầu chỉ thêm dấu, bước sau mới hiểu được "dc", "dk", "bn".
- [ ] Khai báo phòng ban cho các nhóm tri thức và chọn nhóm mặc định. Trong video cũ, câu bị từ chối **không hiện phòng ban**.
- [ ] Dùng tài khoản sinh viên khóa D26. Video cũ dùng tài khoản D24 trong khi nguồn là sổ tay D21, D26, dễ bị hỏi.
- [ ] Chạy thử ba câu dưới đây, chụp màn hình kết quả, ghi số giây chờ chữ đầu tiên và gửi Ngọc.
- [ ] Ở cảnh 2, xem bước 2 có sửa được cả "dc", "dk", "bn" không. Từ điển viết tắt không có ba từ này. Nếu còn sót, đổi sang câu chỉ bỏ dấu: `sinh vien duoc dang ky toi da bao nhieu tin chi mot ky`, và Ngọc nói "câu không dấu", bỏ chữ "viết tắt".

| Câu | Dùng ở | Phải thấy |
|---|---|---|
| Đến phòng thi muộn thì có được dự thi không? | Cảnh 1 | Chậm quá 15 phút sau khi bóc đề thì không được dự thi; có trích dẫn Sổ tay D26, Điều 22 |
| sv dc dk toi da bn tin chi 1 ky | Cảnh 2 | Bên cải tiến trả lời 25 tín chỉ, có nguồn; ghi lại bên cơ bản trả lời gì |
| Điểm chuẩn ngành CNTT năm 2030 là bao nhiêu? | Dự phòng | Báo chưa đủ căn cứ, có phòng ban liên hệ |

Kết quả ở cột "Phải thấy" lấy từ video cũ và khảo sát, **chưa chạy lại**. Khác thì báo Ngọc sửa lời.

### Quay video dự phòng
- [ ] Quay đúng hai cảnh, đúng thứ tự, tổng khoảng 1 phút 30, không cần tiếng.
- [ ] Để tệp trên màn hình chính, mở sẵn và tạm dừng ở khung đầu.
- [ ] Tập chuyển từ demo sang video trong 10 giây.

### Trước khi vào phòng 15 phút
- [ ] Kiểm tra mạng; chuẩn bị sẵn điện thoại phát mạng. Các mô hình gọi qua API nên mất mạng là không hỏi được.
- [ ] **Tab 1:** khung chat, đã đăng nhập, mở hội thoại mới. Gõ sẵn câu hỏi, chưa gửi.
- [ ] **Tab 2:** trang quản trị → Cấu hình → Thử câu hỏi. Làm theo cảnh 2 để có sẵn kết quả. **Không tải lại trang, không chuyển sang mục khác**, vì kết quả sẽ mất.
- [ ] Phóng to trình duyệt để hội đồng đọc được, nhưng hai cột ở tab 2 vẫn phải nằm cạnh nhau. Màn hình hẹp quá thì hai cột xếp chồng lên nhau.
- [ ] **Tab 3:** mở thêm một bản slide, để sẵn ở slide 16 (bấm phím End rồi mũi tên trái). Demo xong chuyển thẳng sang tab này, không phải lướt qua slide 11 đến 15.
- [ ] Tắt thông báo, ẩn dấu trang, đóng các tab khác.

---

## 2. Cảnh 1: hỏi và xem nguồn (0:45)

**Màn hình:** tab 1, khung chat.

| Khánh làm | Màn hình phải thấy | Ngọc nói |
|---|---|---|
| Bấm gửi câu "Đến phòng thi muộn thì có được dự thi không?" | Các bước xử lý, rồi chữ hiện dần | "Đầu tiên, em hỏi một câu quen thuộc: đến phòng thi muộn thì có được dự thi không." |
| Chờ, không thao tác | Câu trả lời có số trích dẫn | "Đến chậm quá 15 phút sau khi bóc đề thì không được dự thi. Mỗi ý có số trích dẫn đi kèm." |
| Bấm vào số trích dẫn của Sổ tay D26 | Khung Nguồn: tên văn bản, Điều 22, đoạn tô màu | "Bấm vào thì thấy tên văn bản và đúng đoạn quy định được tô màu." |
| Bấm **Xem cả Điều**, dừng 3 giây | Nội dung cả Điều | "Sinh viên không phải tin hệ thống, mà tự kiểm tra được." |

Không cần mở tệp gốc, vì PDF tải lâu.

---

## 3. Cảnh 2: so sánh RAG cơ bản và cải tiến (0:50)

**Chạy sẵn trước giờ:** trang quản trị → **Cấu hình** → tab **Thử câu hỏi**
1. Câu hỏi: `sv dc dk toi da bn tin chi 1 ky`
2. Cách chạy: **So sánh cơ bản và cải tiến**
3. Bật **Sinh câu trả lời**
4. Bấm **Chạy thử**, chờ cả hai cột xong

| Khánh làm | Màn hình phải thấy | Ngọc nói |
|---|---|---|
| Chuyển sang tab 2 | Hai cột: cơ bản bên trái, cải tiến bên phải | "Trên trang này, em đã chạy sẵn cùng một câu không dấu, viết tắt. Bên trái là RAG cơ bản, bên phải là của nhóm em." |
| Chỉ bước 2 **Sửa và viết lại câu** | Bên cơ bản hiện mờ, bên cải tiến có câu đã sửa | "Bên cơ bản đem nguyên câu đi tìm. Bên nhóm em sửa lại câu cho rõ rồi mới tìm." |
| Cuộn tới bước 5 **Xếp hạng lại** và 6 **Cổng đủ căn cứ** | Bên cơ bản không có hai bước này | "Tìm xong, bên nhóm em xếp hạng lại và kiểm tra đủ căn cứ." |
| Cuộn tới bước 7, câu trả lời hai bên | Hai câu trả lời cạnh nhau | Nói theo bảng dưới |

**Ngọc chọn lời theo kết quả thật lúc chạy thử:**

| Bên cơ bản | Lời nói |
|---|---|
| Không trả lời được | "Bên cơ bản không trả lời được, bên nhóm em trả lời tối đa 25 tín chỉ, có nguồn ạ." |
| Trả lời sai | "Bên cơ bản trả lời chưa đúng quy định, bên nhóm em trả lời tối đa 25 tín chỉ, có nguồn ạ." |
| Cũng trả lời đúng | "Câu này cả hai bên đều trả lời được. Khác ở chỗ bên nhóm em đưa đoạn đúng lên cao hơn và có kiểm tra căn cứ trước khi trả lời ạ." Chỉ nói vậy nếu đoạn đúng thật sự đứng cao hơn. |

Nếu cả hai bên đều đúng, thử thêm câu không dấu khác trước ngày bảo vệ. **Không nói bên cơ bản sai khi nó không sai.**

Kết thúc bằng: "Đây là một ví dụ minh họa, còn bằng chứng là số đo em vừa trình bày ạ."

---

## 4. Để dành khi thầy hỏi

Không tự mở. Thầy yêu cầu thì mới làm.

| Thầy muốn xem | Khánh làm | Lưu ý |
|---|---|---|
| Hỏi câu không có trong tài liệu | Hội thoại mới, hỏi "Điểm chuẩn ngành CNTT năm 2030 là bao nhiêu?" | Phải khai báo phòng ban trước |
| Câu do thầy đưa ra | Hỏi ở khung chat | Trả lời sai thì nhận: "Dạ, câu này hệ thống trả lời chưa đúng, nhóm em xin ghi nhận ạ." |
| Cập nhật phiên bản, nạp tài liệu | Mở `admin_demo.mp4`, hoặc chỉ màn danh sách tài liệu | Xử lý tài liệu lâu, không làm trực tiếp |
| Câu hỏi nối tiếp | Hỏi tiếp bằng câu có dấu, bắt đầu bằng "Còn" | Trong video cũ, câu trả lời loại này còn in cả tên tệp nguồn, nên hạn chế mở |
| Ứng dụng trên điện thoại | Mở slide 12, 13 | |

---

## 5. Khi có lỗi

| Lỗi | Xử lý |
|---|---|
| Quá 10 giây chưa có chữ (chỉnh mốc này theo số đo lúc chạy thử) | Khánh mở video dự phòng. Ngọc: "Dạ, mạng đang chậm, em xin phép chiếu bản đã quay sẵn ạ." |
| Tab 2 mất kết quả | Dùng ảnh chụp hoặc video dự phòng, **không chạy lại** trước hội đồng |
| Câu trả lời khác lúc tập | Đọc đúng những gì trên màn hình, không đọc theo kịch bản |
| Hỏng cả demo và video | Mở ảnh chụp lúc chạy thử. Chỉ dùng slide 13 khi không còn gì khác, vì đó là hình thiết kế, ghi 14 đến 24 tín chỉ, khác con số 25 ở cảnh 2 |

Không xin lỗi nhiều lần, không sửa lỗi trước hội đồng.
