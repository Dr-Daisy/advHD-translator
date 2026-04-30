<?php
require_once __DIR__ . '/class_loader.php';

$file = '/workspace/han_work/rio_unpack/psz0010.ws2.src';
$fileContent = file_get_contents($file);
$lines = explode("\n", $fileContent);

echo "Total lines: " . count($lines) . "\n";

// Find DisplayMessage (1, char, 0
for ($i = 0; $i < count($lines); $i++) {
    if (strpos($lines[$i], 'DisplayMessage (1, char, 0') !== false) {
        echo "Found at line $i (0-based)\n";
        echo "Line $i bytes: " . bin2hex($lines[$i]) . "\n";
        echo "Line " . ($i+1) . " bytes: " . bin2hex($lines[$i+1]) . "\n";
        echo "Line " . ($i+2) . " bytes: " . bin2hex($lines[$i+2]) . "\n";
        break;
    }
}
