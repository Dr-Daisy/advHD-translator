# -*- coding: utf-8 -*-
""".ws2 脚本加密/解密（纯 Python 实现）

AdvHD 引擎 v1.9 使用 byte rotation cipher：
  decrypt: left = (b << 6) & 255; return (b >> 2) | left
  encrypt: left = (b << 2) & 255; return (b >> 6) | left

用户可在 config.yaml 中调整算法参数以适配不同变种。
"""

from typing import Callable


def get_crypto_funcs(algorithm: str, params: dict):
    """根据配置返回 (encrypt_func, decrypt_func)"""
    if algorithm == "byte_rotate":
        shift_r = params.get("decrypt_shift_right", 2)
        shift_l = params.get("decrypt_shift_left", 6)
        mask = params.get("mask", 255)

        def decrypt(data: bytes) -> bytes:
            return bytes(_byte_rotate(b, shift_r, shift_l, mask) for b in data)

        # encrypt 是 decrypt 的逆运算
        # 若 decrypt 为 (b >> R) | ((b << L) & M)
        # 则 encrypt 为 (b >> L) | ((b << R) & M)  当 R + L = 8 时
        def encrypt(data: bytes) -> bytes:
            return bytes(_byte_rotate(b, shift_l, shift_r, mask) for b in data)

        return encrypt, decrypt

    elif algorithm == "none" or algorithm is None:
        return lambda d: d, lambda d: d

    else:
        raise ValueError(f"不支持的加密算法: {algorithm}")


def _byte_rotate(b: int, shift_right: int, shift_left: int, mask: int) -> int:
    """单字节旋转运算"""
    left = (b << shift_left) & mask
    return (b >> shift_right) | left


def decrypt_ws2_file(src_path: str, dst_path: str, decrypt_func: Callable[[bytes], bytes]):
    """解密单个 .ws2 文件"""
    with open(src_path, "rb") as f:
        data = f.read()
    decrypted = decrypt_func(data)
    with open(dst_path, "wb") as f:
        f.write(decrypted)


def encrypt_ws2_file(src_path: str, dst_path: str, encrypt_func: Callable[[bytes], bytes]):
    """加密单个 .ws2 文件"""
    with open(src_path, "rb") as f:
        data = f.read()
    encrypted = encrypt_func(data)
    with open(dst_path, "wb") as f:
        f.write(encrypted)
