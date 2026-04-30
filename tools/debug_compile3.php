<?php
require_once __DIR__ . '/class_loader.php';

$folder = '/workspace/han_work/rio_unpack/';
$files = glob($folder . DIRECTORY_SEPARATOR . '*.ws2.src');
$version = 1.9;
$updateMode = 0;

foreach ($files as $file) {
    if (strpos($file, 'psz0010') === false) continue;
    echo "File $file\n";
    $fileName = explode(DIRECTORY_SEPARATOR, $file);
    $fileNameNoWs = str_replace('.ws2.src', '', end($fileName));
    global $fileNameNoWs;
    $fileContent = file_get_contents($file);
    $lines = explode("\n", $fileContent);
    
    $reader = new Ws2\Reader();
    $opcodesList = new Ws2\OpcodesList();
    $compiler = new Ws2\Compiler($reader, $opcodesList, $lines);
    
    try {
        $compiler->run($file . '.cmp', $version, $updateMode);
        echo "OK\n";
    } catch (Exception $e) {
        echo "Error: " . $e->getMessage() . "\n";
    }
}
