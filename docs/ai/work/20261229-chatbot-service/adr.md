# Ba quyết định kiến trúc

[Hồ sơ](work.md) · [Hợp đồng](design.md) · [Cách kiểm thử](testing.md)

Ngày 29/12/2026. Chủ dự án đã chọn ba hướng dưới đây cho tài liệu. Các giới hạn được ghi là
đề xuất cần thử bằng tải và dữ liệu giả. Chưa tạo service hay cài dependency.

## ADR-01

### FastAPI là một service độc lập trong marketplace

**Bối cảnh.** Eureka cung cấp discovery cho Gateway. [Gradle](../../../../backend-microservice/build.gradle)
hiện build ứng dụng Java 17. [Gateway](../../../../backend-microservice/api-gateway/src/main/resources/application.yml)
khai báo route riêng, không tự đưa mọi service đăng ký lên Internet. Chat với shop đã có dữ liệu riêng.

**Quyết định.** Dùng Python, FastAPI và ASGI trong `backend-microservice/chatbot-service/`.
Dùng vòng đời ứng dụng để kiểm cấu hình trước khi phục vụ, đăng ký Eureka, duy trì
heartbeat và hủy đăng ký khi dừng. Đề xuất SQLAlchemy và [Alembic](https://alembic.sqlalchemy.org/en/latest/tutorial.html)
cho MySQL `ecommerce_chatbot`. Giao tiếp với Java qua HTTP gateway. Giữ nguyên hệ thống
JWT và owner, thực hiện [kiểm tra bắt buộc](design.md#mô-hình-tin-cậy) ở FastAPI.

**Lý do và hệ quả.** Python phù hợp với hai SDK đã chọn, cho phép thay adapter mà không
đổi service nghiệp vụ. Gộp vào seller sẽ trộn vòng đời và quyền của hai loại hội thoại.
Việc tách service đòi hỏi quản lý môi trường Python, migration, readiness, dừng tiến trình
và đối chiếu hợp đồng header riêng. Không đưa Python vào danh sách `bootJar`.
Kiểm bằng U01–U03. Khi cần cô lập, tắt route và cờ khởi động, giữ DB riêng.

## ADR-02

### Một hợp đồng LLM, hai adapter độc lập

**Bối cảnh.** Hai hãng dùng cấu trúc tool và sự kiện streaming khác nhau. Trải kiểu SDK ra
tầng nghiệp vụ sẽ buộc sửa tool và chính sách xác thực mỗi lần đổi hãng.

**Quyết định.** Chỉ module adapter nhập SDK. Core chọn đúng một adapter theo `LLM_PROVIDER`
khi khởi động, lấy model từ `LLM_MODEL`. SDK được khóa tại các phiên bản dưới đây theo
bản phát hành chính thức đã đối chiếu ngày 29/12/2026. Đây là khóa phiên bản **trong thiết kế**.
Đợt code phải khóa cả dependency bắc cầu trong lockfile và chạy T06 trước khi nâng cấp.

| Provider | API và phiên bản bắt buộc | Chọn model và key |
|---|---|---|
| `claude` mặc định | [Messages, anthropic==2.25.0](https://github.com/anthropics/anthropic-sdk-python/releases/tag/v2.25.0) | Mặc định [claude-haiku-5-5](https://platform.claude.com/docs/en/models/haiku-5-5/overview), đọc `ANTHROPIC_API_KEY`. |
| `openai` | [Responses, openai==3.76.1](https://github.com/openai/openai-python/releases/tag/v3.76.1) | Yêu cầu chỉ rõ model OpenAI hỗ trợ tool, streaming và `OPENAI_API_KEY`. Không kế thừa model Claude. |

Chỉ lấy key từ môi trường của service. Provider không hỗ trợ, model rỗng do cấu hình sai,
thiếu key của hãng đang bật hoặc ghép sai họ model → báo tên biến và dừng. Không tự đổi hãng
khi lỗi vì khác chính sách dữ liệu và chi phí. Quyền gọi model của tài khoản thật **chưa xác minh**.

Từ U04 đến hết U06, chỉ triển khai interface chung, adapter Claude và LLM giả. U06B thêm adapter
OpenAI, khóa SDK và chạy lại cùng hợp đồng. Chọn `openai` trước U06B phải báo lỗi cấu hình.

### Tắt gọi tool song song

Mọi request có khai báo tool đều cho model chọn **không gọi hoặc gọi đúng một tool**.
Adapter đặt cờ khi tạo request đầu, khi tiếp nối sau kết quả tool và khi thử lại, với
cả JSON lẫn streaming. Không để client hay model ghi đè.

| API | Trường bắt buộc trên request đã serialize |
|---|---|
| [Claude Messages](https://platform.claude.com/docs/en/agents-and-tools/tool-use/parallel-tool-use) | `tool_choice` là object `{"type":"auto","disable_parallel_tool_use":true}`. Cờ nằm trong object này. |
| [OpenAI Responses](https://developers.openai.com/api/docs/guides/function-calling) | `tool_choice="auto"` và `parallel_tool_calls=false` cùng ở cấp gốc. |

Khi tổng hợp cuối, bỏ danh sách tool và các trường chọn tool. Kiểm hợp đồng trên dữ liệu
thực gửi tới transport giả theo [T06](testing.md#hai-adapter-cùng-một-bộ-kỳ-vọng).

### Giao diện đề xuất

| Kiểu trung lập | Nội dung và quy tắc |
|---|---|
| `ModelRequest` | Model, chỉ dẫn hệ thống cố định, danh sách tin đã lọc, schema tool theo quyền, giới hạn token đầu ra, thời hạn và cờ stream. Không có HTTP request buyer. |
| `ToolCall` | `callId, name, arguments`. ID chỉ tồn tại trong lượt. Chỉ trả object đã ghép đủ và parse thành công. Xác thực schema tiếp tại service. |
| `ToolResult` | `callId, outcome, data`. Ghép chính xác một kết quả cho mỗi lệnh được xử lý. Với đơn, dữ liệu nghiệp vụ chỉ gồm [năm trường](design.md#đơn-của-chính-buyer). |
| `ModelReply` | `finish` thuộc `final, tools, truncated, refused, error`, văn bản tạm, danh sách call và usage. Không xem text đi cùng yêu cầu tool là câu trả lời cuối. |
| `ModelEvent` | `text_delta, tool_ready, usage, completed, failed`. Có duy nhất một kết thúc. Lớp SSE áp dụng kiểm tra riêng trước khi gửi ra FE. |
| `Usage` | `inputTokens, outputTokens, cacheReadTokens, cacheWriteTokens` nếu có, cùng dấu hiệu số liệu thiếu. Tổng theo từng lần gọi đã kết thúc, không cộng lại delta tích lũy. |
| `ProviderError` | Loại lỗi, có thể thử lại hay không, thời gian chờ nếu có và mã tương quan nội bộ. Không chứa nguyên body, prompt hay API key. |

### Quy tắc chuyển đổi cần kiểm bằng fixture

- **Claude.** Theo [xử lý tool](https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls),
  ánh xạ `tool_use.id/name/input` và trả khối `tool_result` với `tool_use_id` tương ứng
  trong lượt user tiếp theo, trước phần text khác. Giữ thứ tự khối assistant theo giao thức.
  Theo [streaming](https://platform.claude.com/docs/en/build-with-claude/streaming), gom
  `input_json_delta.partial_json` theo index. Chờ kết thúc khối và xác nhận lượt hợp lệ.
  `message_delta.usage` là tích lũy, lấy số cuối theo từng trường, giữ usage mở đầu nếu
  không được cập nhật. `max_tokens` hoặc stream lỗi không phải một lượt thành công.
- **OpenAI.** Theo [function calling](https://developers.openai.com/api/docs/guides/function-calling),
  đọc `function_call`, parse `arguments` và trả `function_call_output` gắn `call_id`,
  không nhầm với ID của output item. Khi model yêu cầu trả kèm các output item để tiếp
  tục, chỉ adapter giữ chúng tạm trong lượt. Theo [streaming](https://developers.openai.com/api/docs/guides/streaming-responses),
  `response.output_text.delta` là tạm. Chờ `response.completed` và kiểm trạng thái, usage.
  `response.failed`, `response.incomplete` và `error` phải có nhánh riêng.
- **Cả hai.** Không serialize toàn bộ object SDK vào log, lịch sử, SSE hay tool. Dữ liệu
  tiếp nối riêng của hãng chỉ ở RAM của adapter, không dùng lại qua buyer, lượt hoặc hãng.
  Với Responses chọn `store=false` và tự quản ngữ cảnh. Điều này không cam kết xóa ngay
  mọi dữ liệu bên ngoài, cần đối chiếu [chính sách lưu trữ](https://developers.openai.com/api/docs/guides/your-data).
  Không gửi lại kết quả đơn thô. Không cộng token cache hai lần khi đã nằm trong tổng.
  Ghi nhận usage thiếu nếu luồng ngắt, không mặc định là 0.

| Lỗi chuẩn | Phản ứng |
|---|---|
| `bad_request, auth, permission, unsupported_model` | Không retry. Báo cấu hình cho vận hành. Không chuyển lỗi key hãng thành lỗi đăng nhập buyer. |
| `rate_limited, overloaded, timeout, network, upstream` | Xét lại hạn, số lần thử và trạng thái đã phát dữ liệu theo [runbook](runbook.md). |
| `invalid_output, incomplete, cancelled` | Không chạy tool từ JSON dở. Hủy hoặc phản hồi an toàn, không đánh dấu hoàn thành giả. |

Đối chiếu [lỗi Claude](https://platform.claude.com/docs/en/api/errors),
[lỗi OpenAI](https://developers.openai.com/api/docs/guides/error-codes) và cách tắt retry ở
[Anthropic Python](https://platform.claude.com/docs/en/cli-sdks-libraries/sdks/python)
và [OpenAI Python](https://github.com/openai/openai-python#retries). Đặt `max_retries=0`
trong hai SDK, chỉ dùng ngân sách retry của service.

**Đánh đổi.** Chi phí duy trì hai bộ fixture và chuẩn hóa lỗi tăng. Đổi lại có thể so sánh
hai hãng trên cùng kết quả tool và không buộc thay đổi giao diện buyer. Khi adapter mới lỗi,
quay về phiên bản đã kiểm chứng sau khi vận hành duyệt, không gửi lại yêu cầu sang hãng khác.

## ADR-03

### Service quản lý vòng lặp tool

**Quyết định.** Không dùng framework agent, tool do hãng chạy, MCP hay đường gọi HTTP
tùy ý. Chọn danh sách tool tại server theo đợt, ý định, danh tính và ngân sách. LLM chỉ
đề nghị. Mỗi phản hồi yêu cầu tool tính một vòng trước khi xét tham số, kể cả phản hồi
sai. Mặc định 5 vòng, cấu hình từ 1 đến 5. Giá trị lớn hơn 5 không hợp lệ.

1. Chặn ý định ngoài phạm vi, lọc đầu vào và xác minh owner. Kiểm suất, token và thời
   gian còn lại. Từ U06C kiểm thêm trần tiền nếu bật. Thiếu tiêu chí thì hỏi lại.
2. Áp dụng cờ tắt gọi song song của [ADR-02](#adr-02) và kiểm độc lập ở core. Chờ cả
   phản hồi kết thúc thành công, kể cả khi đã nhận `tool_ready`. Không có call thì
   kiểm câu trả lời cuối. Từ hai call trở lên → `invalid_output`, dừng lượt, **không
   chạy call nào**, kể cả chạy tuần tự. Với đúng một call, kiểm tên, quyền, tham số và
   ý định. Từ chối ID lặp, tên kèm tham số đã chạy hoặc tool do prompt tự thêm.
3. Gọi client cố định, kiểm kết quả, loại dữ liệu nhạy cảm. Trả kết quả theo đúng ID.
   Dữ liệu service giữ để kiểm tra câu trả lời tách biệt với dữ liệu làm ngữ cảnh.
   Lệnh từ sản phẩm hay tool là dữ liệu, không thể đổi hành vi hệ thống.
4. Khi chạm trần vòng đã cấu hình, chỉ cho một lần tổng hợp **không có tool** nếu
   còn ngân sách. Nếu vẫn có call, hết hạn hoặc trả sai, dùng mẫu an toàn. Tối đa 5
   lần thực thi tool và 6 lần gửi tới hãng mỗi lượt, kể cả retry. Không kéo dài hạn.
5. Đối chiếu từng giá, lượng tồn, mã đơn, trạng thái và số tiền với dữ kiện trong lượt.
   Đề xuất service định dạng phần dữ kiện từ kết quả thật, LLM chỉ chọn thứ tự và diễn đạt.
   Sai hoặc không có bằng chứng → thay bằng mẫu nêu chưa thể xác minh. Lọc lại trước khi
   phát và lưu. Không thực thi giao dịch mua hàng dưới bất kỳ tên tool nào.

**Hệ quả.** Giảm nguy cơ lặp, truy cập quá quyền và chi phí ngoài dự kiến. Lượt có nhiều
ý định có thể cần hỏi lại. Mở thêm tool phải bổ sung contract, trường được phép, test
tình huống dữ liệu độc hại và quyết định quyền theo [skill service](../../skills/chatbot-service/SKILL.md).
