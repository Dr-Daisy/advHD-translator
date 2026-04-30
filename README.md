# AdvHD Translator

**WillPlus AdvHD 引擎视觉小说脚本翻译工具**

**A visual novel script translation toolkit for the WillPlus AdvHD engine.**

---

## 摘要 / Abstract

本项目是一个面向 WillPlus AdvHD 引擎（v1.0 / 1.06 / 1.4 / 1.9）的完整脚本翻译流水线工具。它实现了从 `.arc` 资源包解包、`.ws2` 脚本解密与反编译、待翻译文本提取、大语言模型（LLM）批量翻译、翻译结果回写、脚本重新编译与加密、到最后打包回 `.arc` 的全流程自动化。所有配置均通过单一 YAML 文件管理，支持自由切换翻译 API（DeepSeek / OpenAI / Claude / Gemini / 本地模型）、调整引擎参数、扩展字符回退映射表，以及控制流水线的任意阶段。

This project is a complete script translation pipeline for the WillPlus AdvHD engine (v1.0 / 1.06 / 1.4 / v1.9). It automates the full workflow from `.arc` unpacking, `.ws2` decryption and decompilation, translatable text extraction, LLM batch translation, translation application, script recompilation and encryption, to final `.arc` repacking. All settings are managed through a single YAML file, allowing users to freely switch translation APIs (DeepSeek / OpenAI / Claude / Gemini / local), adjust engine parameters, extend character fallback maps, and control any pipeline stage.

---

## 功能特性

- **全流程自动化**：解包 → 反编译 → 提取 → 翻译 → 应用 → 编译 → 打包，一键完成
- **多后端翻译支持**：DeepSeek、OpenAI、Azure OpenAI、Anthropic Claude、Google Gemini、本地模型（兼容 OpenAI 接口）
- **批量翻译与并发控制**：支持单条或批量翻译，可配置并发数、重试策略、超时时间
- **翻译缓存机制**：基于原文哈希的内存+磁盘双级缓存，避免重复调用 API，显著降低翻译成本
- **SJIS 兼容处理**：集成 OpenCC 简繁转换与手动字符回退映射，解决日文 Shift-JIS 编码对中文字符支持不全的问题
- **高度可配置化**：所有路径、API 参数、引擎版本、加密算法、过滤规则、提示词模板均可在 YAML 中调整
- **阶段化执行**：支持单独运行任意阶段（如仅提取、仅翻译、仅应用），便于迭代调试
- **纯 Python .arc 解包/打包**：不依赖外部工具处理资源包格式

## 项目结构

```
advHD-translator/
├── config.yaml              # 主配置文件（用户自定义）
├── main.py                  # 命令行入口
├── requirements.txt         # Python 依赖
├── README.md                # 本文件
├── src/                     # Python 源码
│   ├── arc_handler.py       # .arc 解包与打包
│   ├── ws2_crypto.py        # .ws2 加密/解密
│   ├── text_extractor.py    # 从 .src 提取待翻译文本
│   ├── text_applier.py      # 将翻译写回 .src
│   ├── character_mapper.py  # OpenCC + SJIS 字符回退映射
│   ├── translator.py        # LLM API 多后端封装
│   ├── translation_cache.py # 翻译缓存管理
│   ├── pipeline.py          # 主流程编排
│   ├── config_loader.py     # YAML 配置加载
│   └── utils.py             # 通用工具函数
└── tools/                   # PHP 反编译/编译工具（MIT 协议）
    ├── ws2_decompile.php
    ├── ws2_compile.php
    ├── arc_pack.php
    └── ...
```

## 环境要求

- Python 3.9 或更高版本
- PHP 7.4 或更高版本（用于 `.ws2` 反编译与编译）
- 安装了 `php-cli` 并能通过命令行调用 `php`

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 准备游戏资源

将原始游戏的 `.arc` 资源文件（如 `Rio.arc` 或 `Script.arc`）复制到 `original/` 目录：

```bash
mkdir -p original
cp /path/to/game/Rio.arc original/
```

### 3. 配置翻译 API

编辑 `config.yaml`，在最开头的 `translation.api` 段填写你的 API 信息。强烈建议**不直接写入密钥**，而是通过环境变量传入：

```bash
export LLM_API_KEY="your-api-key-here"
```

`base_url` 留空时自动使用各服务商的官方地址；若使用代理或本地模型（Ollama / vLLM），请在此处填写自定义地址。

### 4.（可选）自动检测加密参数

如果你不确定游戏使用的是哪种加密参数，可以先执行一次检测：

```bash
# 检测单个样本文件
python main.py --detect-crypto --sample work/scripts/sa0010.ws2

# 或在解包后自动从脚本目录中查找样本
python main.py --detect-crypto
```

检测完成后，程序会输出推荐的 `engine.encrypt_params`，将其填入 `config.yaml` 即可。

### 5. 运行完整流水线

```bash
python main.py
```

翻译后的资源包将输出到 `output/Rio.arc`。

### 6. 单独运行某一阶段

```bash
# 仅提取文本
python main.py --stage extract

# 仅翻译（基于已提取的文本）
python main.py --stage translate

# 仅将翻译写回脚本
python main.py --stage apply
```

## 配置详解

`config.yaml` 是项目的核心，所有可调整项均集中于此。以下是各区块的说明。

### engine 引擎配置

| 配置项 | 说明 | 常见值 |
|--------|------|--------|
| `version` | AdvHD 引擎版本 | `"1.9"`, `"1.4"`, `"1.06"`, `"1.0"` |
| `encoding` | 脚本文本编码 | `"cp932"`（大多数游戏） |
| `encrypt` | 脚本是否加密 | `true` / `false` |
| `encrypt_algorithm` | 加密算法 | `"byte_rotate"` / `"none"` |
| `encrypt_params` | 算法参数（右移、左移、掩码） | 根据游戏调整 |
| `specific_offsets` | 特定文件的字节偏移 | `title.ws2: 1` |
| `ignore_files` | 反编译时忽略的文件列表 | `[]` |

### paths 路径配置

| 配置项 | 说明 |
|--------|------|
| `work_dir` | 工作目录，存放所有中间文件 |
| `arc_input` | 原始 `.arc` 输入路径 |
| `arc_output` | 翻译后 `.arc` 输出路径 |
| `script_subdir` | 脚本解压后的子目录名 |
| `translation_file` | 翻译结果 JSON 路径 |
| `cache_file` | 翻译缓存路径 |
| `backup_original` | 是否备份原始 ARC |

### translation.api API 配置

| 配置项 | 说明 |
|--------|------|
| `provider` | 服务商：`deepseek`, `openai`, `azure_openai`, `anthropic`, `google`, `local` |
| `base_url` | 自定义 API 地址（代理或本地模型） |
| `model` | 模型名称，如 `deepseek-chat`, `gpt-4o`, `claude-3-sonnet` |
| `api_key` | API 密钥。**建议留空，使用环境变量 `LLM_API_KEY`** |
| `timeout` | 单次请求超时（秒） |
| `max_retries` | 失败重试次数 |
| `concurrency` | 并发请求数 |
| `retry_delay` | 重试间隔（秒） |

### translation.prompt 提示词配置

| 配置项 | 说明 |
|--------|------|
| `system_prompt` | 系统提示词，定义翻译风格与约束 |
| `user_prompt_template` | 用户提示模板，支持 `{text}`、`{source_lang}`、`{target_lang}` 占位符 |
| `source_lang` | 源语言（用于日志与缓存键） |
| `target_lang` | 目标语言 |

**占位符自动替换**：`system_prompt` 和 `user_prompt_template` 中可使用 `{source_lang}`、`{source_language}`、`{target_lang}`、`{target_language}` 占位符，工具加载配置时会自动将其替换为 `source_lang` / `target_lang` 的实际值。这意味着你只需要修改 `source_lang` 和 `target_lang`，提示词就会自动适配新的语言对，无需手动重写整段 prompt。

例如，将 `source_lang` 改为 `"English"`、`target_lang` 改为 `"French"`，以下模板：

```
请将以下{source_lang}翻译成{target_lang}：\n\n{text}
```

会自动展开为：

```
请将以下English翻译成French：\n\n{text}
```

### translation.generation 生成参数

| 配置项 | 说明 |
|--------|------|
| `temperature` | 温度，越低越稳定 |
| `max_tokens` | 最大输出 token 数 |
| `top_p` | 核采样参数 |

### translation.batch 批处理配置

| 配置项 | 说明 |
|--------|------|
| `enabled` | 是否启用批量翻译 |
| `batch_size` | 每批发送的条目数 |
| `separator` | 条目分隔符 |
| `add_index_prefix` | 是否为每行添加 `[1]`, `[2]` 编号前缀 |

### translation.filters 过滤配置

| 配置项 | 说明 |
|--------|------|
| `skip_patterns` | 正则列表，匹配则跳过不翻译 |
| `control_codes_only` | 纯控制代码文本，跳过 |
| `min_length` | 文本最小长度，小于则跳过 |

### post_process 后处理配置

| 配置项 | 说明 |
|--------|------|
| `opencc.enabled` | 是否启用 OpenCC 简繁转换 |
| `opencc.config` | 转换方向：`s2t`, `t2s`, `s2tw`, `tw2s` 等 |
| `sjis_fallback.enabled` | 是否启用 SJIS 编码回退映射 |
| `sjis_fallback.char_map` | 字符映射表（键为不支持字符，值为替代字符） |
| `control_codes` | 控制代码列表，应用翻译时保留原样 |
| `line_ending.preserve_original` | 是否保留原始文件换行风格 |

### pipeline 流水线配置

| 配置项 | 说明 |
|--------|------|
| `stages` | 要执行的阶段列表 |
| `stage_options.{stage}.enabled` | 单个阶段开关 |
| `stage_options.{stage}.force` | 是否强制重新执行（覆盖已有输出） |
| `stage_options.{stage}.skip_if_exists` | 若输出已存在是否跳过 |

## 工作流程说明

### 阶段 1：解包（unpack）

读取 `paths.arc_input` 指定的 `.arc` 资源包，按照 WillPlus `.arc` 格式解析头部与数据区，将所有文件释放到 `work_dir/scripts/` 目录。

### 阶段 2：反编译（decompile）

调用 `tools/ws2_decompile.php` 处理所有 `.ws2` 脚本：

1. 若 `engine.encrypt` 为 `true`，先执行字节旋转解密
2. 根据 `engine.version` 解析 opcode，生成人类可读的 `.ws2.src` 文本文件

### 阶段 3：提取（extract）

扫描所有 `.src` 文件，根据 `extraction.opcodes` 配置提取待翻译文本：

- `DisplayMessage` / `DisplayMessage2D`：对话正文
- `ShowChoice`：分支选项
- `SetDisplayName`：角色显示名

同时应用 `translation.filters` 中的跳过规则。

### 阶段 4：翻译（translate）

1. 加载翻译缓存，优先命中缓存条目
2. 按 `translation.batch` 配置分批发送给 LLM API
3. 支持并发、重试、失败降级（批量失败则逐条重试）
4. 翻译结果保存到 `paths.translation_file`
5. 更新缓存文件

### 阶段 5：应用（apply）

读取翻译 JSON，将 `translated` 字段写回对应的 `.src` 文件位置：

1. 先经过 `character_mapper` 进行 OpenCC 转换与 SJIS 回退映射
2. 使用 `engine.encoding` 编码后写入
3. 保留原始行尾换行风格
4. 自动验证是否还有日文假名残留

### 阶段 6：编译（compile）

调用 `tools/ws2_compile.php`：

1. 将 `.src` 编译为二进制 `.ws2.cmp`
2. 执行字节旋转加密，输出 `.ws2u`
3. 将 `.ws2u` 重命名为 `.ws2`，替换原始脚本
4. 清理中间文件（`.src`, `.cmp`, `.err`）

### 阶段 7：打包（pack）

将 `work_dir/scripts/` 目录内所有文件按 `.arc` 格式重新打包，输出到 `paths.arc_output`。

## 常见问题

### Q1：编译时提示 "Function xxx is not found"

这通常是因为 `.src` 文件结构被破坏，导致某行文本泄露到了 `DisplayMessage` 块之外。请检查：

1. `apply` 阶段是否正确识别了 opcode header 位置
2. 翻译文本中是否包含未转义的实际换行符（应使用 `\n` 字面量）
3. `text_extractor.py` 中的正则是否与当前 `.src` 格式匹配

### Q2：游戏中出现问号 `?` 或方块

说明翻译后的字符无法被引擎的字体渲染。解决方案：

1. 在 `post_process.sjis_fallback.char_map` 中为该字符添加映射，替换为字形相近的可用字符
2. 若目标引擎支持 UTF-8 或 GBK，可修改 `engine.encoding`
3. 考虑使用外挂字体补丁（本项目不涉及运行时字体修改）

### Q3：翻译结果中控制代码（如 `%K%P`）丢失

检查 `translation.prompt.system_prompt` 是否明确要求保留控制代码。若模型仍遗漏，可在 `post_process.control_codes` 中列出所有代码，程序会在应用阶段尝试保留（但最佳方案是在提示词中约束）。

### Q4：只想翻译部分文件

目前可通过 `engine.ignore_files` 排除不需要处理的脚本。若需更精细的文件过滤，建议手动将不需要翻译的文件从 `work_dir/scripts/` 中移出，完成后再放回原位。

### Q5：如何更换为本地模型（如 Ollama / vLLM）

1. 将 `translation.api.provider` 设为 `local`
2. 将 `translation.api.base_url` 设为本地服务地址，如 `http://localhost:11434/v1`
3. 将 `translation.api.model` 设为模型名，如 `qwen2.5:14b`
4. 确保本地服务兼容 OpenAI API 格式

## 技术细节

### .ws2 加密算法与自动检测

AdvHD 引擎 v1.9 采用的 byte rotation cipher：

- **解密**：`left = (byte << 6) & 255; result = (byte >> 2) | left`
- **加密**：`left = (byte << 2) & 255; result = (byte >> 6) | left`

不同游戏或引擎变种可能使用不同的移位参数。本项目提供两种检测方式：

**1. 本地启发式检测（默认）**

工具会尝试所有 7 种可能的 `shift_right`（1~7），对每种组合解密文件头部并评分：
- 首字节是否为已知的 opcode（如 `0x04` RunFile）
- 后续字节是否包含高比例的可打印 ASCII（脚本文件名）
- 是否出现大量连续 `0x00` / `0xFF`（加密数据的典型特征）

置信分超过 `engine.crypto_detection.confidence_threshold`（默认 70）时直接采用。

**2. LLM 辅助检测**

将 `engine.crypto_detection.method` 设为 `llm`，当本地置信分不足时，工具会自动将前 3 名候选的十六进制预览和文本预览发送给配置的 LLM API，由模型判断哪组参数产生了最合理的二进制结构。此功能复用你在 `translation.api` 中已配置的 API 密钥和地址，无需额外设置。

检测参数最终存储于 `engine.encrypt_params`。用户也可手动填写以跳过自动检测。

### .arc 文件格式

小端序结构：

```
[4 bytes] 文件总数
[4 bytes] 文件名块大小
[文件名块]
  [4 bytes] 文件大小
  [4 bytes] 偏移量（相对于数据区起点）
  [UTF-16LE] 文件名 + 2 字节空字符
[数据区] 所有文件内容依次排列
```

### 字符编码与映射

AdvHD 引擎原生使用 Shift-JIS（`cp932`）编码。该编码对部分中文字符（尤其是简体字、特殊符号）支持不完整。本工具采用三级回退策略：

1. **OpenCC 转换**：按用户配置进行简繁转换，使文本优先使用繁体中文（在 cp932 中覆盖率更高）
2. **手动映射表**：`post_process.sjis_fallback.char_map` 提供精确到字符的替代规则
3. **编码验证**：写入前检测是否可被目标编码编码，不可编码的字符保留原样并记录日志，方便用户补充映射

## 许可协议

本项目中的 Python 代码采用 MIT 协议发布。

项目中包含的 PHP 工具（`tools/` 目录）来自第三方开源项目，遵循其原始 MIT 协议。

## 贡献与反馈

欢迎提交 Issue 和 Pull Request。若遇到特定游戏引擎变种的兼容性问题，请提供：

1. 引擎版本号
2. `.ws2` 文件样本（可仅提供前 256 字节）
3. 错误日志与配置文件（注意脱敏 API 密钥）
