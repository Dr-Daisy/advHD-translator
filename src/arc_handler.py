# -*- coding: utf-8 -*-
""".arc 资源包解包与打包（纯 Python 实现）

.arc 格式结构（小端序）：
  4 bytes - 文件总数
  4 bytes - 文件名块大小
  文件名块：
    4 bytes - 文件大小
    4 bytes - 文件在数据区的偏移（相对于数据区起点）
    UTF-16LE 编码的文件名，以 2 字节空字符结尾
  数据区：所有文件内容依次排列
"""

import struct
import os
from pathlib import Path
from typing import List, Tuple
import logging

logger = logging.getLogger(__name__)


def unpack_arc(arc_path: str, out_dir: str) -> List[str]:
    """将 .arc 文件解压到指定目录，返回解压出的文件列表"""
    ensure_dir(out_dir)

    with open(arc_path, "rb") as f:
        data = f.read()

    if len(data) < 8:
        raise ValueError(f"ARC 文件过小或已损坏: {arc_path}")

    file_count = struct.unpack("<I", data[0:4])[0]
    header_size = struct.unpack("<I", data[4:8])[0]
    logger.info(f"解包 {arc_path}: {file_count} 个文件, 头部大小 {header_size}")

    extracted = []
    offset = 8
    data_base = 8 + header_size

    for i in range(file_count):
        if offset + 8 > len(data):
            raise ValueError(f"ARC 头部损坏，在第 {i} 个文件处越界")

        file_size = struct.unpack("<I", data[offset : offset + 4])[0]
        file_offset = struct.unpack("<I", data[offset + 4 : offset + 8])[0]

        # 读取 UTF-16LE 文件名
        name_offset = offset + 8
        name_chars = []
        while name_offset + 2 <= len(data):
            ch = struct.unpack("<H", data[name_offset : name_offset + 2])[0]
            name_offset += 2
            if ch == 0:
                break
            name_chars.append(chr(ch))
        filename = "".join(name_chars)

        file_data = data[data_base + file_offset : data_base + file_offset + file_size]
        out_path = os.path.join(out_dir, filename)
        with open(out_path, "wb") as wf:
            wf.write(file_data)
        extracted.append(filename)

        offset = name_offset

    logger.info(f"解包完成: {len(extracted)} 个文件 -> {out_dir}")
    return extracted


def pack_arc(src_dir: str, arc_path: str):
    """将目录内所有文件打包为 .arc"""
    ensure_dir(os.path.dirname(arc_path) or ".")

    # 收集所有文件（不包括子目录中的文件，保持与 PHP 工具一致）
    files = []
    for entry in sorted(os.listdir(src_dir)):
        full = os.path.join(src_dir, entry)
        if os.path.isfile(full):
            files.append(full)

    logger.info(f"打包 {len(files)} 个文件 -> {arc_path}")

    files_header = bytearray()
    files_container = bytearray()
    current_offset = 0

    for fpath in files:
        with open(fpath, "rb") as f:
            content = f.read()
        file_size = len(content)
        filename = os.path.basename(fpath)

        # 文件名转为 UTF-16LE 并以空字符结尾
        name_bytes = filename.encode("utf-16-le") + b"\x00\x00"

        files_header += struct.pack("<I", file_size)
        files_header += struct.pack("<I", current_offset)
        files_header += name_bytes

        files_container += content
        current_offset += file_size

    header = struct.pack("<I", len(files)) + struct.pack("<I", len(files_header))
    with open(arc_path, "wb") as f:
        f.write(header + files_header + files_container)

    logger.info(f"打包完成: {arc_path} ({len(header + files_header + files_container)} bytes)")


def ensure_dir(path: str) -> Path:
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p
