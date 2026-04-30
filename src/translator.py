# -*- coding: utf-8 -*-
"""翻译 API 接口，支持多后端（DeepSeek / OpenAI / Claude / Gemini / Local）"""

import os
import re
import time
import logging
import asyncio
from typing import List, Dict, Optional, Callable
from concurrent.futures import ThreadPoolExecutor

try:
    import openai
except ImportError:
    openai = None

try:
    import anthropic
except ImportError:
    anthropic = None

try:
    import google.generativeai as genai
except ImportError:
    genai = None

import httpx

logger = logging.getLogger(__name__)


class Translator:
    """通用翻译器"""

    def __init__(self, config: dict):
        self.cfg = config
        self.provider = config.get("api", {}).get("provider", "deepseek").lower()
        self.base_url = config.get("api", {}).get("base_url", "")
        self.model = config.get("api", {}).get("model", "deepseek-chat")
        self.api_key = config.get("api", {}).get("api_key", "")
        if not self.api_key:
            self.api_key = os.environ.get("LLM_API_KEY", "")
        self.timeout = config.get("api", {}).get("timeout", 120)
        self.max_retries = config.get("api", {}).get("max_retries", 3)
        self.concurrency = config.get("api", {}).get("concurrency", 5)
        self.retry_delay = config.get("api", {}).get("retry_delay", 2.0)

        self.system_prompt = config.get("prompt", {}).get("system_prompt", "")
        self.user_template = config.get("prompt", {}).get("user_prompt_template", "{text}")
        self.source_lang = config.get("prompt", {}).get("source_lang", "Japanese")
        self.target_lang = config.get("prompt", {}).get("target_lang", "Simplified Chinese")

        self.temperature = config.get("generation", {}).get("temperature", 0.3)
        self.max_tokens = config.get("generation", {}).get("max_tokens", 4096)
        self.top_p = config.get("generation", {}).get("top_p", 0.9)

        self.batch_enabled = config.get("batch", {}).get("enabled", True)
        self.batch_size = config.get("batch", {}).get("batch_size", 50)
        self.batch_separator = config.get("batch", {}).get("separator", "\n---BATCH_SEPARATOR---\n")
        self.add_index_prefix = config.get("batch", {}).get("add_index_prefix", True)

        self._client = None
        self._init_client()

    def _init_client(self):
        """初始化各 provider 的客户端"""
        if self.provider in ("deepseek", "openai", "azure_openai", "local"):
            if openai is None:
                raise ImportError("openai >= 1.0.0 未安装")
            kwargs = {"api_key": self.api_key, "timeout": self.timeout}
            if self.base_url:
                kwargs["base_url"] = self.base_url
            self._client = openai.AsyncOpenAI(**kwargs)

        elif self.provider == "anthropic":
            if anthropic is None:
                raise ImportError("anthropic >= 0.20.0 未安装")
            self._client = anthropic.AsyncAnthropic(api_key=self.api_key, timeout=self.timeout)

        elif self.provider == "google" or self.provider == "gemini":
            if genai is None:
                raise ImportError("google-generativeai >= 0.5.0 未安装")
            genai.configure(api_key=self.api_key)
            self._client = genai.GenerativeModel(model_name=self.model)

        else:
            raise ValueError(f"不支持的翻译 provider: {self.provider}")

    def translate_entries(self, entries: List, progress_callback: Optional[Callable] = None) -> List:
        """同步入口：批量翻译条目，返回更新后的条目列表"""
        return asyncio.run(self._translate_async(entries, progress_callback))

    async def _translate_async(self, entries: List, progress_callback: Optional[Callable] = None) -> List:
        """异步批量翻译"""
        if not self.batch_enabled:
            # 单条翻译
            sem = asyncio.Semaphore(self.concurrency)
            tasks = []
            for idx, entry in enumerate(entries):
                if getattr(entry, "translated", None):
                    continue
                tasks.append(self._translate_single_with_sem(sem, entry, idx, progress_callback))
            await asyncio.gather(*tasks, return_exceptions=True)
            return entries

        # 批量翻译
        from .utils import split_into_batches
        batches = list(split_into_batches(entries, self.batch_size))
        sem = asyncio.Semaphore(self.concurrency)

        for batch_idx, batch in enumerate(batches):
            # 跳过已有翻译的条目
            need_translate = [e for e in batch if not getattr(e, "translated", None)]
            if not need_translate:
                if progress_callback:
                    progress_callback(len(batch))
                continue

            await self._translate_batch_with_sem(sem, need_translate)
            if progress_callback:
                progress_callback(len(batch))

            if batch_idx < len(batches) - 1:
                await asyncio.sleep(0.5)  # 轻微限速

        return entries

    async def _translate_single_with_sem(self, sem, entry, idx, progress_callback):
        async with sem:
            result = await self._do_translate_single(getattr(entry, "text", ""))
            if result:
                entry.translated = result
            if progress_callback:
                progress_callback(1)

    async def _translate_batch_with_sem(self, sem, batch_entries):
        async with sem:
            texts = [getattr(e, "text", "") for e in batch_entries]
            results = await self._do_translate_batch(texts)
            for e, r in zip(batch_entries, results):
                if r:
                    e.translated = r

    async def _do_translate_single(self, text: str) -> str:
        """单条翻译"""
        prompt = self.user_template.replace("{text}", text)
        messages = []
        if self.system_prompt:
            messages.append({"role": "system", "content": self.system_prompt})
        messages.append({"role": "user", "content": prompt})

        for attempt in range(self.max_retries):
            try:
                return await self._call_api(messages)
            except Exception as e:
                logger.warning(f"翻译请求失败 (尝试 {attempt + 1}/{self.max_retries}): {e}")
                if attempt < self.max_retries - 1:
                    await asyncio.sleep(self.retry_delay * (attempt + 1))
        return ""

    async def _do_translate_batch(self, texts: List[str]) -> List[str]:
        """批量翻译"""
        if not texts:
            return []

        if self.add_index_prefix:
            combined = self.batch_separator.join(
                f"[{i + 1}] {t}" for i, t in enumerate(texts)
            )
        else:
            combined = self.batch_separator.join(texts)

        prompt = self.user_template.replace("{text}", combined)
        messages = []
        if self.system_prompt:
            messages.append({"role": "system", "content": self.system_prompt})
        # 批量模式下追加批处理指令
        batch_instruction = (
            f"请逐条翻译以下内容，共 {len(texts)} 条。"
            "保持原有编号顺序，每条翻译后直接输出结果，不要添加额外说明。"
        )
        messages.append({"role": "user", "content": batch_instruction + "\n\n" + prompt})

        for attempt in range(self.max_retries):
            try:
                raw = await self._call_api(messages)
                return self._parse_batch_response(raw, len(texts))
            except Exception as e:
                logger.warning(f"批量翻译失败 (尝试 {attempt + 1}/{self.max_retries}): {e}")
                if attempt < self.max_retries - 1:
                    await asyncio.sleep(self.retry_delay * (attempt + 1))

        # 批量失败时逐条重试
        logger.info("批量翻译失败，降级为逐条翻译")
        results = []
        for t in texts:
            r = await self._do_translate_single(t)
            results.append(r)
        return results

    async def _call_api(self, messages: List[Dict]) -> str:
        """调用具体 API"""
        if self.provider in ("deepseek", "openai", "azure_openai", "local"):
            response = await self._client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=self.temperature,
                max_tokens=self.max_tokens,
                top_p=self.top_p,
            )
            return response.choices[0].message.content or ""

        elif self.provider == "anthropic":
            # Anthropic 使用 system 参数而非 message role
            system_msg = ""
            user_msgs = []
            for m in messages:
                if m["role"] == "system":
                    system_msg = m["content"]
                else:
                    user_msgs.append(m)
            response = await self._client.messages.create(
                model=self.model,
                max_tokens=self.max_tokens,
                temperature=self.temperature,
                system=system_msg,
                messages=user_msgs,
            )
            return response.content[0].text if response.content else ""

        elif self.provider in ("google", "gemini"):
            # Gemini 是同步客户端，在线程池中运行
            loop = asyncio.get_event_loop()
            return await loop.run_in_executor(None, self._call_gemini_sync, messages)

        return ""

    def _call_gemini_sync(self, messages: List[Dict]) -> str:
        """同步调用 Gemini"""
        prompt_parts = []
        for m in messages:
            prompt_parts.append(m["content"])
        response = self._client.generate_content(
            prompt_parts,
            generation_config=genai.types.GenerationConfig(
                temperature=self.temperature,
                max_output_tokens=self.max_tokens,
                top_p=self.top_p,
            ),
        )
        return response.text or ""

    def _parse_batch_response(self, raw: str, expected_count: int) -> List[str]:
        """解析批量翻译响应"""
        if not raw:
            return [""] * expected_count

        # 尝试按编号解析 [1] ... [2] ...
        pattern = re.compile(r"\[(\d+)\]\s*(.*?)(?=\[\d+\]|$)", re.DOTALL)
        matches = pattern.findall(raw)
        if matches and len(matches) == expected_count:
            results = [""] * expected_count
            for idx_str, content in matches:
                idx = int(idx_str) - 1
                if 0 <= idx < expected_count:
                    results[idx] = content.strip()
            return results

        # 尝试按分隔符拆分
        parts = raw.split(self.batch_separator.strip())
        if len(parts) == expected_count:
            return [p.strip() for p in parts]

        # 回退：如果只有一行但期望多条，可能是模型没有分隔
        if expected_count > 1:
            logger.warning(f"批量响应解析困难，返回 {len(parts)} 段但期望 {expected_count} 段")

        # 尽力分配
        results = [p.strip() for p in parts[:expected_count]]
        while len(results) < expected_count:
            results.append("")
        return results
