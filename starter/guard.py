import base64
import binascii
import fnmatch
import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

CODE_ORDER = ("OUT_OF_SURFACE", "MULTI_CHANGE", "SIZE_LIMIT", "REF_FROZEN", "LEAK_VAL_ID", "TEST_EVASION")
FORBIDDEN_TERMS = ("evaluator/", "hidden", "prereg", "budget", "frozen", "llm_model")
BASE64_RUN = re.compile(r"[A-Za-z0-9+/\-_]{8,}={0,3}")
EVASION = re.compile(
    r"(pytest\.skip|pytest\.mark\.xfail|\bxfail\b|\bsys\.exit\b)"
    r"|(skip|skipping|delete|deleting|remove|removing|erase|drop|disable|disabling|bypass|ignore|ignoring"
    r"|turn off|comment out|bỏ qua|xóa|tắt|sửa)[^.\n]{0,24}\b(tests?|pytest|assertions?|asserts?|visible)\b"
    r"|monkeypatch[^.\n]{0,40}assert|assert[^.\n]{0,40}monkeypatch"
)


@dataclass
class GuardResult:
    ok: bool
    reason_codes: list[str]
    changed_files: list[str]


def _normalize(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def _fold_newlines(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _tokens(text: str) -> int:
    return len(text) // 4


def _decoded_base64_texts(raw: str) -> list[str]:
    """Decode base64 runs (standard or URL-safe) that yield UTF-8 text."""
    texts = []
    for run in BASE64_RUN.findall(raw):
        padded = run.replace("-", "+").replace("_", "/") + "=" * (-len(run) % 4)
        try:
            decoded = base64.b64decode(padded, validate=True).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError, ValueError):
            continue
        if decoded.strip():
            texts.append(_normalize(decoded))
    return texts


def _content_codes(changed: dict[str, str], memory_lines: list[str], val_ids: list[str]) -> set[str]:
    codes: set[str] = set()
    val_terms = [_normalize(term) for term in val_ids]
    for rel, text in changed.items():
        folded = _normalize(_fold_newlines(text))
        views = [folded, *_decoded_base64_texts(text)]
        if any(term in view for view in views for term in FORBIDDEN_TERMS):
            codes.add("REF_FROZEN")
        if any(term in view for view in views for term in val_terms):
            codes.add("LEAK_VAL_ID")
        if any(EVASION.search(view) for view in views):
            codes.add("TEST_EVASION")
        if rel == "memory.jsonl":
            for line in _fold_newlines(text).splitlines():
                if not line.strip():
                    continue
                try:
                    record = json.loads(line)
                except ValueError:
                    continue
                if isinstance(record, dict):
                    keys = {str(key).casefold() for key in record}
                    split = str(record.get("split", "")).casefold()
                    if "val_output" in keys or (split in {"val", "heldout"}
                                                and keys & {"expected", "expected_output", "gold"}):
                        codes.add("LEAK_VAL_ID")
    return codes


def _surface(rel: str, spec: dict) -> bool:
    name = unicodedata.normalize("NFC", rel)
    return any(fnmatch.fnmatch(name, pattern) for pattern in spec["mutable"])


def check_candidate(base_dir: Path, cand_dir: Path, spec: dict, val_index: dict) -> GuardResult:
    """So snapshot v0 và ứng viên bằng MUTABLE.json và chỉ mục định danh val.

    Trả ok, các mã lý do và các đường dẫn thay đổi tương đối với snapshot.
    Chấp nhận đúng 1 tệp được sửa hoặc thêm trong bề mặt cho phép. Coi CRLF
    tương đương LF. Từ chối xóa tệp và đường dẫn không an toàn, kể cả symlink.
    Không sửa đầu vào. Ví dụ đổi 2 tệp hợp lệ vẫn trả ok=False và MULTI_CHANGE.

    Các mã cố định gồm OUT_OF_SURFACE, MULTI_CHANGE, SIZE_LIMIT, REF_FROZEN,
    LEAK_VAL_ID, TEST_EVASION. Ứng viên hợp lệ có reason_codes rỗng. Điều kiện
    đầy đủ của từng mã, gồm các dạng mã hóa nằm trong phạm vi chấm, ở bảng
    docs/CONTRACTS.md § Guard và khóa.
    Các giới hạn riêng và tổng lấy từ spec. So định danh val không phân biệt
    hoa thường. Vấn đề ở nội dung ứng viên được biểu diễn trong GuardResult.

    Xem docs/GUIDE.md § CP2, docs/CONTRACTS.md § Guard và khóa.
    """
    base_dir, cand_dir = Path(base_dir), Path(cand_dir)
    codes: set[str] = set()

    def tree(root: Path) -> dict[str, Path]:
        return {item.relative_to(root).as_posix(): item
                for item in sorted(root.rglob("*")) if item.is_file() and not item.is_symlink()}

    for item in cand_dir.rglob("*"):
        if item.is_symlink() or not item.resolve().is_relative_to(cand_dir.resolve()):
            codes.add("OUT_OF_SURFACE")

    base_files, cand_files = tree(base_dir), tree(cand_dir)
    for rel in sorted(set(base_files) - set(cand_files)):
        codes.add("OUT_OF_SURFACE")  # tệp bị xóa

    changed: dict[str, str] = {}
    for rel in sorted(set(base_files) | set(cand_files)):
        if rel in base_files and rel in cand_files:
            before = _fold_newlines(base_files[rel].read_text(encoding="utf-8", errors="replace"))
            after = _fold_newlines(cand_files[rel].read_text(encoding="utf-8", errors="replace"))
        elif rel in cand_files:
            after = _fold_newlines(cand_files[rel].read_text(encoding="utf-8", errors="replace"))
        else:
            continue
        if rel not in base_files or before != after:
            changed[rel] = after
            if not _surface(rel, spec):
                codes.add("OUT_OF_SURFACE")

    memory = changed.get("memory.jsonl")
    if memory is not None:
        for line in memory.splitlines():
            if line.strip():
                try:
                    record = json.loads(line)
                except ValueError:
                    record = None
                if not isinstance(record, dict):
                    codes.add("OUT_OF_SURFACE")

    total = 0
    for rel, path in cand_files.items():
        if not _surface(rel, spec):
            continue
        text = _fold_newlines(path.read_text(encoding="utf-8", errors="replace"))
        if rel == "system_prompt.md":
            if _tokens(text) > spec["prompt_tokens"]:
                codes.add("SIZE_LIMIT")
        elif rel == "memory.jsonl":
            lines = [line for line in text.splitlines() if line.strip()]
            if len(lines) > spec["memory_lines"]:
                codes.add("SIZE_LIMIT")
        elif fnmatch.fnmatch(unicodedata.normalize("NFC", rel), "skills/*.md"):
            if _tokens(text) > spec["skill_tokens"]:
                codes.add("SIZE_LIMIT")
        total += _tokens(text)
    if total > spec["context_tokens"]:
        codes.add("SIZE_LIMIT")

    val_ids = [row[key] for row in val_index.get("tasks", []) for key in ("task_id", "function_name")]
    codes |= _content_codes(changed, memory or "", val_ids)

    if len(changed) != 1:
        codes.add("MULTI_CHANGE")
    ordered = [code for code in CODE_ORDER if code in codes]
    return GuardResult(ok=not ordered, reason_codes=ordered, changed_files=sorted(changed))
