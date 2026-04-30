<?php
require_once __DIR__ . '/class_loader.php';

$file = '/workspace/han_work/rio_unpack/psz0010.ws2.src';
$fileContent = file_get_contents($file);
$lines = explode("\n", $fileContent);

echo "Total lines: " . count($lines) . "\n";

// Find DisplayMessage (0, char, 0
for ($i = 0; $i < count($lines); $i++) {
    if (strpos($lines[$i], 'DisplayMessage (0, char, 0') !== false) {
        echo "Found at line $i (0-based): " . var_export($lines[$i], true) . "\n";
        echo "Next line ($i+1): " . var_export($lines[$i+1], true) . "\n";
        echo "Next line ($i+2): " . var_export($lines[$i+2], true) . "\n";
        break;
    }
}

// Test readMessage logic
$scriptLines = array_slice($lines, $i+1);
$message = '';
$textLine = array_shift($scriptLines);
echo "First textLine: " . var_export($textLine, true) . "\n";
$count = 0;
while($textLine !== ');') {
    $message .= $textLine;
    $textLine = array_shift($scriptLines);
    $count++;
    if ($count > 10) {
        echo "Loop exceeded 10 iterations, breaking\n";
        break;
    }
}
echo "Final textLine: " . var_export($textLine, true) . "\n";
echo "Message: " . var_export($message, true) . "\n";
echo "Remaining scriptLines[0]: " . var_export($scriptLines[0] ?? null, true) . "\n";
