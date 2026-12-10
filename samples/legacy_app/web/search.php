<?php
$name = $_GET["name"];
$result = mysql_query("SELECT * FROM customers WHERE name = '" . $name . "'");
echo "Results for " . $_GET["name"];
?>
