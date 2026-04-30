# -*- coding: utf-8 -*-
"""通用工具函数"""

import os
import sys
import logging
import re
from pathlib import Path
from typing import Optional


def setup_logging(level: str = "INFO", fmt: Optional[str] = None, log_file: Optional[str] = None):
    """配置日志输出"""
    if fmt is None:
        fmt = "%(asctime)s [%(levelname)s] %(message)s"

    handlers = [logging.StreamHandler(sys.stdout)]
    if log_file:
        os.makedirs(os.path.dirname(log_file) or ".", exist_ok=True)
        handlers.append(logging.FileHandler(log_file, encoding="utf-8"))

    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format=fmt,
        handlers=handlers,
    )


def ensure_dir(path: str) -> Path:
    """确保目录存在，返回 Path 对象"""
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p


def read_lines_binary(path: str):
    """以二进制模式读取文件所有行，保留行尾"""
    with open(path, "rb") as f:
        return f.readlines()


def write_lines_binary(path: str, lines):
    """以二进制模式写入所有行"""
    with open(path, "wb") as f:
        f.writelines(lines)


def read_text_safe(path: str, encoding: str = "cp932"):
    """安全读取文本，失败时返回空字符串"""
    try:
        with open(path, "r", encoding=encoding, errors="replace") as f:
            return f.read()
    except Exception:
        return ""


def write_text_safe(path: str, text: str, encoding: str = "cp932"):
    """安全写入文本"""
    ensure_dir(os.path.dirname(path) or ".")
    with open(path, "w", encoding=encoding, errors="replace") as f:
        f.write(text)


def contains_japanese(text: str) -> bool:
    """检测字符串是否包含日文假名（用于提取/验证）

    注意：U+30FB（・）属于片假名范围，但通常作为中文/日文分隔符使用，
    本函数会将其判定为日文。若需排除，请在调用处自行过滤。
    """
    for ch in text:
        if "\u3040" <= ch <= "\u309f":  # 平假名
            return True
        if "\u30a0" <= ch <= "\u30ff":  # 片假名（含全角・）
            return True
        if "\uff66" <= ch <= "\uFF9d":  # 半角片假名
            return True
    return False


def contains_real_japanese(text: str) -> bool:
    """检测是否包含真正的日文假名（排除・分隔符）"""
    for ch in text:
        if "\u3040" <= ch <= "\u309f":
            return True
        if "\u30a0" <= ch <= "\u30fa" or "\u30fc" <= ch <= "\u30ff":
            return True
        if "\uff66" <= ch <= "\uFF9d":
            return True
    return False


def should_skip_text(text: str, skip_patterns: list, control_codes: list, min_length: int = 1) -> bool:
    """根据配置判断某段文本是否应跳过不翻译"""
    stripped = text.strip()
    if len(stripped) < min_length:
        return True

    for pat in skip_patterns:
        if re.search(pat, stripped):
            return True

    # 如果去掉所有控制代码后为空，则跳过
    temp = stripped
    for cc in control_codes:
        temp = temp.replace(cc, "")
    if not temp.strip():
        return True

    return False


def split_into_batches(items: list, batch_size: int):
    """将列表按指定大小分批"""
    for i in range(0, len(items), batch_size):
        yield items[i : i + batch_size]


def get_env_or_config(env_var: str, config_value: str) -> str:
    """优先从环境变量读取，否则使用配置文件值"""
    return os.environ.get(env_var, config_value or "")
