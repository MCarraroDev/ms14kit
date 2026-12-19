# Run with 32-bit PowerShell (Jet 4.0 OLEDB is 32-bit only).
# Reads MSCOMP_S.PRD read-only and dumps symbol BLOBs + name mapping.
param([string]$Out = "$PSScriptRoot\raw", [string]$Password)
$f = "C:\ProgramData\National Instruments\Circuit Design Suite\14.3\database\MSCOMP_S.PRD"
New-Item -ItemType Directory -Force "$Out\sym" | Out-Null
$c = New-Object System.Data.OleDb.OleDbConnection("Provider=Microsoft.Jet.OLEDB.4.0;Data Source=$f;Mode=Read;Jet OLEDB:Database Password=$Password")
$c.Open()

function Export-Table($sql, $path) {
  $da = New-Object System.Data.OleDb.OleDbDataAdapter($sql, $c)
  $t = New-Object System.Data.DataTable
  [void]$da.Fill($t)
  $t | Select-Object * -ExcludeProperty RowError, RowState, Table, ItemArray, HasErrors | Export-Csv $path -NoTypeInformation -Encoding UTF8
  "$path : $($t.Rows.Count) rows"
}

Export-Table "SELECT * FROM SYS_COMPONENT" "$Out\components.csv"
Export-Table "SELECT * FROM SYS_MAPPING_COMP_SYMBOL" "$Out\comp_symbol.csv"

$cmd = $c.CreateCommand()
$cmd.CommandText = "SELECT * FROM SYS_SYMBOL_PICTURE"  # Size is a Jet reserved word
$r = $cmd.ExecuteReader()
$idx = New-Object System.Collections.Generic.List[string]
$idx.Add("file,Symbol_ID,Pin_Number,Layer_Number,Size,BlobLen")
$n = 0
while ($r.Read()) {
  $sid = $r["Symbol_ID"]; $pin = $r["Pin_Number"]; $lay = $r["Layer_Number"]; $size = $r["Size"]
  $blob = if ($r["Image"] -is [DBNull]) { [byte[]]@() } else { [byte[]]$r["Image"] }
  $name = "sym_{0}_{1}_{2}.bin" -f $sid, $pin, $lay
  [IO.File]::WriteAllBytes("$Out\sym\$name", $blob)
  $idx.Add("$name,$sid,$pin,$lay,$size,$($blob.Length)")
  $n++
}
$r.Close(); $c.Close()
$idx | Set-Content "$Out\symbols_index.csv" -Encoding UTF8
"symbols: $n"
