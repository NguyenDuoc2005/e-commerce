# Gom công cụ backend local và E2E

Ngày 30/12/2026 · Phần tổ chức công cụ đã hoàn tất; xem kết quả và giới hạn ở cuối hồ sơ.
Các lượt smoke bị chặn và lượt đã đạt được giữ riêng theo thời điểm kiểm chứng.
Mốc nguồn `5d9975d`, giữ thay đổi U02 và seed chưa commit.

## Inception và quyết định

Chủ dự án giao tự thiết kế, dọn file thừa, triển khai và tự review cấu trúc
`backend-microservice/`. Quyền tự chủ trong phiên bao gồm di chuyển/xóa script thừa;
không bao gồm reset DB, chạy E2E ghi đơn/thanh toán hoặc commit/phát hành.

Hiện có 20 script PowerShell rời ở gốc backend, nguồn SQL demo riêng với manifest/engine,
wrapper E2E clean gọi thẳng full và TXT trùng tài liệu nhưng khuyên xóa DB. Gradle,
IntelliJ, Python test và tài liệu tham chiếu các đường dẫn cũ. E2E full restart service
bằng `.run.cmd` trong khi runner mới không sinh file chứa credential nữa.

Chọn một entry point `dev.ps1`, triển khai tách dưới `tools/local`, `tools/database`,
`tools/e2e`, `tools/demo_seed` (gồm datasets). Không dồn nghiệp vụ test thành một file
khổng lồ. Giữ E2E riêng từng flow vì assertion khác nhau. Xóa wrapper clean, wrapper
reset-and-run, TXT hướng dẫn cũ và wrapper demo-data thay bằng command chung.
Giữ reset DB chuyên dụng trong tools/database cho thao tác chủ đích, không gọi từ up.
Giữ Compose/Gradle wrapper/module và các file mount hạ tầng đang dùng đúng chỗ;
không đụng `.env`, cache, logs, build hoặc dữ liệu DB.

## Tiêu chí và kiểm tra

| AC | Điều kiện đạt |
|---|---|
| AC-01 | Gốc backend chỉ có một script PowerShell public; help và danh sách E2E không ghi dữ liệu. |
| AC-02 | 11 script E2E có hành vi riêng còn đủ; đường dẫn Compose/config và restart hợp runner hiện tại. |
| AC-03 | Runtime và seed chạy với đường dẫn mới, không phụ thuộc cwd; manifest/scaffold/validation không trỏ gốc cũ. |
| AC-04 | Gradle/IntelliJ, chatbot preflight và stop xác định đúng repo/service, giữ bảo mật và trạng thái U02. |
| AC-05 | Không còn tham chiếu thực thi/tài liệu hiện hành bị gãy; xóa chỉ file trùng hoặc không dùng có bằng chứng. |
| AC-06 | Test tooling/chatbot/docs, parse PowerShell, mock dispatch và smoke read-only stack đạt; ghi rõ E2E ghi dữ liệu chưa chạy. |

## Construction và Operations

Tiếp tục sau gián đoạn bằng status, diff staged/unstaged, file mới và hai hồ sơ tooling/seed.
Không có staged diff. Phần di chuyển, entry point và tài liệu đã có được giữ lại;
không làm lại seed/U02, không khôi phục đè file và không commit.

### Kết quả theo tiêu chí

| AC | Bằng chứng ngày 30/12/2026 |
|---|---|
| AC-01 | **PASS** Gốc backend chỉ còn `dev.ps1` là PowerShell entry point. Help và E2E mặc định chỉ liệt kê. Test kiểm từ cwd khác, dispatch thật với fixture và lỗi native trả về caller. |
| AC-02 | **PASS** Đủ 10 flow nghiệp vụ + full. So với HEAD, 7 flow chỉ chuyển chỗ, nội dung không đổi; checkout/dispute/order-payout sửa root Compose/config; full sửa root, danh sách Eureka và restart qua runtime hiện tại, không dùng `.run.cmd`. Đây là kiểm di chuyển/dispatch, không phải kết luận E2E nghiệp vụ PASS. |
| AC-03 | **PASS** 24 test seed, manifest/scaffold và launcher fixture đạt. SQL gốc chuyển chỗ vẫn giống HEAD sau chuẩn hóa CRLF/LF. `dev.ps1 seed -Task verify` trực tiếp từ root đạt với Docker được cấp quyền: 20 nhóm bảng của 9 service có DB, gồm chatbot 4 conversation/8 turn/16 message. |
| AC-04 | **PASS** Gradle help offline nạp build thành công với JDK 17; test đối chiếu target local, helper chatbot xác định đúng service/logs và preflight thiếu token dừng trước tác dụng phụ. Shared IntelliJ vẫn gọi task Gradle hiện có. 74 test chatbot đạt; không đổi code/history U02 trong lần tiếp tục này. |
| AC-05 | **PASS** Không còn tham chiếu đường dẫn script gốc cũ trong source/tài liệu hiện hành đã rà. 16 Markdown thay đổi/mới có đủ target tương đối. Checker tài liệu đạt; đã bỏ nhận xét lỗi thời về đường dẫn BE trong bản đồ repo và tên lệnh demo-data trong runbook local. |
| AC-06 | **PASS** 13 test tooling (gồm parse mọi PowerShell tool), 24 test seed, 74 test chatbot, 21 test checker tài liệu. `status` báo 12 service UP. Smoke qua API đạt tìm kiếm, lịch sử hai buyer, chặn truy cập chéo 404 và 3 route FE. `git diff --check` đạt. |

### Review và phần hoàn thiện sau gián đoạn

- Phát hiện `ensure_frontend()` gọi `npm ci` theo cwd caller: máy đã có node_modules
  che khuất lỗi lần cài đầu. Sửa `npm --prefix <FE tuyệt đối> ci`; test fixture xác nhận
  đúng thư mục cài và đúng cwd khi bật Vite, không chạy npm thật.
- Thêm test gọi thực entry point với script giả: cờ SkipBuild/WithChatbot tới đúng
  child từ cwd khác; native exit 7 làm entry point thất bại. Test không bật service thật.
- Tự review P0/P1 trong phạm vi đường dẫn, dispatch, lifecycle và dữ liệu: không phát
  hiện lỗi chặn mới còn lại. Các flow nghiệp vụ giữ assertion sẵn có; không sửa saga,
  giá/tồn, API, schema, migration hoặc event để làm test đạt.
- Giữ Compose, module, Gradle wrapper và file mount đúng chỗ. Không xóa cache/runtime,
  logs, `.env`, crash log, dữ liệu DB hoặc thay đổi ngoài phạm vi hiện có.
- File bị bỏ có lý do rõ: clean chỉ gọi full; reset-and-run trùng orchestration nhưng
  mặc định phá dữ liệu; TXT trùng hướng dẫn reset. SQL/runner/flow cần thiết được chuyển
  vào tools, không mất nội dung. Hướng dẫn thay thế ở [tools/README.md](../../../../backend-microservice/tools/README.md).

### Lệnh kiểm chứng và giới hạn

Từ root repo, trên Windows:

```powershell
.\backend-microservice\dev.ps1 test -Suite tooling
.\backend-microservice\dev.ps1 test -Suite seed
.\backend-microservice\dev.ps1 test -Suite chatbot
.\backend-microservice\dev.ps1 status
.\backend-microservice\dev.ps1 e2e -Flow smoke
.\backend-microservice\dev.ps1 seed -Task verify
python -B docs/ai/check_docs.py
python -B -m unittest discover -s docs/ai/tests -p test_*.py
git diff --check
```

Gradle từ backend: dot-source `tools/local/java.ps1`, dùng `Resolve-LocalJava` để chọn
JDK 17 trong process, rồi `gradlew.bat help --no-daemon --offline --max-workers=1`.
Lần đầu dùng JAVA_HOME mặc định JDK 11 thất bại; chạy lại với JDK 17 đạt. Không đổi
cấu hình Java toàn máy. Pytest có 2 warning deprecation thư viện, không có test lỗi.

Docker bị sandbox chặn ở lần đầu. Verify gọi qua PowerShell lồng vẫn báo lỗi docker;
CLI Python trực tiếp từ cả root/backend và `& .\backend-microservice\dev.ps1 seed
-Task verify` trực tiếp sau cấp quyền chạy ngoài sandbox đều exit 0. Không suy từ lỗi
truy cập công cụ thành lỗi dữ liệu, không xuất mật khẩu để chẩn đoán.

Full/domain E2E ghi dữ liệu, restart service và thao tác Kafka Connect **chưa xác minh**
trong lần dọn này; không chạy vì yêu cầu hiện tại là tổ chức thư mục. Không lặp lại
MySQL integration hoặc up/apply đã hoàn tất trong việc seed trước đó. Kết quả runtime
ở đây chỉ xác nhận health/API/verify chỉ đọc tại thời điểm kiểm tra, không khẳng định
mọi nghiệp vụ thanh toán, CDC hoặc email hoạt động.

### Bàn giao và hoàn tác

Hướng dẫn dùng: [tools](../../../../backend-microservice/tools/README.md). Không đổi
API/schema/config ứng dụng; thay đổi đường dẫn công cụ và cách gọi local. Không restart
stack, seed, reset hay deploy trong lần tiếp tục này. Quyền tự review của chủ dự án
đã được dùng trong phạm vi dọn tooling; chưa commit/merge/phát hành.

Nếu cần quay lại layout cũ: di chuyển đúng script từ local/database/e2e về root,
khôi phục tham chiếu/đường dẫn của riêng phần tooling và nơi gọi tương ứng. Giữ thay
đổi runtime bảo mật/seed và U02 hiện có; không dùng reset/clean toàn working tree.
Hoàn tác code không hoàn tác dữ liệu demo. Bước tiếp chỉ là chủ dự án xem diff và giao
commit nếu muốn; không có kiểm tra bắt buộc còn bị chặn trong phạm vi dọn thư mục.

### Cập nhật kiểm chứng khi tiếp tục cùng ngày

Giữ nguyên kết quả các lượt trước ở trên để tra cứu lịch sử; chúng không được dùng
để kết luận trạng thái runtime hiện tại. Khi tiếp tục, đã đọc status, diff staged
(rỗng), unstaged và file mới; giữ phần chuyển thư mục/seed/U02 đã làm.

Phần hoàn thiện thêm:

- Thêm [hướng dẫn E2E](../../../../backend-microservice/tools/e2e/README.md): E2E là gì,
  từng flow, cách truyền tham số, fixture và các thao tác ghi dữ liệu. README tools
  liên kết tới đó. Giữ 11 script flow riêng dưới một đầu lệnh `dev.ps1 e2e`.
- Đổi lệnh start/stop chính trong RUN_PROJECT_LOCAL sang `dev.ps1`. Sửa mô tả credential
  lỗi thời trong báo cáo hệ thống cho đúng cách runner hiện tại dùng môi trường tiến trình.
- Review phát hiện hàm xác định tiến trình Java chỉ tìm chuỗi repo và module, có thể
  khớp repo gần tên như `e-commerce-copy` hoặc shell. Đã giới hạn java.exe/javaw.exe và
  dấu phân cách ngay sau đường dẫn repo, giữ so khớp đường dẫn không phân biệt hoa thường.
  Test PowerShell chạy hàm thật với 6 trường hợp, không dừng tiến trình thật.
- Làm rõ giới hạn có sẵn: stop dừng backend; FE do up bật nền cần dừng Vite riêng.
  Không thêm hành vi dừng Docker/FE vào việc sắp xếp thư mục.

Kết quả chạy lại tại root repo:

| Kiểm tra | Kết quả hiện tại |
|---|---|
| `python -B -m unittest discover -s backend-microservice/tools/tests -p test_*.py` | **PASS**, 14 test, gồm parse các PowerShell tool, dispatch và ownership. |
| `python -B -m unittest discover -s backend-microservice/tools/demo_seed/tests -p test_seed.py` | **PASS**, 24 test. |
| Pytest boundary/history, cùng lệnh đã ghi ở hồ sơ seed | **PASS**, 74 test, 2 warning deprecation thư viện. Không sửa mã nghiệp vụ chatbot trong lượt này. |
| `python -B -m unittest discover -s docs/ai/tests -p test_*.py` | **PASS**, 21 test. |
| `python -B docs/ai/check_docs.py` và kiểm UTF-8/khoảng trắng file mới | **PASS**. |
| `git diff --check`, `git diff --cached --check` | **PASS**. |
| `dev.ps1 status` | **BLOCKED** kiểm runtime: 12 endpoint health UNAVAILABLE, exit 1. Kiểm lại ngoài sandbox cũng cùng kết quả; chưa xác minh nguyên nhân service chưa chạy hay điều kiện môi trường khác. |
| `dev.ps1 e2e -Flow smoke` | **BLOCKED**: exit 1 ở bước health, chưa tới assertion nghiệp vụ. Không dùng kết quả PASS cũ thay cho bằng chứng hiện tại. |

AC-01 đến AC-05 giữ bằng chứng offline đạt trong phạm vi di chuyển/dispatch;
AC-06 còn chặn smoke thật nên trạng thái tổng hiện tại là BLOCKED. Không chạy lại up,
apply, reset hoặc domain/full E2E để kiểm refactor thư mục; không thay đổi API/schema/config
nghiệp vụ, dữ liệu hoặc trạng thái duyệt U02. Không commit/phát hành.

Bản sao tài liệu trước sửa có SHA256 khớp ở `ai-docs-pending/backend-tooling-resume-*`
(đã Git ignore). Sandbox chỉ cho ghi trong workspace nên bản sao chờ tại đây; manifest
ghi đích backup mong muốn dưới `$HOME/ai-docs-backup/`. Bản sao không thuộc patch.

Bước còn lại: khi stack demo truy cập được, chạy `dev.ps1 status` và `dev.ps1 e2e
-Flow smoke`, ghi kết quả rồi đóng AC-06. Không cần làm lại phần chuyển thư mục.
Giữ cách hoàn tác từng file đã ghi ở trên, không reset/clean toàn working tree.


### Sửa lỗi up sau khi service UP

Chủ dự án chạy `dev.ps1 up`, báo `all 12 services registered` rồi HTTP 503.
Gateway log ghi `No servers available for service: chatbot-service` lúc 11:17:34.
Source gọi verify_history sau sync search; GET qua gateway chưa có retry, trong khi
Eureka đăng ký UP chưa bảo đảm cache load-balancer gateway đã cập nhật. Health và
search sau đó trả 200, khớp lỗi định tuyến tạm thời lúc khởi động.

Sửa hẹp tools/demo_seed/search.py: GET thử lại 502/503/504 và lỗi kết nối/timeout trong
ngân sách chờ 90 giây. Helper không replay POST/reindex; 401/403/404 và lỗi dữ liệu
vẫn trả ngay. Timeout báo route và mã HTTP, bỏ query, không xuất token/payload.
Không chạy lại up/seed/reset hoặc sửa DB/alias để chẩn đoán.

Bằng chứng tại lượt sửa readiness:

- **PASS** 29 test seed, gồm 5 ca readiness: phục hồi sau 503/502/504/lỗi kết nối,
  giữ nguyên lỗi quyền, không replay POST, timeout hữu hạn và không lộ credential.
- **PASS** status ngoài sandbox: 12 service UP; smoke exit 0, search 4 sản phẩm,
  lịch sử hai buyer tách nhau, truy cập chéo 404, ba route frontend HTTP 200.
- **PASS** checker tài liệu, diff và UTF-8/khoảng trắng.

Kết quả này thay chặn smoke của lượt trước tại thời điểm đó; không khẳng định runtime
hiện tại từ báo cáo cũ. Cold start đầy đủ sau sửa chưa chạy lại; nhánh startup race
được tái hiện bằng fixture. Có thể hoàn tác riêng retry/thông báo và test, không cần
rollback DB. Đoạn ghi chú trước bị mất dấu do encoding đã được sửa lại trước commit.

### Script chạy U03 và quyền commit

Theo yêu cầu tiếp theo, thêm `run-chatbot.ps1` ở root: dừng backend cũ, chuẩn bị MySQL,
xoay mật khẩu hai account chatbot riêng, migrate head và kiểm schema/quyền trước khi
gọi runner. Không seed demo hoặc bật FE. Các credential không ghi vào file/log.
Đã bỏ nhập mật khẩu, tự đọc cấu hình container. Sửa lỗi PowerShell 5.1 bọc mảng JSON
thành mảng lồng: 5 fixture offline đạt; đọc cấu hình Docker và SELECT 1 xác thực đạt,
không in credential. Chưa chạy lại toàn bộ script sau sửa; startup/migration/GRANT
thực tế qua script này **chưa xác minh**. Không dùng parse/fixture thay bằng chứng đó.

Chủ dự án hiện yêu cầu “commit hết”, cho phép commit toàn bộ thay đổi tooling, seed,
U03 và script root đang có. Không bao gồm secret, logs, cache, backup hoặc phát hành.
U02 giữ commit riêng `b330674`. Chạy lại trước commit: 122 test chatbot, 29 test seed,
14 test tooling, 21 test checker tài liệu, pip check và parse PowerShell/script root.
Kết quả kiểm chứng U03 chi tiết giữ ở hồ sơ chatbot. Không sang U04 hoặc chạy stack
để thực hiện commit. Không coi quyền commit là xác nhận người dùng đã nghiệm thu U03.
