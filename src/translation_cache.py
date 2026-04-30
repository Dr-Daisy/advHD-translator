# -*- coding: utf-8 -*-
"""翻译缓存管理，避免重复调用 API，节省费用"""

import os
import json
import logging
from typing import Dict, Optional

logger = logging.getLogger(__name__)


class TranslationCache:
    """翻译缓存，支持内存 + 磁盘双级缓存"""

    def __init__(self, cache_file: str = "", strategy: str = "both"):
        self.cache_file = cache_file
        self.strategy = strategy  # memory, disk, both
        self._memory: Dict[str, str] = {}
        self._dirty = False

        if strategy in ("disk", "both") and cache_file:
            self._load_disk()

    def _load_disk(self):
        if os.path.exists(self.cache_file):
            try:
                with open(self.cache_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    self._memory.update(data)
                    logger.info(f"加载翻译缓存: {len(data)} 条 (来自 {self.cache_file})")
            except Exception as e:
                logger.warning(f"加载缓存文件失败: {e}")

    def save(self):
        """将内存缓存持久化到磁盘"""
        if self.strategy in ("disk", "both") and self.cache_file and self._dirty:
            os.makedirs(os.path.dirname(self.cache_file) or ".", exist_ok=True)
            with open(self.cache_file, "w", encoding="utf-8") as f:
                json.dump(self._memory, f, ensure_ascii=False, indent=2)
            self._dirty = False
            logger.info(f"保存翻译缓存: {len(self._memory)} 条 -> {self.cache_file}")

    def get(self, key: str) -> Optional[str]:
        return self._memory.get(key)

    def set(self, key: str, value: str):
        self._memory[key] = value
        self._dirty = True

    def apply_to_entries(self, entries):
        """尝试从缓存填充条目的 translated 字段，返回命中数量"""
        hits = 0
        for entry in entries:
            key = getattr(entry, "hash", None) or getattr(entry, "text", "")
            cached = self.get(key)
            if cached and not getattr(entry, "translated", None):
                entry.translated = cached
                hits += 1
        logger.info(f"缓存命中: {hits} / {len(entries)}")
        return hits

    def update_from_entries(self, entries):
        """将已翻译的条目写入缓存"""
        added = 0
        for entry in entries:
            key = getattr(entry, "hash", None) or getattr(entry, "text", "")
            translated = getattr(entry, "translated", "")
            if translated and key:
                if key not in self._memory:
                    self.set(key, translated)
                    added += 1
        logger.info(f"缓存更新: 新增 {added} 条")
        return added

    def __len__(self):
        return len(self._memory)
