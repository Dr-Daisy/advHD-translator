# -*- coding: utf-8 -*-
"""YAML 配置加载与校验"""

import os
import yaml
from pathlib import Path
from typing import Any, Dict

DEFAULT_CONFIG_PATH = "config.yaml"


class Config:
    """配置对象，支持字典式访问"""

    def __init__(self, data: Dict[str, Any]):
        self._data = data

    def get(self, key: str, default=None):
        keys = key.split(".")
        val = self._data
        for k in keys:
            if isinstance(val, dict) and k in val:
                val = val[k]
            else:
                return default
        return val

    def __getitem__(self, key: str):
        return self.get(key)

    def section(self, key: str) -> "Config":
        val = self.get(key, {})
        if not isinstance(val, dict):
            val = {}
        return Config(val)

    def raw(self) -> Dict[str, Any]:
        return self._data


def load_config(path: str = DEFAULT_CONFIG_PATH) -> Config:
    """加载 YAML 配置文件，并做基础校验"""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"配置文件不存在: {path}")

    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)

    if not isinstance(data, dict):
        raise ValueError("配置文件格式错误：根节点必须是字典")

    # 自动补全必要字段的默认值
    _fill_defaults(data)

    # 解析环境变量引用（如 ${HOME} 或 $HOME）
    data = _resolve_env_vars(data)

    # 解析 prompt 模板中的语言变量（如 {source_lang} / {target_lang}）
    _resolve_prompt_vars(data)

    return Config(data)


def _fill_defaults(data: Dict[str, Any]):
    """为缺失的关键字段填充默认值"""
    if "engine" not in data:
        data["engine"] = {}
    engine = data["engine"]
    engine.setdefault("version", "1.9")
    engine.setdefault("encoding", "cp932")
    engine.setdefault("encrypt", True)
    engine.setdefault("encrypt_algorithm", "byte_rotate")
    engine.setdefault("encrypt_params", {})
    engine.setdefault("specific_offsets", {})
    engine.setdefault("ignore_files", [])
    if "crypto_detection" not in engine:
        engine["crypto_detection"] = {}
    cd = engine["crypto_detection"]
    cd.setdefault("enabled", True)
    cd.setdefault("method", "local")
    cd.setdefault("sample_bytes", 256)
    cd.setdefault("confidence_threshold", 70)
    cd.setdefault("llm_system_prompt", "")
    # 将 api 配置透传给 crypto_detector，避免重复配置
    cd.setdefault("api_provider", config.get("translation", {}).get("api", {}).get("provider", "deepseek"))
    cd.setdefault("api_base_url", config.get("translation", {}).get("api", {}).get("base_url", ""))
    cd.setdefault("api_model", config.get("translation", {}).get("api", {}).get("model", "deepseek-chat"))
    cd.setdefault("api_key", config.get("translation", {}).get("api", {}).get("api_key", ""))

    if "paths" not in data:
        data["paths"] = {}
    paths = data["paths"]
    paths.setdefault("work_dir", "./work")
    paths.setdefault("arc_input", "./original/Rio.arc")
    paths.setdefault("arc_output", "./output/Rio.arc")
    paths.setdefault("script_subdir", "scripts")
    paths.setdefault("translation_file", "translations.json")
    paths.setdefault("cache_file", "translation_cache.json")
    paths.setdefault("extracted_file", "extracted.json")
    paths.setdefault("backup_original", True)
    paths.setdefault("backup_suffix", ".bak")

    if "translation" not in data:
        data["translation"] = {}
    trans = data["translation"]
    trans.setdefault("api", {})
    trans["api"].setdefault("provider", "deepseek")
    trans["api"].setdefault("base_url", "")
    trans["api"].setdefault("model", "deepseek-chat")
    trans["api"].setdefault("api_key", "")
    trans["api"].setdefault("timeout", 120)
    trans["api"].setdefault("max_retries", 3)
    trans["api"].setdefault("concurrency", 5)
    trans["api"].setdefault("retry_delay", 2.0)

    trans.setdefault("prompt", {})
    trans["prompt"].setdefault("system_prompt", "")
    trans["prompt"].setdefault("user_prompt_template", "{text}")
    trans["prompt"].setdefault("source_lang", "Japanese")
    trans["prompt"].setdefault("target_lang", "Simplified Chinese")

    trans.setdefault("generation", {})
    trans["generation"].setdefault("temperature", 0.3)
    trans["generation"].setdefault("max_tokens", 4096)
    trans["generation"].setdefault("top_p", 0.9)

    trans.setdefault("batch", {})
    trans["batch"].setdefault("enabled", True)
    trans["batch"].setdefault("batch_size", 50)
    trans["batch"].setdefault("separator", "\n---BATCH_SEPARATOR---\n")
    trans["batch"].setdefault("add_index_prefix", True)

    trans.setdefault("cache", {})
    trans["cache"].setdefault("enabled", True)
    trans["cache"].setdefault("strategy", "both")

    trans.setdefault("filters", {})
    trans["filters"].setdefault("skip_patterns", [])
    trans["filters"].setdefault("control_codes_only", [])
    trans["filters"].setdefault("min_length", 1)

    trans.setdefault("context", {})
    trans["context"].setdefault("enabled", False)
    trans["context"].setdefault("surrounding_lines", 2)

    if "extraction" not in data:
        data["extraction"] = {}
    extraction = data["extraction"]
    extraction.setdefault("opcodes", ["DisplayMessage", "DisplayMessage2D", "ShowChoice", "SetDisplayName"])
    extraction.setdefault("extract_names", True)
    extraction.setdefault("extract_choices", True)

    if "post_process" not in data:
        data["post_process"] = {}
    pp = data["post_process"]
    pp.setdefault("opencc", {"enabled": True, "config": "s2t"})
    pp.setdefault("sjis_fallback", {"enabled": True, "char_map": {}})
    pp.setdefault("control_codes", ["%K%P", "%K", "%P", "%LC", "%N", "%FS", "%FE"])
    pp.setdefault("line_ending", {"style": "\n", "preserve_original": True})

    if "pipeline" not in data:
        data["pipeline"] = {}
    pipeline = data["pipeline"]
    pipeline.setdefault("stages", ["unpack", "decompile", "extract", "translate", "apply", "compile", "pack"])
    pipeline.setdefault("stage_options", {})
    for stage in pipeline["stages"]:
        if stage not in pipeline["stage_options"]:
            pipeline["stage_options"][stage] = {}
        pipeline["stage_options"][stage].setdefault("enabled", True)
        if stage in ("unpack", "decompile", "extract", "compile"):
            pipeline["stage_options"][stage].setdefault("force", False)
            pipeline["stage_options"][stage].setdefault("skip_if_exists", False)
        if stage == "translate":
            pipeline["stage_options"][stage].setdefault("skip_translated", True)

    if "logging" not in data:
        data["logging"] = {}
    log = data["logging"]
    log.setdefault("level", "INFO")
    log.setdefault("format", "%(asctime)s [%(levelname)s] %(message)s")
    log.setdefault("log_file", "")


def _resolve_env_vars(obj: Any) -> Any:
    """递归解析字符串中的环境变量引用"""
    if isinstance(obj, str):
        return os.path.expandvars(obj)
    if isinstance(obj, dict):
        return {k: _resolve_env_vars(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_resolve_env_vars(v) for v in obj]
    return obj


def _resolve_prompt_vars(data: Dict[str, Any]):
    """将 prompt 模板中的 {source_lang} / {target_lang} 等占位符替换为实际值"""
    trans = data.get("translation", {})
    prompt_cfg = trans.get("prompt", {})

    source = prompt_cfg.get("source_lang", "Japanese")
    target = prompt_cfg.get("target_lang", "Simplified Chinese")

    # 同时支持 {source_lang} / {source_language} 两种写法
    replacements = {
        "{source_lang}": source,
        "{source_language}": source,
        "{target_lang}": target,
        "{target_language}": target,
    }

    def replace_in_obj(obj: Any) -> Any:
        if isinstance(obj, str):
            result = obj
            for placeholder, value in replacements.items():
                result = result.replace(placeholder, value)
            return result
        if isinstance(obj, dict):
            return {k: replace_in_obj(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [replace_in_obj(v) for v in obj]
        return obj

    # 替换 system_prompt 和 user_prompt_template
    if "system_prompt" in prompt_cfg:
        prompt_cfg["system_prompt"] = replace_in_obj(prompt_cfg["system_prompt"])
    if "user_prompt_template" in prompt_cfg:
        prompt_cfg["user_prompt_template"] = replace_in_obj(prompt_cfg["user_prompt_template"])

    # 同时替换 crypto_detection 中的 llm_system_prompt
    crypto_cfg = data.get("engine", {}).get("crypto_detection", {})
    if "llm_system_prompt" in crypto_cfg:
        crypto_cfg["llm_system_prompt"] = replace_in_obj(crypto_cfg["llm_system_prompt"])
