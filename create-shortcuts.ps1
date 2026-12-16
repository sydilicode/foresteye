# Creates double-click shortcuts for ZhiLinJingWei (root + desktop).
# Re-run this once after renaming the project folder so shortcuts point to the new path.
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$target = Join-Path $root "启动智林经纬.cmd"
$icon = Join-Path $root "程序图标.ico"

$shell = New-Object -ComObject WScript.Shell

$locations = @((Join-Path $root "智林经纬.lnk"))
$desktop = [Environment]::GetFolderPath("Desktop")
if ($desktop) { $locations += (Join-Path $desktop "智林经纬.lnk") }

foreach ($lnkPath in $locations) {
    $lnk = $shell.CreateShortcut($lnkPath)
    $lnk.TargetPath = $target
    $lnk.WorkingDirectory = $root
    $lnk.IconLocation = "$icon,0"
    $lnk.Description = "启动智林经纬"
    $lnk.WindowStyle = 7
    $lnk.Save()
    Write-Host "Created: $lnkPath"
}
