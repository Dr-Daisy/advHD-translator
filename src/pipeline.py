# -*- coding: utf-8 -*-
"""主流程编排器：串联解包 -> 反编译 -> 提取 -> 翻译 -> 应用 -> 编译 -> 打包"""

import os
import shutil
import logging
from pathlib import Path
from typing import List, Optional
from tqdm import tqdm

from .config_loader import Config
from .arc_handler import unpack_arc, pack_arc
from .ws2_crypto import get_crypto_funcs
from .text_extractor import extract_from_src, save_extracted, load_extracted
from .text_applier import apply_translations, verify_no_japanese
from .character_mapper import CharacterMapper
from .translator import Translator
from .translation_cache import TranslationCache
from .crypto_detector import detect_and_update_config
from .utils import ensure_dir, get_env_or_config

logger = logging.getLogger(__name__)


class Pipeline:
    """AdvHD 翻译流水线"""

    def __init__(self, config: Config):
        self.cfg = config
        self._setup_paths()
        self._setup_engine()
        self._setup_mapper()

    def _setup_paths(self):
        """解析并创建所有路径"""
        self.work_dir = self.cfg.get("paths.work_dir", "./work")
        self.arc_input = self.cfg.get("paths.arc_input", "./original/Rio.arc")
        self.arc_output = self.cfg.get("paths.arc_output", "./output/Rio.arc")
        self.script_dir = os.path.join(self.work_dir, self.cfg.get("paths.script_subdir", "scripts"))
        self.translation_file = os.path.join(self.work_dir, self.cfg.get("paths.translation_file", "translations.json"))
        self.cache_file = os.path.join(self.work_dir, self.cfg.get("paths.cache_file", "translation_cache.json"))
        self.extracted_file = os.path.join(self.work_dir, self.cfg.get("paths.extracted_file", "extracted.json"))
        self.backup_original = self.cfg.get("paths.backup_original", True)
        self.backup_suffix = self.cfg.get("paths.backup_suffix", ".bak")

        ensure_dir(self.work_dir)
        ensure_dir(self.script_dir)
        ensure_dir(os.path.dirname(self.arc_output) or ".")

    def _setup_engine(self):
        """初始化引擎参数"""
        self.engine_version = self.cfg.get("engine.version", "1.9")
        self.encoding = self.cfg.get("engine.encoding", "cp932")
        self.encrypt = self.cfg.get("engine.encrypt", True)
        self.encrypt_algorithm = self.cfg.get("engine.encrypt_algorithm", "byte_rotate")
        self.encrypt_params = self.cfg.get("engine.encrypt_params", {})
        self.specific_offsets = self.cfg.get("engine.specific_offsets", {})
        self.ignore_files = self.cfg.get("engine.ignore_files", [])
        self.encrypt_func, self.decrypt_func = get_crypto_funcs(self.encrypt_algorithm, self.encrypt_params)

    def _setup_mapper(self):
        """初始化字符映射器"""
        pp = self.cfg.section("post_process")
        opencc_cfg = pp.get("opencc.config", "")
        char_map = pp.get("sjis_fallback.char_map", {})
        self.mapper = CharacterMapper(opencc_cfg, char_map, self.encoding)
        self.control_codes = pp.get("control_codes", [])

    def run(self):
        """执行完整流水线"""
        stages = self.cfg.get("pipeline.stages", [])
        opts = self.cfg.get("pipeline.stage_options", {})

        for stage in stages:
            so = opts.get(stage, {})
            if not so.get("enabled", True):
                logger.info(f"跳过阶段: {stage}")
                continue

            logger.info(f"====== 阶段: {stage} ======")
            handler = getattr(self, f"stage_{stage}", None)
            if handler:
                handler(so)
            else:
                logger.warning(f"未知阶段: {stage}")

        logger.info("====== 流水线全部完成 ======")

    # ------------------------------------------------------------------
    # 各阶段实现
    # ------------------------------------------------------------------

    def stage_unpack(self, opts: dict):
        """从 .arc 解压脚本到工作目录"""
        if opts.get("skip_if_exists") and os.listdir(self.script_dir):
            logger.info("脚本目录已存在且非空，跳过解包")
            return

        if not os.path.exists(self.arc_input):
            raise FileNotFoundError(f"输入 ARC 文件不存在: {self.arc_input}")

        # 清空脚本目录
        if os.path.isdir(self.script_dir):
            shutil.rmtree(self.script_dir)
        ensure_dir(self.script_dir)

        unpack_arc(self.arc_input, self.script_dir)

    def stage_decompile(self, opts: dict):
        """调用 PHP 工具反编译 .ws2 -> .src"""
        import subprocess

        # 查找 ws2_decompile.php
        tool_dir = os.path.join(os.path.dirname(__file__), "..", "tools")
        decompiler = os.path.join(tool_dir, "ws2_decompile.php")
        if not os.path.exists(decompiler):
            raise FileNotFoundError(f"找不到反编译工具: {decompiler}")

        # 若启用加密且未配置参数，先自动检测
        if self.encrypt:
            sample_ws2 = None
            for f in sorted(os.listdir(self.script_dir)):
                if f.endswith(".ws2"):
                    sample_ws2 = os.path.join(self.script_dir, f)
                    break
            if sample_ws2:
                ok = detect_and_update_config(self.cfg.raw(), sample_ws2)
                if ok:
                    # 重新读取可能更新的加密参数
                    self._setup_engine()
                else:
                    logger.warning("加密参数自动检测失败，将使用默认参数尝试")

        # 若加密则传递 -d=1
        decrypt_flag = "-d=1" if self.encrypt else ""
        cmd = ["php", decompiler, self.script_dir, str(self.engine_version)]
        if decrypt_flag:
            cmd.append(decrypt_flag)

        logger.info(f"执行: {' '.join(cmd)}")
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            logger.error(f"反编译失败:\n{result.stderr}")
            raise RuntimeError("反编译阶段出错")
        logger.info("反编译完成")

    def stage_extract(self, opts: dict):
        """从 .src 提取待翻译文本"""
        if opts.get("skip_if_exists") and os.path.exists(self.extracted_file):
            logger.info("提取文件已存在，跳过提取")
            return

        entries = extract_from_src(self.script_dir, self.cfg.raw())
        save_extracted(entries, self.extracted_file)
        logger.info(f"已保存提取结果: {self.extracted_file}")

    def stage_translate(self, opts: dict):
        """调用 LLM API 翻译"""
        if not os.path.exists(self.extracted_file):
            logger.warning("提取文件不存在，跳过翻译")
            return

        entries = load_extracted(self.extracted_file)
        if not entries:
            logger.warning("没有待翻译条目")
            return

        # 初始化缓存
        cache = TranslationCache(self.cache_file, self.cfg.get("translation.cache.strategy", "both"))
        cache.apply_to_entries(entries)

        # 过滤已翻译
        if opts.get("skip_translated", True):
            to_translate = [e for e in entries if not e.translated]
        else:
            to_translate = entries

        if not to_translate:
            logger.info("所有条目已有翻译，无需调用 API")
            return

        logger.info(f"待翻译条目: {len(to_translate)}")

        # 初始化翻译器
        translator = Translator(self.cfg.raw().get("translation", {}))

        # 进度条
        pbar = tqdm(total=len(to_translate), desc="翻译中")

        def on_progress(n):
            pbar.update(n)

        try:
            translator.translate_entries(to_translate, progress_callback=on_progress)
        finally:
            pbar.close()

        # 更新缓存
        cache.update_from_entries(entries)
        cache.save()

        # 保存结果
        save_extracted(entries, self.translation_file)
        logger.info(f"翻译完成，已保存: {self.translation_file}")

    def stage_apply(self, opts: dict):
        """将翻译结果写回 .src"""
        if not os.path.exists(self.translation_file):
            logger.warning("翻译文件不存在，跳过应用")
            return

        entries = load_extracted(self.translation_file)
        entries = [e for e in entries if e.translated]
        if not entries:
            logger.warning("没有可应用的翻译")
            return

        apply_translations(
            self.script_dir,
            entries,
            self.mapper,
            self.encoding,
            self.control_codes,
        )

        # 验证
        count, details = verify_no_japanese(self.script_dir, self.encoding)
        if count > 0:
            logger.warning(f"验证发现 {count} 处仍有日文残留（可能是 %LC 名字或分隔符・）")
            for d in details[:10]:
                logger.warning(f"  {d[0]}:{d[1]} {d[2]}")
        else:
            logger.info("验证通过：未检测到日文假名残留")

    def stage_compile(self, opts: dict):
        """调用 PHP 工具编译 .src -> .ws2"""
        import subprocess

        tool_dir = os.path.join(os.path.dirname(__file__), "..", "tools")
        compiler = os.path.join(tool_dir, "ws2_compile.php")
        if not os.path.exists(compiler):
            raise FileNotFoundError(f"找不到编译工具: {compiler}")

        cmd = ["php", compiler, self.script_dir, str(self.engine_version), "update"]
        logger.info(f"执行: {' '.join(cmd)}")
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            logger.error(f"编译失败:\n{result.stderr}")
            raise RuntimeError("编译阶段出错")
        logger.info("编译完成")

        # PHP 工具输出 .ws2u 文件，需要重命名为 .ws2
        for fname in os.listdir(self.script_dir):
            if fname.endswith(".ws2u"):
                src = os.path.join(self.script_dir, fname)
                dst = os.path.join(self.script_dir, fname[:-1])  # remove trailing 'u'
                shutil.move(src, dst)
                logger.debug(f"重命名: {fname} -> {fname[:-1]}")

        # 清理中间文件（可选）
        for fname in os.listdir(self.script_dir):
            if fname.endswith(".src") or fname.endswith(".cmp") or fname.endswith(".err"):
                fpath = os.path.join(self.script_dir, fname)
                if os.path.isfile(fpath):
                    os.remove(fpath)

    def stage_pack(self, opts: dict):
        """将脚本目录打包为 .arc"""
        # 备份原始 arc
        if self.backup_original and os.path.exists(self.arc_output):
            backup_path = self.arc_output + self.backup_suffix
            shutil.copy2(self.arc_output, backup_path)
            logger.info(f"已备份原始 ARC: {backup_path}")

        pack_arc(self.script_dir, self.arc_output)
        logger.info(f"输出文件: {self.arc_output}")
