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

foreach ($lines as $line) {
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
            continue;
        }
        $lineData = explode(' ', $line, 2);
        $function = $lineData[0];
        $params = $lineData[1] ?? '';
        
        if (!$opcodesList->hasFunction($function)) {
            echo "Line $lineNum: Function not found: $function\n";
            echo "  Line content: " . substr($line, 0, 100) . "\n";
            break;
        }
        
        $className = $opcodesList->getByFunctions($function);
        $class = 'Ws2\\Opcodes\\' . $className;
        $opcode = new $class($reader, 1.9, 0);
        
        // Simulate readMessage for DisplayMessage-like classes
        if (method_exists($opcode, 'preCompile')) {
            $remainingLines = array_slice($lines, $lineNum);
            $opcode->preCompile($params, $remainingLines, $messageId);
        }
        
    } catch (Exception $e) {
        echo "Line $lineNum error: " . $e->getMessage() . "\n";
        echo "  Line: " . substr($line, 0, 100) . "\n";
        break;
    }
}
