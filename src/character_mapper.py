# -*- coding: utf-8 -*-
"""字符后处理：OpenCC 简繁转换 + SJIS 兼容回退映射"""

import logging
from typing import Dict

try:
    import opencc
    HAS_OPENCC = True
except ImportError:
    HAS_OPENCC = False

logger = logging.getLogger(__name__)


class CharacterMapper:
    """字符映射器，负责将翻译后的文本处理为引擎可安全显示的字符"""

    def __init__(self, opencc_config: str = "", char_map: Dict[str, str] = None, encoding: str = "cp932"):
        self.opencc_config = opencc_config
        self.char_map = char_map or {}
        self.encoding = encoding
        self._converter = None
        if opencc_config and HAS_OPENCC:
            try:
                self._converter = opencc.OpenCC(opencc_config)
            except Exception as e:
                logger.warning(f"OpenCC 初始化失败 ({opencc_config}): {e}")
        elif opencc_config and not HAS_OPENCC:
            logger.warning("opencc-python-reimplemented 未安装，跳过简繁转换")

    def process(self, text: str) -> str:
        """完整处理流程：OpenCC -> 手动字符映射 -> 编码回退"""
        result = text
        if self._converter:
            result = self._converter.convert(result)
        if self.char_map:
            result = self._apply_char_map(result)
        result = self._ensure_encoding(result)
        return result

    def _apply_char_map(self, text: str) -> str:
        """应用手动字符映射表"""
        result = []
        for ch in text:
            result.append(self.char_map.get(ch, ch))
        return "".join(result)

    def _ensure_encoding(self, text: str) -> str:
        """确保文本可被目标编码编码，不可编码字符尝试近似替代"""
        if self.encoding in ("utf-8", "utf_8", "utf8"):
            return text

        result = []
        for ch in text:
            try:
                ch.encode(self.encoding)
                result.append(ch)
            except UnicodeEncodeError:
                # 尝试在映射表中查找替代
                fallback = self.char_map.get(ch)
                if fallback:
                    result.append(fallback)
                else:
                    # 使用通用替代字符（避免输出 ? 导致乱码）
                    # 这里保留原字符，让编译器报错以便用户补充映射
                    result.append(ch)
        return "".join(result)

    def is_encodable(self, text: str) -> bool:
        """检查文本是否可被目标编码直接编码"""
        if self.encoding in ("utf-8", "utf_8", "utf8"):
            return True
        try:
            text.encode(self.encoding)
            return True
        except UnicodeEncodeError:
            return False
