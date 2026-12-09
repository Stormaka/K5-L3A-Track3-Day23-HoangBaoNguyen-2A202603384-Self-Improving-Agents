import json
from dataclasses import dataclass


class SplitError(ValueError):
    pass


@dataclass
class Cluster:
    key: str
    task_ids: list[str]
    evidence: list[dict]
    hypothesis: str = ""
    split: str = "dev"


def load_dev_trace(path: str) -> list[dict]:
    """Đọc tệp UTF-8 JSONL tại path, trả danh sách object theo thứ tự tệp.

    Bỏ dòng trắng, tệp rỗng cho danh sách rỗng. Một dòng thiếu split hoặc
    có split khác dev làm hỏng cả lượt đọc và gây SplitError. Tệp thiếu gây
    OSError, JSON lỗi gây ValueError. Ví dụ 2 dòng dev và 1 dòng trắng cho 2 row.

    Xem docs/GUIDE.md § CP1, docs/CONTRACTS.md § Tác vụ và trace.
    """
    rows: list[dict] = []
    with open(path, encoding="utf-8") as stream:
        for line in stream:
            if not line.strip():
                continue
            row = json.loads(line)  # JSON lỗi → ValueError
            if row.get("split") != "dev":
                raise SplitError(f"Trace không phải split dev: {row.get('split')}")
            rows.append(row)
    return rows


def cluster_failures(rows: list[dict], min_size: int = 3) -> list[Cluster]:
    """Nhận trace dev và kích thước cụm tối thiểu, trả các Cluster tất định.

    Cụm dùng khóa family:tag đầu tiên, chỉ gồm tác vụ trượt, tính task_id
    duy nhất. Evidence lưu tối thiểu 2 event test_result thật dưới dạng
    {task_id, split, event}. hypothesis ban đầu rỗng. Loại cụm nhỏ hoặc
    thiếu evidence. Từ chối split khác dev bằng SplitError và min_size < 1
    bằng ValueError. Ví dụ 3 tác vụ cùng họ và tag đủ evidence tạo 1 cụm
    với min_size=3, còn 2 tác vụ tạo 0 cụm.

    Xem docs/GUIDE.md § CP1, docs/CONTRACTS.md § Hàm học viên.
    """
    if min_size < 1:
        raise ValueError("min_size phải ít nhất 1")
    groups: dict[str, dict] = {}
    for row in rows:
        if row.get("split") != "dev":
            raise SplitError(f"Trace không phải split dev: {row.get('split')}")
        if row["passed"]:
            continue
        tag = row["failed_tags"][0] if row["failed_tags"] else ""
        key = f"{row['family']}:{tag}"
        group = groups.setdefault(key, {"task_ids": [], "evidence": []})
        if row["task_id"] not in group["task_ids"]:
            group["task_ids"].append(row["task_id"])
        for event in row["events"]:
            if event.get("type") == "test_result":
                group["evidence"].append({"task_id": row["task_id"], "split": row["split"], "event": event})
    clusters = []
    for key, group in groups.items():
        if len(group["task_ids"]) >= min_size and len(group["evidence"]) >= 2:
            clusters.append(Cluster(key=key, task_ids=group["task_ids"], evidence=group["evidence"]))
    return clusters
