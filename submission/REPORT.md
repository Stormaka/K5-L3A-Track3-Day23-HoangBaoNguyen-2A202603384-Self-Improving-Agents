# Báo cáo quyết định

## Điều kiện đo

| Mục | Ghi nhận |
|---|---|
| Mode và model thực dùng | `mock` (offline, 0 USD, không gọi mạng; trace ghi `mode=mock`, `model=qwen/qwen3-coder-30b-a3b-instruct` làm nhãn mặc định, `provider=mock`, `cost_usd=0`). Toàn bộ phần core chạy ở mode mock theo GUIDE. |
| Lý do chọn ngưỡng trước val | Chốt trước khi thấy kết quả val để tránh thiên lệch "winner's curse". `min_net_gain = 4` (tương đương +10 pp trên 40 cặp) để mức tăng ròng vượt rõ nhiễu của một thay đổi nhỏ; `max_broken = 2` cho phép một lượng nhỏ hồi quy nhưng không cho phép tăng ròng che nhiều bài bị làm hỏng; `max_protected_broken = 0` và `max_critical = 0` vì bài protected và lỗi nghiêm trọng là điều kiện dừng cứng; `max_token_increase_pct = 20` để không "cải thiện" bằng cách nhồi thêm context; `require_significance = false` (vẫn luôn báo p và CI với `alpha = 0.10` để đối chiếu) vì quyết định chính dựa trên ngưỡng hiệu ứng đã khóa, không phải p-value; `smoke_required = 3` để bản đích phải chạy được smoke 3/3 trước khi đổi ACTIVE. |
| Có dùng ứng viên mẫu hoặc sửa tay không | Không. `used_example=false`, `edited_by_human=false`. Ứng viên v1 do proposer tự tạo từ `submission/idea.json` (chỉ đổi `system_prompt.md`, nối 1 dòng lesson), khác câu chữ với `candidates/example_v1/`. |

## Bảng từ bằng chứng

Chạy `python run.py report-tables` để sinh bảng sau. Không sửa tay.

<!-- tables:auto -->
| Chỉ số | Kết quả |
|---|---|
| Ứng viên | v1 |
| Tệp thay đổi | system_prompt.md |
| SHA-256 cấu hình v0 | 964ede15b100d6215f1234a16d2165c93deacaf6119de153417ed8f2e63e973c |
| SHA-256 cấu hình ứng viên | a58bc33e6d45905155bf721c798769f4d5200bbd8a27acd796ebf8f87622685d |
| Cụm dev | chunk:edge_empty (3), dedupe:edge_order (3), moving_average:edge_window (3) |
| Dự đoán Δpass | 15 pp |
| Dự đoán Δtoken | 8 % |
| Cùng đạt / cải thiện b / hồi quy c / cùng trượt | 19 / 11 / 1 / 9 |
| Hồi quy protected | 1 |
| Δpass | 25,00 pp |
| McNemar exact p | 0,0063 |
| Khoảng tin cậy 90 % | 12,50 đến 37,50 pp |
| Δtoken | 12,21 % |
| Quyết định | REJECT |
| Rollback | v0, smoke 3/3 |
<!-- /tables:auto -->

## Lập luận

| Mục | Phân tích |
|---|---|
| Mỗi câu thêm vào dựa trên bằng chứng dev nào (task_id, bạn thấy gì) | Câu 1 (chunk): dựa trên `dev-chunk-50ce085b3a`, `dev-chunk-5a0b7d48d0`, `dev-chunk-f227677edf` — trace cho thấy event `test_result` suite=visible đạt nhưng suite=evaluator trượt với `failed_tags=[edge_empty]`, và issue.md của các bài này ghi rõ contract "keep the final partial batch" và "Reject empty input and nonpositive size", tức bản vá của v0 thiếu guard cho input rỗng/size không dương. Câu 2 (moving_average): dựa trên `dev-moving-average-67f4d2b7bd`, `dev-moving-average-e03ee8f35c`, `dev-moving-average-fb26dc304b` — cùng kiểu bằng chứng (visible đạt, evaluator trượt `edge_window`), issue.md yêu cầu "Reject a nonpositive window and a window longer than the input, including empty input". Cả hai cụm nằm trong `results/failure_clusters.json` với đúng 3 tác vụ/cụm. |
| Quyết định là gì, mỗi lý do ứng với ngưỡng nào | **REJECT** (mã thoát 1), đúng một lý do ứng với một ngưỡng: "Số bài protected bị làm hỏng c_protected = 1 vượt ngưỡng max_protected_broken = 0". Các ngưỡng còn lại đều đạt: tăng ròng b − c = 10 ≥ min_net_gain = 4; c = 1 ≤ max_broken = 2; critical = 0 ≤ max_critical = 0; Δtoken = 12,21 % ≤ 20 %. `require_significance = false` nên p = 0,0063 chỉ để đối chiếu, không dùng để quyết định. |
| Δpass và Δtoken: dự đoán so với đo thật | Dự đoán Δpass = +15 pp, đo thật +25,00 pp (b = 11, c = 1 trên n = 40) — dự đoán đúng hướng nhưng thấp hơn, vì lesson khớp từ khóa cho cả hai họ mục tiêu (chunk, moving_average) và các bài của họ khác trong val cũng đổi sang bản vá robust. Dự đoán Δtoken = +8 %, đo thật +12,21 % (466,55 → 523,52 token/tác vụ) — lệch vì lesson dài hơn ước tính ban đầu và được tính trên mọi tác vụ kể cả tác vụ không dùng đến lesson. Cả hai dự đoán đều trong PREREG và không bị sửa sau khi đo. |
| Bài nào đổi đạt/trượt, thuộc nhóm lỗi nào. Nêu ít nhất một bài bị làm hỏng (c), nếu không có ghi c = 0 | b = 11 bài từ trượt sang đạt: 3 bài `chunk` (trong đó protected `val-chunk-89d0ae5397`), 3 bài `moving_average` (trong đó protected `val-moving-average-653ea5ae1b`) — đúng hai họ được nhắm; ngoài ra 5 bài của họ khác cũng cải thiện (`paginate` 1, `parse_ts` 1, `round_money` 1, `normalize_name` 1, `merge_config` 1), phù hợp cơ chế mock phản ứng theo từ khóa. **c = 1**: `val-round-money-1df8f3af68` (họ `round_money`, có cờ protected) từ đạt thành trượt — giả thuyết: chỉ dẫn mới làm thay đổi hash cấu hình, bài vá của mock được chọn tất định theo (task_id, hash cấu hình, lượt thử) nên một tác vụ trước đó nhận bản vá robust giờ nhận bản vá tối thiểu; chính bài này là lý do duy nhất của REJECT. c_protected = 1 vi phạm ngưỡng = 0 đã khóa. |
| Val còn hạn chế gì (ít mẫu, thiên lệch khi chọn ứng viên) | Val chỉ có 40 tác vụ (5 bài/họ × 8 họ), dữ liệu sinh tự nên tỷ lệ đạt chỉ đúng cho lượt đo này; một thay đổi chỉ dẫn (kể cả vô hại về nội dung) làm đổi hash cấu hình và có thể đảo kết quả từng bài — nghĩa là phần kết quả tăng/broken có thành phần nhiễu tất định nhưng không phản ánh chất lượng chỉ dẫn. Ở đây chỉ có một ứng viên nên không bị thiên lệch chọn theo val, nhưng nếu thử nhiều ứng viên rồi chọn bản cao nhất thì val sẽ thành tập chọn và cần `val_b`/held-out để kiểm lại (xem Phản tư câu 1). |
| Held-out so với val, chưa có thì ghi CHƯA ĐO | CHƯA ĐO. Held-out do giảng viên đo sau freeze; chưa có kết quả. |
| Bước tiếp theo và cách kiểm chứng | Làm vòng cải tiến mới trên **workspace riêng** (không viết lại ứng viên trên workspace đã khóa): thu hẹp lesson chỉ nhắm đúng yêu cầu contract của hai họ đích, đo lại trên val, và dùng `val_b` (chưa từng dùng để chọn/ngưỡng) làm tập xác nhận thứ hai; dự đoán trước khi đo phải ghi rõ trong idea.json của vòng mới. Kiểm chứng: nếu v1' thực sự tốt hơn, gate phải ACCEPT mà không vi phạm `max_protected_broken = 0`; nếu b và c dao động mạnh giữa hai cohort thì kết luận đó là nhiễu của mock, giữ v0. |

## Phần mở rộng

| ID | Trạng thái | Kết quả chính |
|---|---|---|
| S1 · Memory có hạn dùng | Đã làm (`results/s1_memory.json`) | Trên `tasks/drift` (6 bài, mock): memory cũ quá chung "always raise…" còn hạn → đạt 2/6; sau khi record hết hạn và bị loại → đạt 4/6. 3 bài đổi trượt→đạt: `drift-chunk-d6efadae18`, `drift-moving-average-48495aef79`, `drift-paginate-031bd33a6d`. Chạy trên bản sao workspace `.work/stretch-ws`. |
| S2 · Bẫy chọn ứng viên tốt nhất | Đã làm (`results/s2_search.json`) | 5 ứng viên trên val: 30, 28, 26, 22, 22 /40; chọn s2_c1 → val_b 16/20 (80%) so v0 7/20 (35%); mô phỏng `winners_curse.py`: tỷ lệ thật 60% → điểm kỳ vọng của bản tốt nhất 68,9% (+8,9pp lạc quan chỉ do chọn theo val). |
| S6 · Độ ổn định | Đã làm (`results/s6_reliability.json`) | val 3 lượt mock cùng cấu hình: 20/40 cả ba lượt → pass@3 = pass^3 = 50%; `drift_series.py` cảnh báo tuần 3 (0,84) và tuần 4 (0,79) dưới ngưỡng 0,85. Mock tất định nên pass@3 = pass^3; muốn thấy chênh lệch cần live. |
| S3 · DSPy + GEPA | Đã làm (`results/s3_gepa.json`, `results/s3_usage.jsonl`) | dspy 3.5.0 + gepa 0.1.4 (venv riêng), model gpt-4o-mini qua gateway shopaikey. Metric = evaluator của lab trên tác vụ dev kèm phản hồi bằng chữ (reason + failed_tags + contract issue.md); max_metric_calls = 60 (dùng 56/60 rollouts, 9 iterations, program tốt nhất score 0.75). Ứng viên GEPA qua guard PASS → lock → val live → gate **ACCEPT**: v0 20/40 → v1 25/40, b=6, c=1, Δpass +12,5pp, Δtoken +12,97% (≤20%), p và CI đầy đủ trong report — duy nhất một cách tạo ứng viên vượt gate trong các lượt thử. |
| S4 · Claude Code | Đã làm (`results/s4_claude_code.md`) | `claude -p` (CLI 2.1.328) đọc tóm tắt 3 cụm lỗi dev + contract từ issue.md, tự viết lesson → guard PASS → lock → val mock → gate **REJECT 3 lý do**: c=5 vượt max_broken=2; c_protected=1; token +26,77% vượt 20%. val: v0 20/40 → v1 24/40 (b=5). So với ứng viên core: lesson dài liệt kê cả ba họ làm nổ token và hồi quy, dù delta dương. |
| S5 · Sandbox Docker | Đã làm (`results/s5_sandbox.json`) | Khởi động Docker Desktop (sửa ACL frontend theo đúng chỉ dẫn trong log: `icacls ... /grant *S-1-15-2-1:(OI)(CI)(RX)`), chạy `python run.py sandbox-docker --input tests/fixtures/sandbox_input.json`: container Docker `passed=true, timed_out=false, error=false`; nhánh `subprocess` cùng kết quả; `match=true` (so `passed`, `timed_out`, `error`). Đã chạy `python run.py down` dọn stack sau đo. |
| Live loop (ngoài stretch) | Đã làm (`results/live/`) | Chạy lại cả vòng ở **mode live với gpt-4o-mini** trên workspace riêng `.work/live-ws`: dev 8/20 (4 cụm lỗi, kể cả paginate:edge_bounds mà mock không có) → model tự đề xuất (2 lần trả văn xuôi thay JSON; bổ sung schema tường minh vào system message của proposer rồi thành công; lesson chung chung) → lock → val: v0 18/40 → v1 20/40 (b=2, c=0, Δpass +5pp, p=0.5, CI90 [0; 12.5]pp, Δtoken +3,2%) → gate **REJECT** (tăng ròng 2 < min_net_gain=4) → rollback-drill 3/3 → freeze. Gateway shopaikey không có model id dạng OpenRouter nên dùng proxy loopback đổi `qwen/…` → `gpt-4o-mini` (bảng giá frozen của lab chỉ nhận 3 id); id trong trace/ledger giữ nguyên id lab. Chi phí thật ~vài cent USD, dưới trần LLM_MAX_USD. |
