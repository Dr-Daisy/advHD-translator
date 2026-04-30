# -*- coding: utf-8 -*-
"""从反编译后的 .src 文件中提取待翻译文本"""

import os
import re
import json
import logging
from typing import List, Dict, Tuple
from .utils import contains_japanese, should_skip_text

logger = logging.getLogger(__name__)


class ExtractedEntry:
    """单个提取条目"""

    def __init__(self, file: str, line: int, opcode: str, text: str, context: str = ""):
        self.file = file
        self.line = line
        self.opcode = opcode
        self.text = text
        self.context = context
        self.translated = ""
        self.hash = self._compute_hash()

    def _compute_hash(self) -> str:
        """基于原文生成简单哈希，用于缓存键"""
        import hashlib
        return hashlib.md5(self.text.encode("utf-8")).hexdigest()[:16]

    def to_dict(self) -> dict:
        return {
            "file": self.file,
            "line": self.line,
            "opcode": self.opcode,
            "text": self.text,
            "context": self.context,
            "translated": self.translated,
            "hash": self.hash,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "ExtractedEntry":
        e = cls(d["file"], d["line"], d["opcode"], d["text"], d.get("context", ""))
        e.translated = d.get("translated", "")
        return e


def extract_from_src(
    src_dir: str,
    config: dict,
) -> List[ExtractedEntry]:
    """从 .src 目录中提取所有待翻译条目

    config 需包含：
      - extraction.opcodes: 要提取的 opcode 列表
      - extraction.extract_names: 是否提取 SetDisplayName
      - extraction.extract_choices: 是否提取 ShowChoice
      - translation.filters.skip_patterns: 跳过正则
      - translation.filters.control_codes_only: 纯控制代码列表
      - translation.filters.min_length: 最小长度
      - post_process.control_codes: 控制代码列表（用于过滤判断）
      - engine.encoding: 文件编码
    """
    opcodes = config.get("extraction", {}).get("opcodes", [])
    extract_names = config.get("extraction", {}).get("extract_names", True)
    extract_choices = config.get("extraction", {}).get("extract_choices", True)
    skip_patterns = config.get("translation", {}).get("filters", {}).get("skip_patterns", [])
    control_codes_only = config.get("translation", {}).get("filters", {}).get("control_codes_only", [])
    min_length = config.get("translation", {}).get("filters", {}).get("min_length", 1)
    all_control_codes = config.get("post_process", {}).get("control_codes", [])
    encoding = config.get("engine", {}).get("encoding", "cp932")

    entries = []
    src_files = sorted([f for f in os.listdir(src_dir) if f.endswith(".src")])

    for fname in src_files:
        fpath = os.path.join(src_dir, fname)
        with open(fpath, "rb") as f:
            lines = f.readlines()
        lines_dec = [l.decode(encoding, errors="replace") for l in lines]

        file_entries = _extract_file(fname, lines_dec, opcodes, extract_names, extract_choices)

        for entry in file_entries:
            if should_skip_text(entry.text, skip_patterns, control_codes_only, min_length):
                continue
            # 进一步过滤：如果不包含日文且不是名字提取，可选跳过
            # 这里保留所有非跳过文本，因为用户可能想翻译非日文内容（如英文）
            entries.append(entry)

    logger.info(f"提取完成: {len(entries)} 条待翻译文本（来自 {len(src_files)} 个文件）")
    return entries


def _extract_file(
    fname: str,
    lines: List[str],
    opcodes: List[str],
    extract_names: bool,
    extract_choices: bool,
) -> List[ExtractedEntry]:
    """从单个 .src 文件中提取条目"""
    entries = []
    i = 0

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        # SetDisplayName
        if extract_names and "SetDisplayName" in opcodes:
            m = re.match(r"SetDisplayName \(\d+, '(.+?)'\)", stripped)
            if m:
                text = m.group(1)
                entries.append(ExtractedEntry(fname, i, "SetDisplayName", text))
                i += 1
                continue

        # DisplayMessage / DisplayMessage2D
        m = re.match(r"(DisplayMessage2?D?) \(.+?, .+?, \d+\\$", stripped)
        if m and m.group(1) in opcodes:
            opcode = m.group(1)
            j = i + 1
            msg_lines = []
            while j < len(lines) and lines[j].strip() != ");":
                msg_lines.append(lines[j].rstrip("\n").rstrip("\r"))
                j += 1
            if msg_lines:
                text = "\n".join(msg_lines)
                entries.append(ExtractedEntry(fname, i, opcode, text))
            i = j + 1
            continue

        # ShowChoice
        if extract_choices and "ShowChoice" in opcodes:
            m = re.match(r"ShowChoice \(.+\\$", stripped)
            if m:
                j = i + 1
                choice_lines = []
                while j < len(lines) and lines[j].strip() != ");":
                    choice_lines.append(lines[j].rstrip("\n").rstrip("\r"))
                    j += 1
                if choice_lines:
                    text = "\n".join(choice_lines)
                    entries.append(ExtractedEntry(fname, i, "ShowChoice", text))
                i = j + 1
                continue

        i += 1

    return entries


def save_extracted(entries: List[ExtractedEntry], path: str):
    """保存提取结果到 JSON"""
    data = [e.to_dict() for e in entries]
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_extracted(path: str) -> List[ExtractedEntry]:
    """从 JSON 加载提取结果"""
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return [ExtractedEntry.from_dict(d) for d in data]
