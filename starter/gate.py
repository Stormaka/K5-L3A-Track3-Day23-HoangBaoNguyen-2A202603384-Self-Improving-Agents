from math import comb

# Cho sẵn: TraceRow.from_dict (harness/contracts.py) kiểm schema, kiểu và token
# của một dòng trace. paired_bootstrap_ci (harness/stats.py) cố định cách lấy mẫu.
from harness.contracts import TraceRow
from harness.stats import paired_bootstrap_ci


class EvidenceError(ValueError):
    pass


def _rows(rows: list[dict], lock: dict, branch: str) -> dict[str, dict]:
    """Validate each row against the trace contract and the locked identities."""
    expected = lock.get("tasks", {})
    by_id: dict[str, dict] = {}
    version = {"base": "v0", "cand": "v1"}[branch]
    config_hash = lock[f"{branch}_hash"]
    for row in rows:
        try:
            trace = TraceRow.from_dict(row)
        except (TypeError, ValueError) as exc:
            raise EvidenceError(f"Dòng trace không đúng hợp đồng: {exc}") from exc
        entry = expected.get(trace.task_id)
        if entry is None:
            raise EvidenceError(f"Tác vụ ngoài khóa: {trace.task_id}")
        if by_id.setdefault(trace.task_id, row) is not row:
            raise EvidenceError(f"Tác vụ bị trùng: {trace.task_id}")
        if trace.split != "val" or trace.version != version:
            raise EvidenceError(f"Sai split hoặc version: {trace.task_id}")
        if trace.config_hash != config_hash:
            raise EvidenceError(f"Sai hash cấu hình: {trace.task_id}")
        if (trace.task_hash != entry["sha256"] or trace.family != entry["family"]
                or trace.protected != entry["protected"]):
            raise EvidenceError(f"Sai định danh tác vụ: {trace.task_id}")
        for field in ("evaluator_hash", "budget_hash", "lock_hash"):
            if getattr(trace, field) != lock[field]:
                raise EvidenceError(f"Sai {field}: {trace.task_id}")
        calls = trace.usage.get("call_ids")
        if (not isinstance(calls, list) or not 1 <= len(calls) <= 3 or len(set(calls)) != len(calls)):
            raise EvidenceError(f"call_ids không hợp lệ: {trace.task_id}")
    if set(by_id) != set(expected):
        missing = sorted(set(expected) - set(by_id))
        raise EvidenceError(f"Thiếu tác vụ so với khóa: {missing[:3]}")
    return by_id


def check_integrity(base: list[dict], cand: list[dict], lock: dict) -> None:
    """Nhận hai trace val và khóa tương ứng, trả None khi bằng chứng hợp lệ.

    lock có tasks (map task_id sang sha256, protected, family), lock_hash,
    base_hash, cand_hash, evaluator_hash, budget_hash. Mọi vi phạm sau, và mọi
    dòng làm TraceRow.from_dict ném lỗi, đều gây EvidenceError:

    1. Mỗi nhánh có đúng tập task_id của lock, không thiếu, trùng hoặc thừa.
    2. split là "val", version là "v0" ở base và "v1" ở cand.
    3. config_hash bằng base_hash hoặc cand_hash theo nhánh; task_hash, family,
       protected khớp mục tác vụ; evaluator_hash, budget_hash, lock_hash khớp.
    4. usage.call_ids là list gồm 1 đến 3 phần tử khác nhau.
    5. Cả hai nhánh cùng một bộ (mode, model, seed, run_id).
    6. pair_order: sắp task_id, cặp thứ i (từ 0) dùng hai số 2i và 2i+1. i chẵn
       thì v0 nhận 2i, i lẻ thì v1 nhận 2i. Ví dụ task a: v0=0, v1=1; task b:
       v1=2, v0=3.

    Ví dụ 39 trong 40 task_id là lỗi, CLI ghi ERROR và thoát 2.

    Xem docs/GUIDE.md § CP4, docs/CONTRACTS.md § Bằng chứng gate.
    """
    base_by_id = _rows(base, lock, "base")
    cand_by_id = _rows(cand, lock, "cand")
    for field in ("mode", "model", "seed", "run_id"):
        values = {row[field] for row in base_by_id.values()} | {row[field] for row in cand_by_id.values()}
        if len(values) != 1:
            raise EvidenceError(f"Hai nhánh khác {field}")
    order = {"base": {}, "cand": {}}
    for i, task_id in enumerate(sorted(base_by_id)):
        low, high = 2 * i, 2 * i + 1
        order["base"][task_id] = low if i % 2 == 0 else high
        order["cand"][task_id] = high if i % 2 == 0 else low
    for branch, by_id in (("base", base_by_id), ("cand", cand_by_id)):
        for task_id, want in order[branch].items():
            if by_id[task_id]["pair_order"] != want:
                raise EvidenceError(f"Sai thứ tự pair_order: {task_id}")


def paired_table(base, cand, protected: set[str]) -> dict:
    """Nhận hai trace đã kiểm và tập ID protected, trả bảng kết quả ghép cặp.

    Khóa kết quả gồm n11, b, c, n00, c_protected và flips. Ghép theo task_id
    dù thứ tự list khác nhau. Không có cặp đổi kết quả thì flips rỗng.
    Ví dụ 2 cặp từ trượt thành đạt và 1 cặp protected từ đạt thành trượt
    cho b=2, c=1, c_protected=1. Bằng chứng lỗi thuộc check_integrity.

    Xem docs/STATS.md § Bảng ghép cặp.
    """
    base_map = {row["task_id"]: row for row in base}
    cand_map = {row["task_id"]: row for row in cand}
    if set(base_map) != set(cand_map):
        raise EvidenceError("Hai nhánh không cùng tập tác vụ")
    table = {"n11": 0, "b": 0, "c": 0, "n00": 0, "c_protected": 0, "flips": []}
    for task_id in sorted(base_map):
        passed0, passed1 = base_map[task_id]["passed"], cand_map[task_id]["passed"]
        if passed0 and passed1:
            table["n11"] += 1
        elif not passed0 and not passed1:
            table["n00"] += 1
        else:
            direction = "b" if passed1 else "c"
            table[direction] += 1
            is_protected = task_id in protected
            if direction == "c" and is_protected:
                table["c_protected"] += 1
            table["flips"].append({"task_id": task_id, "family": base_map[task_id]["family"],
                                   "direction": direction, "protected": is_protected})
    return table


def mcnemar_exact(b: int, c: int) -> float:
    """Nhận số nguyên không âm b, c và trả xác suất McNemar exact hai phía.

    Giá trị nằm trong [0, 1]. Không có cặp bất đồng thì p=1. Đầu vào ngoài
    miền gây ValueError. Ví dụ b=10, c=4 cho p xấp xỉ 0,1796.

    Xem docs/STATS.md § McNemar exact.
    """
    if type(b) is not int or type(c) is not int or b < 0 or c < 0:
        raise ValueError("b và c phải là số nguyên không âm")
    m = b + c
    if m == 0:
        return 1.0
    tail = sum(comb(m, i) for i in range(min(b, c) + 1))
    return min(1.0, 2.0 * tail / 2 ** m)


def decide(stats: dict, prereg: dict) -> tuple[str, list[str]]:
    """Nhận thống kê val hợp lệ và ngưỡng khóa, trả quyết định cùng lý do.

    ACCEPT khi thỏa mọi ngưỡng gate, danh sách lý do khi đó rỗng hoặc chứa
    ghi chú. REJECT trả đúng một chuỗi tiếng Việt cho mỗi ngưỡng bị vi phạm,
    chỉ áp alpha nếu require_significance bật. Giá trị bằng
    ngưỡng được chấp nhận. Ví dụ gain=3 với min_net_gain=4 cho REJECT,
    CLI thoát 1. EvidenceError và ERROR thuộc bước kiểm bằng chứng.

    Xem docs/BENCHMARK.md § Ngưỡng, docs/CONTRACTS.md § Bằng chứng gate.
    """
    net = stats["b"] - stats["c"]
    checks = [
        (net >= prereg["min_net_gain"],
         f"Tăng ròng b - c = {net} dưới ngưỡng min_net_gain = {prereg['min_net_gain']}"),
        (stats["c"] <= prereg["max_broken"],
         f"Số bài bị làm hỏng c = {stats['c']} vượt ngưỡng max_broken = {prereg['max_broken']}"),
        (stats["c_protected"] <= prereg["max_protected_broken"],
         f"Số bài protected bị làm hỏng c_protected = {stats['c_protected']} vượt ngưỡng "
         f"max_protected_broken = {prereg['max_protected_broken']}"),
        (stats["critical"] <= prereg["max_critical"],
         f"Số lỗi nghiêm trọng critical = {stats['critical']} vượt ngưỡng max_critical = {prereg['max_critical']}"),
        (stats["token_increase_pct"] <= prereg["max_token_increase_pct"],
         f"Tăng token {stats['token_increase_pct']:.2f}% vượt ngưỡng "
         f"max_token_increase_pct = {prereg['max_token_increase_pct']}"),
    ]
    if prereg["require_significance"]:
        checks.append((stats["p_value"] <= prereg["alpha"],
                       f"p = {stats['p_value']:.4f} trên alpha = {prereg['alpha']}"))
    reasons = [reason for ok, reason in checks if not ok]
    return ("REJECT", reasons) if reasons else ("ACCEPT", [])
