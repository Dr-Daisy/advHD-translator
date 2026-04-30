<?php
require_once __DIR__ . '/class_loader.php';

// Monkey-patch AbstractMessage to add logging
class DebugAbstractMessage extends Ws2\Opcodes\AbstractMessage {
    protected function readMessage(array &$scriptLines = []): string
    {
        $message = '';
        $textLine = array_shift($scriptLines);
        echo "readMessage first: " . var_export($textLine, true) . "\n";
        $count = 0;
        while($textLine !== ');') {
            $message .= $textLine;
            $textLine = array_shift($scriptLines);
            $count++;
            echo "readMessage shifted ($count): " . var_export($textLine, true) . "\n";
            if ($count > 10) {
                echo "readMessage loop exceeded\n";
                break;
            }
        }
        echo "readMessage returned, message len=" . strlen($message) . "\n";
        return $message;
    }
}

// Replace parent class for DisplayMessage
class_alias('DebugAbstractMessage', 'Ws2\Opcodes\AbstractMessage');

$file = '/workspace/han_work/rio_unpack/psz0010.ws2.src';
$fileContent = file_get_contents($file);
$lines = explode("\n", $fileContent);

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
