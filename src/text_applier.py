# -*- coding: utf-8 -*-
"""将翻译结果写回 .src 文件"""

import os
import re
import logging
from typing import List, Dict, Tuple
from .utils import read_lines_binary, write_lines_binary
from .character_mapper import CharacterMapper

logger = logging.getLogger(__name__)


def apply_translations(
    src_dir: str,
    entries: List,
    mapper: CharacterMapper,
    encoding: str = "cp932",
    control_codes: List[str] = None,
):
    """将翻译条目批量写回 .src 文件

    entries 可以是 ExtractedEntry 对象或包含 file/line/opcode/translated 字段的字典
    """
    if control_codes is None:
        control_codes = []

    # 按文件分组
    by_file: Dict[str, List] = {}
    for e in entries:
        fname = getattr(e, "file", e.get("file"))
        by_file.setdefault(fname, []).append(e)

    applied = 0
    skipped = 0
    encoding_errors = 0

    for fname, file_entries in by_file.items():
        fpath = os.path.join(src_dir, fname)
        if not os.path.exists(fpath):
            logger.warning(f"源文件不存在，跳过: {fpath}")
            skipped += len(file_entries)
            continue

        lines = read_lines_binary(fpath)
        lines_dec = [l.decode(encoding, errors="replace") for l in lines]
        modified = False

        for entry in file_entries:
            line_num = getattr(entry, "line", entry.get("line"))
            opcode = getattr(entry, "opcode", entry.get("opcode"))
            translated = getattr(entry, "translated", entry.get("translated", ""))

            if not translated:
                skipped += 1
                continue

            if line_num >= len(lines_dec):
                skipped += 1
                continue

            # 后处理翻译文本
            processed = mapper.process(translated)

            # 根据 opcode 类型写入
            ok = _apply_single(lines, lines_dec, line_num, opcode, processed, encoding)
            if ok:
                applied += 1
                modified = True
            else:
                encoding_errors += 1

        if modified:
            write_lines_binary(fpath, lines)

    logger.info(f"应用翻译: {applied} 成功, {skipped} 跳过, {encoding_errors} 编码错误")
    return applied, skipped, encoding_errors


def _apply_single(
    lines: List[bytes],
    lines_dec: List[str],
    line_num: int,
    opcode: str,
    new_text: str,
    encoding: str,
) -> bool:
    """将单条翻译写入对应位置，返回是否成功"""
    current_line = lines_dec[line_num]

    if opcode == "SetDisplayName":
        m = re.match(r"SetDisplayName \(\d+, '(.+?)'\)", current_line.strip())
        if not m:
            return False
        new_line_content = f"SetDisplayName (0, '{new_text}')"
        old_line = lines[line_num]
        suffix = _get_line_suffix(old_line)
        try:
            lines[line_num] = new_line_content.encode(encoding) + suffix
            return True
        except UnicodeEncodeError:
            return False

    elif opcode in ("DisplayMessage", "DisplayMessage2D"):
        # 替换 header 后的第一行文本
        text_idx = line_num + 1
        if text_idx >= len(lines):
            return False
        old_line = lines[text_idx]
        suffix = _get_line_suffix(old_line)
        try:
            lines[text_idx] = new_text.encode(encoding) + suffix
            return True
        except UnicodeEncodeError:
            return False

    elif opcode == "ShowChoice":
        text_idx = line_num + 1
        if text_idx >= len(lines):
            return False
        old_line = lines[text_idx]
        suffix = _get_line_suffix(old_line)
        try:
            lines[text_idx] = new_text.encode(encoding) + suffix
            return True
        except UnicodeEncodeError:
            return False

    return False


def _get_line_suffix(line: bytes) -> bytes:
    """获取行尾换行符"""
    if line.endswith(b"\r\n"):
        return b"\r\n"
    if line.endswith(b"\n"):
        return b"\n"
    return b""


def verify_no_japanese(src_dir: str, encoding: str = "cp932") -> Tuple[int, List[Tuple]]:
    """验证所有 .src 文件中是否还有日文残留，返回 (残留数量, 详细列表)"""
    from .utils import contains_real_japanese

    remaining = []
    for fname in sorted(os.listdir(src_dir)):
        if not fname.endswith(".src"):
            continue
        fpath = os.path.join(src_dir, fname)
        with open(fpath, "rb") as f:
            lines = f.readlines()
        lines_dec = [l.decode(encoding, errors="replace") for l in lines]

        i = 0
        while i < len(lines_dec):
            line = lines_dec[i]
            m = re.match(r"(DisplayMessage2?D?) \(.+?, .+?, \d+\\$", line)
            if m:
                j = i + 1
                msg_lines = []
                while j < len(lines_dec) and lines_dec[j].strip() != ");":
                    msg_lines.append(lines_dec[j])
                    j += 1
                if msg_lines:
                    text = "\n".join(msg_lines)
                    if contains_real_japanese(text):
                        remaining.append((fname, i, text.strip()[:80]))
                i = j + 1
                continue

            m = re.match(r"ShowChoice \(.+\\$", line)
            if m:
                j = i + 1
                choice_lines = []
                while j < len(lines_dec) and lines_dec[j].strip() != ");":
                    choice_lines.append(lines_dec[j])
                    j += 1
                if choice_lines:
                    text = "\n".join(choice_lines)
                    if contains_real_japanese(text):
                        remaining.append((fname, i, text.strip()[:80]))
                i = j + 1
                continue

            m = re.match(r"SetDisplayName \(\d+, '(.+?)'\)", line)
            if m:
                text = m.group(1)
                if contains_real_japanese(text):
                    remaining.append((fname, i, text.strip()[:80]))
                i += 1
                continue

            i += 1

    return len(remaining), remaining
