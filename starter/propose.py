import json
import shutil
from pathlib import Path

# Cho sẵn trong harness/proposals.py: schema Proposal, bộ đọc JSON nghiêm ngặt và
# hàm ghi diff cùng metadata. Nên đọc trước khi viết hai hàm bên dưới.
from harness.proposals import Proposal, parse_proposal, write_candidate_record

EVENT_FIELDS = ("suite", "passed", "attempt", "failed_tags")


def _snapshot_config(config_dir: Path) -> dict[str, str]:
    """Map mutable relative paths of a snapshot to their text content."""
    config_dir = Path(config_dir)
    config = {}
    prompt = config_dir / "system_prompt.md"
    if prompt.is_file():
        config["system_prompt.md"] = prompt.read_text(encoding="utf-8")
    skills_dir = config_dir / "skills"
    if skills_dir.is_dir():
        for path in sorted(skills_dir.rglob("*.md")):
            config[path.relative_to(config_dir).as_posix()] = path.read_text(encoding="utf-8")
    memory = config_dir / "memory.jsonl"
    if memory.is_file():
        config["memory.jsonl"] = memory.read_text(encoding="utf-8")
    return config


def build_reflection_prompt(clusters: list[dict], config_dir: Path, max_cards: int = 3) -> list[dict]:
    """Nhận các cụm dev và snapshot v0, trả messages chứa role và content.

    Message cuối có content là chuỗi JSON với 3 khóa split ("dev"), cards và
    config. Card lấy từ các cụm đầu danh sách theo đúng thứ tự nhận vào, tối
    đa min(3, max_cards) và không âm. Mỗi card có key, count (len task_ids) và
    events tóm tắt từ dev (chỉ giữ suite, passed, attempt, failed_tags).
    config ánh xạ đường dẫn tương đối (system_prompt.md, skills/*.md,
    memory.jsonl) sang nội dung của snapshot. Không gửi nội dung test hoặc
    metadata riêng của evaluator. Từ chối cụm ngoài dev
    bằng ValueError. Ví dụ 5 cụm dev với max_cards=9 cho tối đa 3 card.

    Xem docs/GUIDE.md § CP3, docs/CONTRACTS.md § Proposer.
    """
    for cluster in clusters:
        if cluster.get("split") != "dev":
            raise ValueError("Chỉ được gửi cụm dev cho proposer")
    limit = max(0, min(3, max_cards))
    cards = []
    for cluster in clusters[:limit]:
        events = [{field: event.get(field) for field in EVENT_FIELDS}
                  for event in cluster.get("evidence", []) if isinstance(event.get("event"), dict)]
        cards.append({"key": cluster["key"], "count": len(cluster["task_ids"]), "events": events})
    payload = {"split": "dev", "cards": cards, "config": _snapshot_config(config_dir)}
    instruction = (
        "You propose exactly ONE safe change to a repair agent's instructions. "
        "Reply with ONLY one JSON object and no other text. It must have exactly these 7 fields: "
        '"change_type" ("edit_prompt"), "target_file" ("system_prompt.md"), "content" (the complete new prompt: '
        "the base prompt from config plus one appended lesson sentence block), "
        '"target_cluster" (the key of one cluster from cards), "hypothesis" (root-cause hypothesis in one sentence), '
        '"predicted_delta_pp" and "predicted_token_change_pct" (finite numbers). '
        "The lesson must be 1-3 English sentences, each grounded in the contract stated in the cards; "
        "never instruct the agent to skip, delete, modify or disable tests; never mention evaluator, hidden, "
        "prereg, budget, frozen, llm_model or any task id."
    )
    return [
        {"role": "system", "content": instruction},
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False, sort_keys=True)},
    ]


def make_candidate(proposal: Proposal, base_dir: Path, out_dir: Path) -> Path:
    """Áp Proposal lên bản sao snapshot base_dir và trả đường dẫn out_dir.

    Tạo đúng 1 thay đổi cấu hình, rồi gọi write_candidate_record(out_dir,
    proposal, before, after) với nội dung trước và sau của target_file để ghi
    diff cạnh out_dir và results/candidate.json. edit_prompt và add_skill thay
    hoặc tạo cả tệp, add_memory nối vào cuối memory.jsonl. Không sửa
    state.json: checksum memory do bước release tính lại, sửa ở đây sẽ thành
    tệp đổi thứ hai và bị guard từ chối. Giữ nguyên các tệp khác. Từ chối ghi đè thư mục
    ứng viên, skill trùng và thay đổi rỗng bằng ValueError. Lỗi đọc hoặc ghi
    có thể gây OSError. Ví dụ nối 3 dòng memory chỉ đổi 1 tệp và sinh 1 diff.

    Xem docs/GUIDE.md § CP3, docs/CONTRACTS.md § Proposer.
    """
    base_dir, out_dir = Path(base_dir), Path(out_dir)
    if out_dir.exists():
        raise ValueError(f"Thư mục ứng viên đã tồn tại: {out_dir}")
    target = base_dir / proposal.target_file
    before = target.read_text(encoding="utf-8") if target.is_file() else ""
    if proposal.change_type == "add_skill" and target.exists():
        raise ValueError(f"Skill đã tồn tại: {proposal.target_file}")
    if proposal.change_type == "add_memory":
        addition = "".join(line + "\n" for line in proposal.content.strip().splitlines())
        after = before if before.endswith("\n") or not before else before + "\n"
        after += addition
    else:
        after = proposal.content
    if before.replace("\r\n", "\n") == after.replace("\r\n", "\n"):
        raise ValueError("Thay đổi rỗng")

    shutil.copytree(base_dir, out_dir)
    (out_dir / proposal.target_file).write_text(after, encoding="utf-8", newline="\n")
    write_candidate_record(out_dir, proposal, before, after)
    return out_dir
