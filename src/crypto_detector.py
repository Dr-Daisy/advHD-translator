# -*- coding: utf-8 -*-
"""加密参数自动检测器

支持两种检测模式：
1. local  - 纯本地启发式：尝试所有 byte rotation 组合，通过 opcode 匹配与可打印字符比例评分
2. llm    - 本地筛选出候选后，调用 LLM API 做最终判断

AdvHD 引擎常见的 byte rotation cipher：
    decrypt(left, right): left = (b << left_shift) & mask; result = (b >> right_shift) | left
对于单字节 cipher，通常满足 right_shift + left_shift = 8，mask = 255。
"""

import os
import logging
from typing import List, Dict, Optional, Tuple
from .utils import get_env_or_config

logger = logging.getLogger(__name__)

# 从 PHP 工具中收集的已知 opcode 集合（十六进制字符串）
KNOWN_OPCODES = {
    "00", "01", "02", "04", "05", "06", "07", "08", "09",
    "0A", "0B", "0D", "0E", "0F", "11", "12", "13", "14",
    "15", "16", "17", "18", "19", "1A", "1B", "1C", "1D",
    "1E", "1F", "20", "28", "29", "2A", "2D", "2E", "32",
    "33", "34", "35", "36", "37", "38", "39", "3A", "3B",
    "3D", "3E", "3F", "40", "41", "42", "43", "44", "45",
    "46", "47", "48", "4A", "51", "52", "53", "56", "57",
    "58", "5B", "5C", "64", "65", "66", "67", "68", "6E",
    "6F", "73", "75", "78", "7A", "7B", "84", "97", "E6",
    "F0", "FB", "FC", "FD", "FF",
}

# 某些 opcode 后面紧跟的通常是可读字符串（脚本文件名）
# 这些 opcode 作为"强信号"，命中时给予更高权重
STRONG_FILE_OPCODES = {"04", "14", "2D"}  # RunFile, DisplayMessage, DisplayMessage2D


class CryptoDetector:
    """.ws2 加密参数检测器"""

    def __init__(self, config: dict):
        self.cfg = config
        self.method = config.get("method", "local")
        self.sample_bytes = config.get("sample_bytes", 256)
        self.confidence_threshold = config.get("confidence_threshold", 70)
        self.llm_system_prompt = config.get(
            "llm_system_prompt",
            "",
        )
        self._llm_client = None

    def detect(self, file_path: str) -> Optional[Dict]:
        """检测指定 .ws2 文件的加密参数，返回最佳参数字典或 None"""
        if not os.path.exists(file_path):
            logger.error(f"检测目标不存在: {file_path}")
            return None

        with open(file_path, "rb") as f:
            raw = f.read(self.sample_bytes)

        if not raw:
            logger.error("文件为空")
            return None

        logger.info(f"开始检测加密参数: {os.path.basename(file_path)} (方法={self.method})")

        # 阶段 1：本地候选生成
        candidates = self._local_bruteforce(raw)
        if not candidates:
            logger.warning("本地检测未找到任何候选参数")
            return None

        best_local = candidates[0]
        logger.info(
            f"本地最佳候选: shift_right={best_local['params']['decrypt_shift_right']}, "
            f"置信分={best_local['score']:.1f}"
        )

        # 如果本地置信分足够高，直接返回
        if best_local["score"] >= self.confidence_threshold:
            logger.info("本地置信分超过阈值，直接采用")
            return best_local["params"]

        # 阶段 2：若方法为 llm 且置信分不足，调用 LLM 辅助
        if self.method == "llm":
            logger.info("本地置信分不足，启用 LLM 辅助检测")
            return self._llm_assist(raw, candidates)

        # 否则返回本地最佳（即使置信分不高）
        logger.warning(
            f"本地置信分 ({best_local['score']:.1f}) 低于阈值 "
            f"({self.confidence_threshold})，但未启用 LLM 辅助。返回最佳猜测。"
        )
        return best_local["params"]

    def _local_bruteforce(self, raw: bytes) -> List[Dict]:
        """本地暴力尝试所有 shift 组合，返回按评分排序的候选列表"""
        candidates = []

        # 尝试 shift_right = 1..7（shift_right=0 或 8 等于无加密）
        for shift_r in range(1, 8):
            shift_l = 8 - shift_r
            params = {
                "decrypt_shift_right": shift_r,
                "decrypt_shift_left": shift_l,
                "mask": 255,
            }
            decrypted = bytes(_byte_rotate(b, shift_r, shift_l, 255) for b in raw)
            score = self._score_decryption(decrypted)
            candidates.append({"params": params, "score": score, "preview": decrypted[:64]})

        candidates.sort(key=lambda x: x["score"], reverse=True)
        return candidates

    def _score_decryption(self, data: bytes) -> float:
        """对解密结果进行多维度评分，返回 0-100 的浮点数"""
        if not data:
            return 0.0

        score = 0.0
        first_byte = f"{data[0]:02X}"

        # 1. 首字节是否为已知 opcode（最强信号）
        if first_byte in KNOWN_OPCODES:
            score += 40.0
            if first_byte in STRONG_FILE_OPCODES:
                score += 15.0
        else:
            # 首字节完全未知，大幅扣分
            score -= 30.0

        # 2. 检查前 32 字节中的已知 opcode 密度
        known_count = 0
        for b in data[:32]:
            if f"{b:02X}" in KNOWN_OPCODES:
                known_count += 1
        score += (known_count / 32.0) * 15.0

        # 3. 可打印 ASCII 比例（脚本中通常包含大量 ASCII 文件名/参数）
        printable = sum(1 for b in data if 32 <= b <= 126)
        printable_ratio = printable / len(data)
        score += printable_ratio * 20.0

        # 4. 惩罚极端值（加密数据的典型特征）
        zeros = data.count(0)
        ff_count = data.count(0xFF)
        if zeros > len(data) * 0.3 or ff_count > len(data) * 0.3:
            score -= 20.0

        # 5. 检查是否有合理的字符串结构
        # 很多 opcode 后面跟着一个 Pascal 风格字符串：1字节长度 + 内容
        if len(data) >= 3:
            str_len = data[1]
            if 1 <= str_len <= 32 and (2 + str_len) <= len(data):
                # 检查字符串内容是否均为可打印字符
                substr = data[2 : 2 + str_len]
                if all(32 <= b <= 126 for b in substr):
                    score += 10.0

        return max(0.0, min(100.0, score))

    def _llm_assist(self, raw: bytes, candidates: List[Dict]) -> Optional[Dict]:
        """调用 LLM API 辅助判断最佳加密参数"""
        import asyncio

        # 只取前 3 个候选，构造对比材料
        top_candidates = candidates[:3]

        prompt_parts = []
        for idx, cand in enumerate(top_candidates):
            shift_r = cand["params"]["decrypt_shift_right"]
            shift_l = cand["params"]["decrypt_shift_left"]
            preview = cand["preview"]
            hex_str = preview.hex(" ").upper()
            # 尝试解码为 cp932 看可读性
            try:
                text_preview = preview.decode("cp932", errors="replace").replace("\x00", ".")
            except Exception:
                text_preview = "[decode error]"

            prompt_parts.append(
                f"候选 {idx + 1}: shift_right={shift_r}, shift_left={shift_l}\n"
                f"  十六进制: {hex_str}\n"
                f"  文本预览: {text_preview[:50]}\n"
                f"  本地评分: {cand['score']:.1f}/100\n"
            )

        user_prompt = (
            "请分析以下加密游戏脚本文件的解密候选结果，判断哪一组参数最合理。\n\n"
            + "\n".join(prompt_parts)
            + "\n请只回答最佳候选的编号（1/2/3），如果都不合理请回答 0。"
        )

        try:
            loop = asyncio.get_event_loop()
            answer = loop.run_until_complete(self._call_llm(user_prompt))
            answer = answer.strip()
            logger.info(f"LLM 辅助检测结果: {answer}")

            # 解析回答中的数字
            import re
            nums = re.findall(r"\d+", answer)
            if nums:
                choice = int(nums[0])
                if 1 <= choice <= len(top_candidates):
                    selected = top_candidates[choice - 1]
                    logger.info(
                        f"采用 LLM 推荐的参数: shift_right={selected['params']['decrypt_shift_right']}"
                    )
                    return selected["params"]

            logger.warning("LLM 未给出有效选择，回退到本地最佳")
            return candidates[0]["params"]

        except Exception as e:
            logger.error(f"LLM 辅助检测失败: {e}")
            return candidates[0]["params"]

    async def _call_llm(self, user_prompt: str) -> str:
        """调用 LLM API（复用 translator.py 中的逻辑但简化）"""
        # 延迟导入，避免循环依赖
        from .translator import Translator

        # 构造最小化翻译器配置
        trans_cfg = {
            "api": {
                "provider": self.cfg.get("api_provider", "deepseek"),
                "base_url": self.cfg.get("api_base_url", ""),
                "model": self.cfg.get("api_model", "deepseek-chat"),
                "api_key": get_env_or_config("LLM_API_KEY", self.cfg.get("api_key", "")),
                "timeout": 60,
                "max_retries": 2,
                "concurrency": 1,
                "retry_delay": 2.0,
            },
            "prompt": {
                "system_prompt": self.llm_system_prompt,
                "user_prompt_template": "{text}",
            },
            "generation": {
                "temperature": 0.1,
                "max_tokens": 256,
                "top_p": 0.9,
            },
            "batch": {"enabled": False},
        }

        translator = Translator(trans_cfg)
        # 单条翻译
        entries = [type("E", (), {"text": user_prompt, "translated": ""})()]
        await translator._translate_async(entries)
        return getattr(entries[0], "translated", "")


def _byte_rotate(b: int, shift_right: int, shift_left: int, mask: int) -> int:
    """单字节旋转"""
    left = (b << shift_left) & mask
    return (b >> shift_right) | left


def detect_and_update_config(config: dict, script_path: str) -> bool:
    """检测加密参数并更新配置字典，返回是否成功"""
    crypto_cfg = config.get("engine", {}).get("crypto_detection", {})
    if not crypto_cfg.get("enabled", True):
        return True

    # 如果用户已明确填写了 encrypt_params，则跳过自动检测
    existing = config.get("engine", {}).get("encrypt_params", {})
    if existing and existing.get("decrypt_shift_right") is not None:
        logger.info("用户已手动配置加密参数，跳过自动检测")
        return True

    detector = CryptoDetector(crypto_cfg)
    params = detector.detect(script_path)

    if params:
        config["engine"]["encrypt_params"] = params
        logger.info(
            f"自动检测成功：使用 shift_right={params['decrypt_shift_right']}, "
            f"shift_left={params['decrypt_shift_left']}, mask={params['mask']}"
        )
        return True
    else:
        logger.error("自动检测失败，请手动在 config.yaml 中设置 engine.encrypt_params")
        return False
