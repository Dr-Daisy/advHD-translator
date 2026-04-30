<?php
$file = '/workspace/han_work/rio_unpack/psz0010.ws2.src';
$fileContent = file_get_contents($file);
$lines = explode("\n", $fileContent);

$idx = 122; // PHP index of DisplayMessage (0, char, 0
for ($i = $idx; $i <= $idx + 5; $i++) {
    echo "PHP Index $i: len=" . strlen($lines[$i]) . " content=" . var_export($lines[$i], true) . "\n";
}

// Simulate what readMessage sees
$scriptLines = array_slice($lines, $idx + 1);
echo "scriptLines[0]: " . var_export($scriptLines[0], true) . "\n";
echo "scriptLines[1]: " . var_export($scriptLines[1], true) . "\n";
echo "scriptLines[2]: " . var_export($scriptLines[2], true) . "\n";

$message = '';
$textLine = array_shift($scriptLines);
$count = 0;
while($textLine !== ');') {
    $message .= $textLine;
    $textLine = array_shift($scriptLines);
    $count++;
    echo "shift #$count: " . var_export($textLine, true) . "\n";
}
echo "message len=" . strlen($message) . "\n";
