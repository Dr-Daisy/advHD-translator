#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AdvHD Translator
WillPlus AdvHD 引擎视觉小说翻译工具

用法:
    python main.py [--config config.yaml]

环境变量:
    LLM_API_KEY     翻译 API 密钥（优先于配置文件中的 api_key）
"""

import argparse
import sys
import os

# 将 src 加入路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

from src.config_loader import load_config
from src.pipeline import Pipeline
from src.utils import setup_logging


def main():
    parser = argparse.ArgumentParser(
        description="AdvHD Translator - WillPlus AdvHD 引擎脚本翻译工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python main.py                          # 使用默认 config.yaml
  python main.py --config my_config.yaml  # 使用自定义配置
  LLM_API_KEY=sk-xxxx python main.py      # 通过环境变量传入密钥
        """,
    )
    parser.add_argument(
        "--config",
        "-c",
        default="config.yaml",
        help="配置文件路径 (默认: config.yaml)",
    )
    parser.add_argument(
        "--stage",
        "-s",
        default="",
        help="仅运行指定阶段（如 extract, translate, apply 等）",
    )
    parser.add_argument(
        "--detect-crypto",
        action="store_true",
        help="仅检测加密参数并输出结果，不执行完整流水线",
    )
    parser.add_argument(
        "--sample",
        default="",
        help="指定用于加密参数检测的 .ws2 样本文件路径（配合 --detect-crypto 使用）",
    )
    args = parser.parse_args()

    # 加载配置
    try:
        config = load_config(args.config)
    except Exception as e:
        print(f"[错误] 加载配置文件失败: {e}", file=sys.stderr)
        sys.exit(1)

    # 设置日志
    log_cfg = config.section("logging")
    setup_logging(
        level=log_cfg.get("level", "INFO"),
        fmt=log_cfg.get("format"),
        log_file=log_cfg.get("log_file") or None,
    )

    # 检查 API 密钥
    api_key = config.get("translation.api.api_key", "")
    if not api_key:
        env_key = os.environ.get("LLM_API_KEY", "")
        if env_key:
            # 将环境变量值注入配置（仅内存中）
            config.raw()["translation"]["api"]["api_key"] = env_key
        else:
            print(
                "[警告] 未检测到 API 密钥。请在 config.yaml 中设置 translation.api.api_key，"
                "或通过环境变量 LLM_API_KEY 传入。",
                file=sys.stderr,
            )

    # 若指定了 --detect-crypto，仅执行加密参数检测
    if args.detect_crypto:
        from src.crypto_detector import CryptoDetector

        sample_path = args.sample
        if not sample_path:
            # 尝试从 work_dir/scripts 找一个 .ws2
            script_dir = os.path.join(config.get("paths.work_dir", "./work"), config.get("paths.script_subdir", "scripts"))
            if os.path.isdir(script_dir):
                for f in sorted(os.listdir(script_dir)):
                    if f.endswith(".ws2"):
                        sample_path = os.path.join(script_dir, f)
                        break
        if not sample_path or not os.path.exists(sample_path):
            print("[错误] 未找到 .ws2 样本文件。请提供 --sample 参数或先执行解包。", file=sys.stderr)
            sys.exit(1)

        crypto_cfg = config.raw().get("engine", {}).get("crypto_detection", {})
        detector = CryptoDetector(crypto_cfg)
        result = detector.detect(sample_path)
        if result:
            print(f"\n检测成功！推荐加密参数：")
            print(f"  decrypt_shift_right: {result['decrypt_shift_right']}")
            print(f"  decrypt_shift_left:  {result['decrypt_shift_left']}")
            print(f"  mask:                {result['mask']}")
            print(f"\n请将其填入 config.yaml 的 engine.encrypt_params 中。")
        else:
            print("[错误] 未能检测到加密参数。", file=sys.stderr)
            sys.exit(1)
        return

    # 若指定了单阶段，覆盖 pipeline stages
    if args.stage:
        config.raw()["pipeline"]["stages"] = [args.stage]
        # 禁用其他阶段
        for stage in config.raw()["pipeline"].get("stage_options", {}):
            config.raw()["pipeline"]["stage_options"][stage]["enabled"] = stage == args.stage

    # 执行流水线
    pipeline = Pipeline(config)
    try:
        pipeline.run()
    except KeyboardInterrupt:
        print("\n[信息] 用户中断", file=sys.stderr)
        sys.exit(130)
    except Exception as e:
        print(f"[错误] 流水线执行失败: {e}", file=sys.stderr)
        import traceback

        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
