# S4 · Claude Code đề xuất ứng viên

## Input cho Claude Code
- Công cụ: `claude -p` (Claude Code CLI 2.1.328), 1 lượt gọi. Đầu vào: tóm tắt trace dev của v0 (3 cụm lỗi lặp, hypothesis, contract trích từ issue.md của đại diện mỗi cụm) + quy tắc: chỉ trả lesson 1-3 câu tiếng Anh dẫn contract, cấm các từ evaluator/hidden/prereg/budget/frozen/llm_model, cấm task id, cấm chỉ dẫn né test. Prompt đầy đủ lưu tại `.work/s4/s4_prompt.txt`.
- Claude không thấy val, evaluator, ngưỡng hay bất kỳ nội dung đo nào — đúng giới hạn proposer.

## Diff Claude đề xuất (qua propose mock của lab → candidates/v1.diff)
```diff
--- a/system_prompt.md
+++ b/system_prompt.md
@@ -7,3 +7,4 @@
 Use Decimal and ROUND_HALF_UP for money. Normalize names with NFC and casefold.
 Keep explicit None distinct from a missing key when combining settings.
 Check that the repair addresses the cause in the report and preserves its other stated expectations.
+When batching items, keep the final partial batch, and raise an error for empty input or a size that is zero or negative. When deduplicating, keep the first occurrence of each item in encounter order without using set or sort, so unhashable items such as lists still work; also support reversed output and drop the configured sentinel. For rolling means, include the last full window, and raise an error when the window is zero or negative or longer than the input, which includes empty input.
```

## Lesson Claude viết
When batching items, keep the final partial batch, and raise an error for empty input or a size that is zero or negative. When deduplicating, keep the first occurrence of each item in encounter order without using set or sort, so unhashable items such as lists still work; also support reversed output and drop the configured sentinel. For rolling means, include the last full window, and raise an error when the window is zero or negative or longer than the input, which includes empty input.

## Decision (cùng cổng guard → prereg lock → lock → val mock → gate, PREREG giữ nguyên)
- Guard: PASS (1 tệp đổi). Lock: OK.
- val: v0 20/40 → v1 24/40
- **REJECT** (exit 1) — lý do: Số bài bị làm hỏng c = 5 vượt ngưỡng max_broken = 2; Số bài protected bị làm hỏng c_protected = 1 vượt ngưỡng max_protected_broken = 0; Tăng token 26.77% vượt ngưỡng max_token_increase_pct = 20
- Số liệu: b=9 c=5 (protected broken=1) Δpass=10.0pp Δtoken=26.77097845890044% p=0.424 CI90=[-5.0, 25.0]pp
- Bài bị làm hỏng: val-merge-config-70676c0963 (merge_config), val-parse-ts-4d8fba89f8 (parse_ts), val-parse-ts-72cdfc2e4b (parse_ts), val-round-money-5f2bccfabe (round_money), val-round-money-8efec29567 (round_money)

## So với cách tạo ứng viên của core
- Core (proposer mock từ idea.json tự viết, cũng mock val): v1 30/40, b=11 c=1, Δpass +25pp, Δtoken +12,21% → REJECT vì đúng 1 lý do c_protected=1.
- Claude Code (đề xuất từ tóm tắt dev): v1 24/40, b=9 c=5, Δpass=10.0pp, Δtoken +26.77% → REJECT vì 3 ngưỡng: lesson dài/quá chi tiết (3 câu dài liệt kê cả ba họ + "drop the configured sentinel") làm tăng token vượt 20% và gây 5 hồi quy.
- Bài học: chất lượng ứng viên phụ thuộc độ dài và độ nhắm của lesson; đề xuất "biết nhiều thứ" không có nghĩa là tốt hơn khi ngưỡng token và hồi quy đã khóa trước.

## Lý do
- Kết quả phụ thuộc việc lesson khớp contract mà mock phản ứng (chunk, dedupe khớp; moving_average không dùng đúng cụm "invalid window" nên họ này không đổi).
- Quyết định gate hoàn toàn theo PREREG đã khóa trong workspace s4-ws (bản sao PREREG của core).
