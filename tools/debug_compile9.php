<?php
$file = '/workspace/han_work/rio_unpack/psz0010.ws2.src';
$fileContent = file_get_contents($file);
$lines = explode("\n", $fileContent);

for ($i = 120; $i <= 130; $i++) {
    echo "Line $i (len=" . strlen($lines[$i]) . "): " . var_export($lines[$i], true) . "\n";
}
