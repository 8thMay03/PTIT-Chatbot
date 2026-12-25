# Kịch bản bảo vệ: nói và demo trong 7 phút

Ngọc nói, Khánh thao tác demo. Phần trong ngoặc vuông là thao tác, không đọc. Số slide theo bộ đếm 1–17 ở góc màn hình, khớp với số in ở góc dưới bên phải slide. Chi tiết thao tác demo: `documents/demo/kich-ban-demo-hoi-dong.md`.

## Thuộc lòng trước tiên

Dùng cho "Tiêu biểu nhất là gì?", "Tóm lại đề tài có gì?", "Điểm mới ở đâu?":

> **Dạ, có hai điểm ạ.**
> **Một là câu trả lời kiểm chứng được:** dẫn tới Điều, Khoản, bấm vào là xem được đoạn gốc.
> **Hai là tìm đúng văn bản hơn:** so với RAG cơ bản, tỷ lệ đưa đúng đoạn lên đầu tăng từ 59 lên 87%.

Nói xong thì **dừng**. Thầy hỏi "còn gì nữa không" mới thêm: *"Dạ, khi trường thay văn bản, bản cũ ngừng dùng và các câu trả lời đã lưu liên quan bị hủy ạ."*

---

## Phần 1. Bài nói liền mạch

> 🔗 **Câu dẫn** nói trong lúc chuyển slide, rồi nói tiếp luôn câu đầu của khối dưới như một đoạn liền. Không cần thuộc từng chữ, chỉ cần nhớ ý nối.
>
> **Khi bị giục giờ:** bỏ câu dẫn, trừ câu trước "Hai điểm tiêu biểu" và câu trước "Hạn chế", vì khối dưới bắt đầu ngay bằng "Một là".
>
> **Trong ngoặc vuông** là lúc bấm slide và chỗ cần chỉ tay. Bấm slide trước, rồi mới nói câu dẫn.
>
> **Bốn slide thiết kế (6 đến 9)** là phần thầy cô xét trước, thiết kế ổn thì mới xem demo. Không lướt. Nói tới đâu chỉ tay tới đó.

### 0:00 Lời chào [Slide 1]

Em kính chào các thầy cô trong Hội đồng. Em là Nguyễn Văn Ngọc, cùng bạn Nguyễn Quốc Khánh. Nhóm em xin phép trình bày đề tài "Nghiên cứu và xây dựng hệ thống hỏi đáp thông minh hỗ trợ sinh viên ứng dụng kỹ thuật RAG cải tiến", do thầy Đào Ngọc Phong hướng dẫn ạ.

> 🔗 **Câu dẫn** [bấm sang slide 3]: Thưa thầy cô, đề tài này xuất phát từ một việc rất quen thuộc với sinh viên chúng em, đó là tra cứu quy chế, học phí.

### 0:20 Vấn đề [Slide 3, bỏ qua slide 2]

Hiện nay, sinh viên có thể hỏi chatbot trên S-Link của trường. Nhóm em đã hỏi thử chatbot này 48 câu và thấy hai vấn đề chính.

[Chỉ ô đỏ bên trái] Thứ nhất, không câu nào dẫn tới văn bản cụ thể, nên sinh viên không tự kiểm tra được đúng hay sai.

[Chỉ ô bên phải] Thứ hai, cả năm câu viết không dấu, viết tắt đều bị từ chối. Ví dụ hỏi số tín chỉ tối đa: viết có dấu thì được trả lời, viết tắt không dấu thì không.

> 🔗 **Câu dẫn** [bấm sang slide 4]: Từ hai vấn đề đó, nhóm em đặt ra hai mục tiêu, cũng là hai trọng tâm của đề tài.

### 0:55 Hai điểm tiêu biểu [Slide 4]

[Chỉ ô 01] Một là câu trả lời phải kiểm chứng được: dẫn tới Điều, Khoản, bấm vào là xem được đoạn gốc. [Chỉ ô 02] Hai là phải tìm đúng văn bản hơn so với RAG cơ bản, và nhóm em có số đo cho việc này.

> 🔗 **Câu dẫn** [bấm qua slide 5, dừng ở slide 6]: Để đạt hai mục tiêu đó, nhóm em bắt đầu thiết kế từ câu hỏi: ai dùng hệ thống và dùng để làm gì.

### 1:15 Use case: ai dùng, làm gì? [Slide 6, bỏ qua slide 5]

Như trên hình, hệ thống có ba tác nhân và chín use case. [Chỉ bên trái] Sinh viên có chức năng chính là Hỏi đáp, từ đó xem được nguồn trích dẫn. [Chỉ bên phải] Quản trị viên quản lý tài liệu, cập nhật phiên bản và xem phản hồi. [Chỉ góc trên bên phải] Dịch vụ LLM là tác nhân phụ, chỉ tham gia vào Hỏi đáp.

> 🔗 **Câu dẫn** [bấm sang slide 7]: Từ các chức năng này, nhóm em chia hệ thống thành bốn phần. Em xin đi từ trên xuống ạ.

### 1:45 Kiến trúc: gồm những phần nào? [Slide 7, chỉ từ trên xuống]

[Tầng giao diện] Trên cùng là giao diện, nơi sinh viên và quản trị viên thao tác. [Máy chủ API] Tiếp theo là máy chủ API, chia ba phần: hỏi đáp, xác thực và quản trị.

[Lõi RAG] Ở giữa là lõi RAG, tách thành hai luồng. Bên phải là nạp dữ liệu, chỉ chạy khi có văn bản mới. Bên trái là truy vấn, chạy mỗi khi sinh viên hỏi. [Tầng dữ liệu] Dưới cùng là cơ sở dữ liệu dùng chung.

Nhóm em tách như vậy để bật tắt hoặc thay từng bộ phận mà không phải sửa cả hệ thống.

> 🔗 **Câu dẫn** [chỉ khối bên trái slide 7, rồi bấm sang slide 8]: Trong các phần vừa rồi, luồng truy vấn là trọng tâm của đề tài, nên em xin phép đi kỹ hơn ạ.

### 2:30 Luồng RAG: một câu hỏi đi qua đâu? [Slide 8]

Khi sinh viên gửi một câu hỏi, hệ thống xử lý qua hai giai đoạn, ứng với hai hàng trên hình.

[Chỉ hàng trên, từ trái sang phải] Hàng trên là tiếp nhận câu hỏi. Hệ thống xử lý câu không dấu, viết tắt, ghép câu nối tiếp với câu trước. Câu ngoài phạm vi thì từ chối ngay, câu đã có sẵn câu trả lời thì trả luôn.

[Chỉ ô 5 và 6] Hàng dưới là tìm và trả lời. Hệ thống tìm theo hai cách cùng lúc: theo từ khóa và theo nghĩa. Sau đó một mô hình chấm lại từng đoạn, chỉ giữ những đoạn sát câu hỏi nhất.

[Chỉ ô 7 và 8] Tiếp theo là kiểm tra căn cứ. Không đủ thì hệ thống từ chối và chỉ phòng ban để liên hệ. Đủ thì AI mới viết câu trả lời, kèm trích dẫn.

> 🔗 **Câu dẫn** [bấm sang slide 9]: Để sinh viên xem lại được các trích dẫn đó, hệ thống phải lưu câu trả lời nào lấy từ đoạn nào. Việc này nằm ở cơ sở dữ liệu ạ.

### 3:30 Cơ sở dữ liệu: lưu gì, để làm gì? [Slide 9]

Phần này có 14 bảng, chia bốn nhóm: hội thoại, kho tri thức, bộ nhớ đệm và cấu hình. Trong đó, em xin nhấn hai điểm.

[Chỉ messages → message_sources → chunks → documents] Một là truy được nguồn: từ câu trả lời lần ra đoạn văn bản, rồi ra tài liệu gốc.

[Chỉ dòng supersedes_id trong bảng documents] Hai là quản lý phiên bản: bản mới trỏ về bản cũ. Khi bản mới có hiệu lực, bản cũ ngừng dùng và câu trả lời đã lưu liên quan bị hủy.

> 🔗 **Câu dẫn** [bấm sang slide 10]: Đó là phần thiết kế. Câu hỏi tiếp theo là làm như vậy có thật sự tốt hơn cách cơ bản hay không.

### 4:10 Kết quả [Slide 10]

Để trả lời, nhóm em cho hệ thống và RAG cơ bản chạy cùng một bộ câu hỏi, trên cùng Sổ tay sinh viên D26. [Chỉ cặp cột đầu tiên] Kết quả là tỷ lệ đưa đúng đoạn lên vị trí đầu tăng từ 59,3 lên 86,7%. [Chỉ cặp cột thứ hai] Còn tỷ lệ có đoạn đúng trong bốn đoạn đầu đạt 99,1%.

> 🔗 **Câu dẫn** [Khánh chuyển sang tab khung chat]: Con số là như vậy, còn khi dùng thật thì thế nào, nhóm em xin phép demo ngay ạ.

### 4:40 Demo [Khánh thao tác]

**Cảnh 1: hỏi và xem nguồn (45 giây)** [khung chat]

Đầu tiên, em hỏi một câu quen thuộc: đến phòng thi muộn thì có được dự thi không.

[Chữ hiện dần] Hệ thống trả lời là đến chậm quá 15 phút sau khi bóc đề thì không được dự thi. Mỗi ý có số trích dẫn đi kèm.

[Khánh bấm số trích dẫn, rồi "Xem cả Điều"] Bấm vào thì thấy tên văn bản và đúng đoạn quy định được tô màu. Đây chính là điểm thứ nhất: sinh viên không phải tin hệ thống, mà tự kiểm tra được.

> 🔗 **Câu dẫn** [Khánh chuyển sang tab so sánh]: Còn điểm thứ hai là tìm đúng văn bản hơn. Để thấy rõ, em xin đặt hai cách làm cạnh nhau ạ.

**Cảnh 2: so sánh hai cách làm (50 giây)** [tab trang so sánh, kết quả đã chạy sẵn]

Trên trang này, em đã chạy sẵn cùng một câu không dấu, viết tắt. Bên trái là RAG cơ bản, bên phải là của nhóm em.

[Chỉ bước 2] Bên cơ bản đem nguyên câu này đi tìm. Bên nhóm em sửa lại câu cho rõ rồi mới tìm.

[Chỉ bước 5 và 6] Tìm xong, bên nhóm em xếp hạng lại và kiểm tra đủ căn cứ. Bên cơ bản không có hai bước này.

[Cuộn tới câu trả lời] Thầy cô có thể thấy câu trả lời của hai bên ở đây ạ. Bên nhóm em trả lời tối đa 25 tín chỉ, có nguồn. Đây là một ví dụ minh họa, còn bằng chứng là số đo em vừa trình bày ạ.

> Nếu Khánh đã chạy thử và thấy bên cơ bản đúng là không trả lời được, thêm: "Bên cơ bản không trả lời được ạ." Chưa thấy thì không nói. Nếu đổi sang câu demo chỉ bỏ dấu thì bỏ chữ "viết tắt".

> 🔗 **Câu dẫn** [Khánh chuyển sang tab slide đã mở sẵn ở slide 16]: Cũng qua quá trình đo đó, nhóm em thấy hệ thống còn ba hạn chế.

### 6:25 Hạn chế [Slide 16]

[Chỉ cột giữa] Một là với câu không có trong tài liệu, tỷ lệ từ chối đúng mới đạt 69,6%, mục tiêu là 90%. Hai là thời gian chờ chữ đầu tiên khoảng 3 giây, mục tiêu là 2 giây. Ba là mới đo trên một tài liệu. [Chỉ cột phải] Hướng khắc phục, nhóm em xin ghi ở cột bên phải ạ.

> Chỉ nêu con số, không giải thích. Thầy hỏi thì dùng các nấc ở Phần 3, mục "Hạn chế mình chủ động nói ra".

### 6:50 Kết bài [Slide 17]

**Bản thường:**

Trên đây là toàn bộ phần trình bày của nhóm em. Em xin cảm ơn các thầy cô đã lắng nghe, nhóm em rất mong nhận được góp ý ạ.

**Bản khi mọi thứ suôn sẻ, nói sau khi phản biện xong:**

Nhóm em xin cảm ơn các thầy cô đã góp ý. Em cũng xin gửi lời cảm ơn tới thầy Đào Ngọc Phong đã tận tình hướng dẫn nhóm em trong suốt thời gian qua. Chúc các nhóm sau có một buổi bảo vệ thật thành công ạ.

> Để lời cảm ơn này ở cuối buổi thì không ăn vào giờ trình bày. Nếu thầy đang giục nhóm sau vào thì chỉ nói: "Nhóm em xin cảm ơn các thầy cô ạ."

---

## Phần 2. Khi bị rút giờ

| Còn lại | Slide và nội dung |
|---|---|
| **5 phút** | 1 (chào) → 3 → 4 → 6 (chỉ hai câu đầu) → 7 → 8 → 9 (chỉ điểm truy được nguồn) → 10 → demo cảnh 1 → chào kết |
| **3 phút** | 1 (chào một câu) → 4 → 7 (hai luồng) → 8 (hai hàng) → 10 (hai con số) → demo cảnh 1 nếu còn giờ → chào kết |
| **30 giây** | Đọc phần "Thuộc lòng trước tiên" |

Đang nói mà thầy bảo "nhanh lên em": nói nốt câu, bỏ demo cảnh 2 trước, rồi rút ngắn slide 6. Luôn giữ slide 7, 8 và điểm truy được nguồn ở slide 9. Bị bảo dừng thì chốt: *"Dạ, em xin tóm lại hai điểm chính ạ"*, rồi đọc phần thuộc lòng.

---

## Phần 3. Phản biện nhanh

Quy tắc: **trả lời một câu, thêm một lý do, rồi dừng.** Mỗi câu 10–20 giây. Bị cắt lời thì ngừng ngay, nghe hết câu hỏi.

### Các câu dễ gặp nhất

| Thầy hỏi | Trả lời |
|---|---|
| Tiêu biểu nhất là gì? | Đọc phần thuộc lòng. |
| Tóm lại đề tài làm được gì? | Dạ, sinh viên hỏi bằng tiếng Việt đời thường và nhận câu trả lời kèm Điều, Khoản để tự kiểm tra. Cán bộ thì tự nạp và thay văn bản trên trang quản trị ạ. |
| Khác gì ChatGPT? | Dạ, về năng lực mô hình thì nhóm em không bằng ạ. Nhóm em giải bài toán khác: nhà trường quản lý kho văn bản chung, thay bản mới thì bản cũ ngừng dùng, sinh viên không phải tự tải tài liệu lên. |
| AI nào, có tự làm không? | Dạ, nhóm em dùng mô hình có sẵn, không tự huấn luyện ạ. GPT-4o-mini viết câu trả lời, hai mô hình Qwen3 lo phần tìm và xếp hạng. Phần nhóm em làm là quy trình xử lý câu hỏi, tìm kiếm và kiểm soát câu trả lời. |
| Cải tiến ở đâu? | Dạ, ở ba chỗ: chia tài liệu theo Điều, Khoản; tìm bằng hai cách rồi xếp hạng lại; và không đủ căn cứ thì từ chối ạ. |
| Mấy kỹ thuật này có sẵn, mới ở đâu? | Dạ, từng kỹ thuật thì không mới ạ. Phần nhóm em làm là ghép và điều chỉnh cho quy chế tiếng Việt của trường, rồi đo so với RAG cơ bản. |
| Em làm gì, bạn làm gì? | Dạ, em làm thiết kế, giao diện và phần máy chủ ngoài RAG. Bạn Khánh làm lõi RAG và dữ liệu ạ. |
| 87% là trả lời đúng 87% à? | Dạ không ạ, đó là tỷ lệ đoạn văn bản đúng đứng ở vị trí đầu. Tỷ lệ trả lời đúng thì nhóm em chưa chấm tay ạ. |
| RAG cơ bản do em dựng, dựng yếu cho dễ thắng à? | Dạ, bản cơ bản là kiểu tối giản: cắt theo độ dài cố định và tìm theo nghĩa. Hai bên dùng cùng câu hỏi, cùng mô hình. Nhóm em chưa so với hệ thống RAG khác, vì mục tiêu là xem các cải tiến có tác dụng so với cách làm cơ bản không ạ. |
| Hạn chế lớn nhất? | Dạ, là từ chối đúng mới đạt 69,6% ạ. Nhóm em đã giới hạn việc từ chối nhầm câu có đáp án, nên một số câu không có đáp án còn lọt qua. |

### Hạn chế mình chủ động nói ra

**Cách dẫn dắt:** ở slide 16 (phút 6:25) chỉ nêu con số rồi đi tiếp, **không giải thích lý do**. Thầy nghe "mới đạt 69,6%" sẽ dễ hỏi "sao thấp vậy?", đúng câu đã chuẩn bị. Khi thầy hỏi thì trả lời từng nấc: xong một nấc là dừng, thầy hỏi tiếp mới sang nấc sau.

**Từ chối đúng 69,6%**

| Nấc | Thầy hỏi | Trả lời rồi dừng |
|---|---|---|
| 1 | Sao thấp vậy? | Dạ, siết ngưỡng chặt hơn thì dễ từ chối nhầm câu có đáp án. Nhóm em đặt giới hạn từ chối nhầm không quá 5%, đo được là 2,7% ạ. |
| 2 | Vậy 30% còn lại là bịa à? | Dạ, chưa kết luận như vậy được ạ. Đó là 7 trên 23 câu lọt qua bước kiểm tra căn cứ. Phía sau còn bước kiểm tra trích dẫn, nhưng nhóm em chưa đo cả chuỗi trên 23 câu này. |
| 3 | Khắc phục thế nào? | Dạ, tập chỉnh ngưỡng mới có 12 câu không có đáp án. Nhóm em sẽ tăng số câu này rồi chỉnh lại ngưỡng ạ. |

> **Để hiểu, không đọc:** giống bác bảo vệ soát vé. Soát lỏng thì người không có vé lọt vào (câu không có đáp án vẫn được trả lời). Soát quá chặt thì người có vé cũng bị đuổi (câu có đáp án bị từ chối). Nhóm mình chọn ít đuổi nhầm (2,7%), nên còn 7 trên 23 người không vé lọt qua.

**Chờ khoảng 3 giây**

| Nấc | Thầy hỏi | Trả lời rồi dừng |
|---|---|---|
| 1 | Sao chậm? | Dạ, một phần do bước xếp hạng lại gọi dịch vụ bên ngoài, mất khoảng 0,8 giây. Phần còn lại là tìm kiếm, chờ mô hình và đường truyền ạ. |
| 2 | Bỏ bước đó đi được không? | Dạ, được, vì có công tắc bật tắt ạ. Nhóm em giữ lại vì ưu tiên đúng hơn nhanh, nhưng chưa đo riêng nó đóng góp bao nhiêu. |
| 3 | Khắc phục thế nào? | Dạ, nhóm em sẽ chạy bộ xếp hạng ngay trên máy chủ để bớt thời gian gọi ra ngoài ạ. |

Hai câu có thể bị hỏi thêm:

| Thầy hỏi | Trả lời |
|---|---|
| Nói 3 giây, sao demo lâu thế? | Dạ, 3 giây là trung vị của 10 câu, phần lớn là câu từ chối. Ba câu có trả lời thì chờ chữ đầu tiên từ 3,4 đến 5,9 giây ạ. |
| Có nhanh hơn chatbot S-Link không? | Dạ, nhóm em chưa đủ căn cứ để nói là nhanh hơn ạ. Mới đo 10 câu, trong đó 7 câu là câu từ chối. |

**Mới đo trên một tài liệu**

| Thầy hỏi | Trả lời |
|---|---|
| Sao chỉ một tài liệu? | Dạ, đây là giới hạn của thực nghiệm ạ. Nên nhóm em chỉ kết luận so sánh hai cách trên cùng tài liệu, cùng bộ câu hỏi, chưa kết luận cho mọi văn bản của trường. |

### Hai lỗ hổng, không tự gợi ra, bị hỏi thì nhận thẳng

| Thầy hỏi | Trả lời |
|---|---|
| Từng cải tiến đóng góp bao nhiêu? | Dạ, nhóm em mới đo tổng thể: bật hết các cải tiến thì tăng từ 59 lên 87%. Từng cải tiến góp bao nhiêu thì nhóm em chưa đo riêng ạ. |
| Có công tắc bật tắt sao không đo? | Dạ, đây là thiếu sót của nhóm em ạ. Nhóm em mới đo tổng thể, tắt hết so với bật hết, và sẽ đo bổ sung từng phần. |
| Có người chấm lại câu trả lời không? | Dạ, chưa ạ. Nhóm em đã kiểm phần bằng chứng của bộ câu hỏi, còn câu trả lời mới chấm bằng công cụ tự động. Nên em chỉ kết luận về khâu tìm kiếm, chưa kết luận câu trả lời đúng bao nhiêu phần trăm. |

### Câu hỏi về trang so sánh

| Thầy hỏi | Trả lời |
|---|---|
| Trang này có phải cách đo ra 87% không? | Dạ không ạ, trang này chỉ để minh họa một câu. Khi đo, RAG cơ bản dùng bộ đoạn cắt theo độ dài cố định. Trên trang này hai bên dùng chung bộ đoạn, và có bật thêm bước sửa, viết lại câu bằng mô hình ngôn ngữ, lúc đo thì tắt. |
| Vậy số đo có đúng hệ thống đang demo không? | Dạ, số đo là của cấu hình chưa bật bước đó ạ. Bật thêm thì tốt lên hay kém đi, nhóm em chưa đo. |
| Em chọn câu có lợi cho mình à? | Dạ, đúng là nhóm em chọn câu thể hiện rõ khác biệt ạ. Vì vậy em không dùng nó làm bằng chứng, bằng chứng là 113 câu đo. |
| Thêm mô hình sửa câu thì có sửa sai ý không? | Dạ, có thể ạ. Bước sửa dấu có kiểm tra độ lệch với câu gốc, còn bước viết lại thì chưa. Vì vậy câu trả lời luôn kèm nguồn để đối chiếu ạ. |

### Câu hỏi về bốn slide thiết kế

| Thầy hỏi | Trả lời |
|---|---|
| Include và extend khác gì? | Dạ, include là bắt buộc, như Hỏi đáp phải đăng nhập. Extend là tùy chọn, như hỏi xong có thể xem nguồn hoặc không. |
| Sao hỏi đáp phải đăng nhập? | Dạ, để hệ thống biết khóa, ngành của sinh viên, vì quy định có thể khác nhau giữa các khóa ạ. Đăng nhập cũng để lưu lịch sử hội thoại riêng của từng người. |
| Đã đo tác dụng của khóa, ngành chưa? | Dạ chưa ạ, vì kho thực nghiệm mới có một tài liệu. |
| Sao tìm kiếm không phải use case? | Dạ, vì không ai trực tiếp thực hiện, đó là bước xử lý bên trong Hỏi đáp ạ. |
| Sao LLM là tác nhân? | Dạ, vì nó nằm ngoài hệ thống, nhóm em chỉ gọi tới ạ. |
| Mũi tên nét đứt ở slide 7 là gì? | Dạ, là phần này cần dùng tới phần kia, không phải thứ tự chạy. Thứ tự chạy nằm ở slide luồng RAG ạ. |
| Mũi tên "hủy" ở slide 7 là gì? | Dạ, khi quản trị viên thay văn bản thì các câu trả lời đã lưu liên quan bị hủy ạ. |
| Hình vẽ chỉ bộ sinh câu trả lời gọi LLM, sao demo dùng LLM để viết lại câu? | Dạ, đó là bước tùy chọn, bật tắt bằng cấu hình. Hình tổng thể chỉ vẽ luồng mặc định ạ. |
| Bảng nào quan trọng nhất? | Dạ, bảng `chunks`: lưu nội dung từng đoạn và dữ liệu để tìm kiếm ạ. |
| Sao cần `message_sources`? | Dạ, một câu trả lời dẫn nhiều đoạn, một đoạn được nhiều câu trả lời dẫn. Đây là bảng trung gian ạ. |
| Sao hai bảng cấu hình đứng riêng? | Dạ, vì đó là cấu hình chung, không thuộc người dùng hay tài liệu nào ạ. |
| Sao để vector chung PostgreSQL? | Dạ, để khi thay văn bản thì đổi trạng thái và hủy bộ nhớ đệm cùng lúc, không bị lệch ạ. |
| Hệ thống chạy đúng 14 bảng à? | Dạ, thiết kế là 14 bảng. Khi cài đặt có thêm một bảng phụ cho câu hỏi gợi ý ạ. |

### Câu hỏi về kỹ thuật và số liệu

| Thầy hỏi | Trả lời |
|---|---|
| Sao phải tìm bằng cả hai cách? | Dạ, tìm theo nghĩa hiểu được câu diễn đạt khác, nhưng yếu với số hiệu, tên khóa. Tìm theo chữ thì ngược lại. Hai cách bù cho nhau ạ. |
| Gộp hai kết quả thế nào? | Dạ, hai bên chấm điểm khác thang nên nhóm em gộp theo thứ hạng: đoạn đứng cao ở cả hai bên thì lên đầu. Phương pháp này tên là RRF ạ. |
| Sao chia theo Điều, Khoản? | Dạ, cắt theo độ dài dễ chặt đôi một quy định. Nhóm em tìm bằng đoạn nhỏ cho chính xác, rồi đưa đoạn lớn chứa nó cho mô hình để đủ ý ạ. |
| Một tài liệu thì sao tin được 87%? | Dạ, con số này chỉ đúng cho Sổ tay D26, dùng thật có thể thấp hơn. Nhưng hai bên chạy cùng câu hỏi, cùng tài liệu nên so sánh với nhau thì công bằng ạ. |
| Tăng 27 điểm là bao nhiêu câu? | Dạ, từ 67 lên 98 câu trên 113 câu ạ. |
| Trường dùng được ngay chưa? | Dạ, chưa ạ. Cần thêm tài liệu, nâng tỷ lệ từ chối đúng và nối với hệ thống đăng nhập của trường. |
| Câu hỏi đo ở đâu ra? | Dạ, mô hình ngôn ngữ sinh ra, nhóm em kiểm lại phần bằng chứng ạ. Nên có thể chưa giống hẳn cách sinh viên hỏi thật. |
| Có bảo đảm không bịa không? | Dạ, không tuyệt đối ạ. Nhóm em có ba lớp giảm rủi ro: kiểm tra căn cứ trước, yêu cầu chỉ dùng đoạn tìm được, và kiểm tra trích dẫn sau. |
| Có trích dẫn là chắc đúng à? | Dạ không ạ. Trích dẫn bảo đảm nguồn có thật. Độ bám nguồn đo được là 0,893, mục tiêu 0,9, nên sinh viên vẫn cần đối chiếu. |
| Chatbot S-Link không hiểu không dấu thật à? | Dạ, cả 5 câu đều bị từ chối. Nhưng nhóm em chỉ chắc nguyên nhân là cách viết ở câu tín chỉ, vì viết có dấu thì được trả lời. Hai cặp còn lại viết có dấu cũng bị từ chối ạ. |
| Đang trả lời mà văn bản bị thay thì sao? | Dạ, lượt đó vẫn trả lời, nhưng hệ thống thấy văn bản đã đổi nên không lưu lại cho người sau ạ. |
| Giả mã sinh viên khác thì sao? | Dạ, ứng dụng của trường ở đây là bản mô phỏng ạ. Thông tin gửi sang có chữ ký, có hạn và chỉ dùng một lần. Sai chữ ký thì không vào được ạ. |
| Ca kiểm thử nào chưa đạt? | Dạ, ca xóa tài liệu ạ. Thiết kế là chỉ đổi trạng thái, hiện hệ thống đang xóa hẳn. |

**Không biết thì nói:** *"Dạ, phần này nhóm em chưa đo nên em chưa dám kết luận ạ."* **Không tự mời** thầy cô cho câu khác chạy thử, chỉ làm khi được yêu cầu. Hỏi sâu về thuật toán: *"Dạ, phần này bạn Khánh phụ trách, em xin mời bạn trả lời ạ."*

---

## Những câu không được nói

| Đừng nói | Vì sao |
|---|---|
| "Nhanh hơn S-Link" | 7/10 câu đo là câu từ chối. Trong 3 câu có trả lời, hệ thống chậm hơn ở 2 câu. |
| "Tốt hơn ChatGPT" | Nhóm chưa đo và không phải mục tiêu. |
| "S-Link không biết từ chối" | Khảo sát ghi nhận S-Link có từ chối đúng. |
| "Chính xác 87%" | 87% là tỷ lệ đoạn đúng đứng đầu, không phải câu trả lời đúng. |
| "100% đúng" | 100% là có trích dẫn trỏ tới đoạn thật, không phải nội dung đúng. |
| "Tăng 27,4%" | Nói "tăng 27,4 điểm phần trăm". |
| "Nhờ xử lý không dấu nên lên 87%" | Tác dụng của bước này chưa đo riêng. |
| "Không bao giờ bịa" | Từ chối đúng mới đạt 69,6%. |

## Trước ngày bảo vệ

- [ ] Hai bạn thống nhất câu trả lời về phân công.
- [ ] Slide đã sửa theo prompt, PDF đã xuất lại.
- [ ] Đọc to và bấm giờ ít nhất ba lần, có Khánh thao tác demo cùng.
- [ ] Hai người hỏi đáp nhanh Phần 3, che cột trả lời.
- [ ] Vấp chỗ nào thì đổi sang lời của mình, giữ nguyên con số.
