param(
    [Parameter(Mandatory = $true)]
    [string]$Target
)

$targetPath = (Resolve-Path -LiteralPath $Target).Path
$snippetPath = Join-Path $PSScriptRoot "connect.aitogy.com.conf"
$content = [IO.File]::ReadAllText($targetPath, [Text.Encoding]::UTF8)

if ($content -match "server_name\s+connect\.aitogy\.com") {
    Write-Output "connect.aitogy.com is already configured"
    exit 0
}

$newline = if ($content.Contains("`r`n")) { "`r`n" } else { "`n" }
$marker = "    # =====================================================================" + $newline + "    # DEFAULT SERVER"
if (-not $content.Contains($marker)) {
    throw "DEFAULT SERVER marker not found in $targetPath"
}

$block = [IO.File]::ReadAllText($snippetPath, [Text.Encoding]::UTF8).Trim()
$backupPath = $targetPath + ".backup-" + (Get-Date -Format "yyyyMMdd-HHmmss")
Copy-Item -LiteralPath $targetPath -Destination $backupPath

$updated = $content.Replace($marker, $block + $newline + $newline + $marker)
[IO.File]::WriteAllText($targetPath, $updated, [Text.UTF8Encoding]::new($false))
Write-Output "Updated: $targetPath"
Write-Output "Backup:  $backupPath"
