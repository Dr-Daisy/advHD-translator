<?php
require_once __DIR__ . '/class_loader.php';

echo "Condition class exists: " . (class_exists('Ws2\\Opcodes\\Condition') ? 'yes' : 'no') . "\n";

$reader = new Ws2\Reader();
$opcodesList = new Ws2\OpcodesList();
$opcodesList->loadList();

try {
    echo "Get Condition: " . $opcodesList->getByFunctions('Condition') . "\n";
} catch (Exception $e) {
    echo "Error: " . $e->getMessage() . "\n";
}
