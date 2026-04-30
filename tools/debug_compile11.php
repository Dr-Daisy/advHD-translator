<?php
require_once __DIR__ . '/class_loader.php';

$file = '/workspace/han_work/rio_unpack/psz0010.ws2.src';
$fileContent = file_get_contents($file);
$lines = explode("\n", $fileContent);

echo "Total lines: " . count($lines) . "\n";
echo "Line 121: " . var_export($lines[121], true) . "\n";
echo "Line 122: " . var_export($lines[122], true) . "\n";
echo "Line 123: " . var_export($lines[123], true) . "\n";
echo "Line 124: " . var_export($lines[124], true) . "\n";
echo "Line 125: " . var_export($lines[125], true) . "\n";
echo "Line 126: " . var_export($lines[126], true) . "\n";

$reader = new Ws2\Reader();
$opcodesList = new Ws2\OpcodesList();
$opcodesList->loadList();

$compiler = new Ws2\Compiler($reader, $opcodesList, $lines);

try {
    $compiler->run('/tmp/test.cmp', 1.9, 0);
    echo "OK\n";
} catch (Exception $e) {
    echo "Error: " . $e->getMessage() . "\n";
}
