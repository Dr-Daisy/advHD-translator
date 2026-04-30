<?php
require_once __DIR__ . '/class_loader.php';

$file = '/workspace/han_work/rio_unpack/psz0010.ws2.src';
$fileContent = file_get_contents($file);
$lines = explode("\n", $fileContent);

echo "Total lines: " . count($lines) . "\n";

$reader = new Ws2\Reader();
$opcodesList = new Ws2\OpcodesList();
$opcodesList->loadList();

$isComment = false;
$messageId = 0;
$lineNum = 0;

while (($line = array_shift($lines)) || $line !== null) {
    $lineNum++;
    try {
        if (trim($line) === '' || $line[0] === '#') {
            continue;
        }
        if ($line === '/*') {
            $isComment = true;
            continue;
        }
        if ($line === '*/') {
            $isComment = false;
            continue;
        }
        if ($isComment) {
            continue;
        }
        if ($line[0] === '@') {
            continue;
        }
        if ($line === 'ZeroOffset') {
            $opcode = new \Ws2\ZeroOpcode($reader, 1.9, 0);
            $opcode->preCompile('', $lines, $messageId);
            continue;
        }
        $lineData = explode(' ', $line, 2);
        $function = $lineData[0];
        $params = $lineData[1] ?? '';
        
        if (!$opcodesList->hasFunction($function)) {
            echo "ERROR at line $lineNum: $line\n";
            echo "  Function: [$function]\n";
            echo "  Next 5 lines:\n";
            for ($i = 0; $i < 5 && $i < count($lines); $i++) {
                echo "    " . $lines[$i] . "\n";
            }
            break;
        }
        
        $className = $opcodesList->getByFunctions($function);
        $class = 'Ws2\\Opcodes\\' . $className;
        $opcode = new $class($reader, 1.9, 0);
        
        if ($function === 'DisplayMessage' || $function === 'DisplayMessage2D') {
            echo "Before $function: remaining=" . count($lines) . ", next=" . $lines[0] . "\n";
            $opcode->preCompile($params, $lines, $messageId);
            echo "After $function: remaining=" . count($lines) . ", next=" . $lines[0] . "\n";
        } else {
            $opcode->preCompile($params, $lines, $messageId);
        }
        
    } catch (Exception $e) {
        echo "EXCEPTION at line $lineNum: " . $e->getMessage() . "\n";
        echo "  Line: $line\n";
        break;
    }
}
