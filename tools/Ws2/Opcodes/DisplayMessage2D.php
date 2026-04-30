<?php
namespace Ws2\Opcodes;

use Exception;
use Ws2\FilesValidator;

/**
 * Opcode 2D - Alternative text display message
 * Has multiple variants depending on the game version/scene type
 */
class DisplayMessage2D extends AbstractMessage
{
    public const OPCODE = '2D';
    public const FUNC = 'DisplayMessage2D';

    protected string $variant = '';
    protected string $rawPrefix = '';
    protected string $layer = '';
    protected int $flag = 0;
    protected string $hexParams = '';

    public function decompile(\Helper\FastBuffer &$dataSource): self
    {
        $firstByte = $dataSource->current();

        if ($firstByte === 0x62) {
            // Variant 1: bgvmio with extra parameters
            $this->variant = 'bgvmio';
            $this->rawPrefix = $dataSource->readFixedLengthString(8); // "bgvmio\x00\x00"
            $param1 = $this->reader->readFloat($dataSource);
            $param2 = $this->reader->readDWord($dataSource);
            $param3 = $dataSource->readFixedLengthString(5);
            [$this->layer, $layerLen] = $this->reader->readString($dataSource);
            [$message, $messageLen] = $this->reader->readString($dataSource);
            $trailing = $dataSource->readFixedLengthString(1);
            $this->compiledSize = 1 + 8 + 4 + 4 + 5 + $layerLen + $messageLen + 1;
            $this->textExtractor?->setMessage($message);
            $this->hexParams = bin2hex($this->rawPrefix) . '|' . $param1 . '|' . $param2 . '|' . bin2hex($param3);
            $this->content = static::FUNC . " ({$this->hexParams}, {$this->layer}, 0\n{$message}\n);";
        } elseif ($firstByte === 0x00) {
            // Variant 2: standard char message
            $peek = [];
            $peekOffset = $dataSource->offset;
            for ($i = 0; $i < 8; $i++) {
                if ($peekOffset + $i < $dataSource->length) {
                    $peek[] = $dataSource->buffer[$peekOffset + $i];
                }
            }
            if (count($peek) >= 8 && $peek[0] === 0x00 && $peek[1] === 0x00 && $peek[2] === 0x00
                && $peek[3] === 0x63 && $peek[4] === 0x68 && $peek[5] === 0x61 && $peek[6] === 0x72 && $peek[7] === 0x00) {
                $this->variant = 'char';
                $dataSource->readFixedLengthString(3); // \x00\x00\x00
                [$this->layer, $layerLen] = $this->reader->readString($dataSource);
                [$message, $messageLen] = $this->reader->readString($dataSource);
                $trailing = $dataSource->readFixedLengthString(1);
                $this->compiledSize = 1 + 3 + $layerLen + $messageLen + 1;
                $this->textExtractor?->setMessage($message);
                $this->content = static::FUNC . " ({$this->layer}, 0\n{$message}\n);";
            } else {
                $this->variant = 'unknown00';
                $dataSource->readFixedLengthString(3);
                [$message, $messageLen] = $this->reader->readString($dataSource);
                $this->compiledSize = 1 + 3 + $messageLen;
                $this->content = static::FUNC . " (UNKNOWN00, 0\n{$message}\n);";
            }
        } elseif ($firstByte === 0x01) {
            // Variant 3: simple text without layer
            $this->variant = 'simple';
            $this->flag = $dataSource->shift();
            [$message, $messageLen] = $this->reader->readString($dataSource);
            $trailing = $dataSource->readFixedLengthString(1);
            $this->compiledSize = 1 + 1 + $messageLen + 1;
            $this->textExtractor?->setMessage($message);
            $this->content = static::FUNC . " ({$this->flag}, 0\n{$message}\n);";
        } else {
            $this->variant = 'unknown';
            $dataSource->shift();
            [$message, $messageLen] = $this->reader->readString($dataSource);
            $this->compiledSize = 1 + 1 + $messageLen;
            $this->content = static::FUNC . " (UNKNOWN, 0\n{$message}\n);";
        }

        return $this;
    }

    public function preCompile(?string $params = null, ?array &$scriptLines = [], int &$messageIdOverride = 0): self
    {
        $message = $this->readMessage($scriptLines);
        $params = $this->reader->unpackParams($params . ')');

        if ($this->variant === 'bgvmio') {
            $code = $this->reader->convertHexToChar(static::OPCODE) . $this->rawPrefix;
            $parts = explode('|', $params[0]);
            $code .= pack('f', (float)$parts[1]);
            $code .= pack('V', (int)$parts[2]);
            $code .= hex2bin($parts[3]);
            $code .= $this->reader->packString($params[1]);
            $code .= $this->reader->packString($message);
            $code .= "\x00";
        } elseif ($this->variant === 'char') {
            $code = $this->reader->convertHexToChar(static::OPCODE) . "\x00\x00\x00";
            $code .= $this->reader->packString($params[0]);
            $code .= $this->reader->packString($message);
            $code .= "\x00";
        } elseif ($this->variant === 'simple') {
            $code = $this->reader->convertHexToChar(static::OPCODE) . chr($this->flag);
            $code .= $this->reader->packString($message);
            $code .= "\x00";
        } else {
            $code = $this->reader->convertHexToChar(static::OPCODE);
            $code .= $this->reader->packString($message);
        }
        $this->content = $code;
        return $this;
    }

    public function validate(?string $params, array &$dataSource, FilesValidator $filesValidator): ?string
    {
        $textLine = array_shift($dataSource);
        while($textLine !== ');') {
            $textLine = array_shift($dataSource);
        }
        return null;
    }
}
