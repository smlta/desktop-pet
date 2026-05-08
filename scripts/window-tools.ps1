param(
  [Parameter(Mandatory = $true)]
  [ValidateSet("get-browser", "nudge-browser", "tug-browser", "push-browser")]
  [string]$Action,

  [int64]$Handle = 0,
  [int]$Dx = 0,
  [int]$Dy = 0,
  [int]$Distance = 90,
  [int]$Steps = 24
)

$signature = @"
using System;
using System.Runtime.InteropServices;
using System.Text;

public static class Win32PetTools
{
    [StructLayout(LayoutKind.Sequential)]
    public struct RECT
    {
        public int Left;
        public int Top;
        public int Right;
        public int Bottom;
    }

    public delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);

    [DllImport("user32.dll")]
    public static extern bool EnumWindows(EnumWindowsProc lpEnumFunc, IntPtr lParam);

    [DllImport("user32.dll")]
    public static extern bool IsWindowVisible(IntPtr hWnd);

    [DllImport("user32.dll")]
    public static extern bool GetWindowRect(IntPtr hWnd, out RECT rect);

    [DllImport("user32.dll")]
    public static extern int GetWindowText(IntPtr hWnd, StringBuilder text, int count);

    [DllImport("user32.dll")]
    public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint processId);

    [DllImport("user32.dll")]
    public static extern bool SetWindowPos(IntPtr hWnd, IntPtr hWndInsertAfter, int X, int Y, int cx, int cy, uint uFlags);
}
"@

Add-Type -TypeDefinition $signature -ErrorAction SilentlyContinue

$browserProcesses = @(
  "chrome",
  "msedge",
  "firefox",
  "brave",
  "opera",
  "vivaldi"
)

function Write-Json($Value) {
  $Value | ConvertTo-Json -Compress -Depth 5
}

function Get-WindowInfo([IntPtr]$HWnd) {
  $rect = New-Object Win32PetTools+RECT
  if (-not [Win32PetTools]::GetWindowRect($HWnd, [ref]$rect)) {
    return $null
  }

  $titleBuilder = New-Object System.Text.StringBuilder 512
  [void][Win32PetTools]::GetWindowText($HWnd, $titleBuilder, $titleBuilder.Capacity)

  $pidValue = [uint32]0
  [void][Win32PetTools]::GetWindowThreadProcessId($HWnd, [ref]$pidValue)

  $process = $null
  try {
    $process = Get-Process -Id $pidValue -ErrorAction Stop
  } catch {
    return $null
  }

  $width = $rect.Right - $rect.Left
  $height = $rect.Bottom - $rect.Top
  if ($width -lt 280 -or $height -lt 180) {
    return $null
  }

  [pscustomobject]@{
    handle = $HWnd.ToInt64()
    process = $process.ProcessName
    title = $titleBuilder.ToString()
    left = $rect.Left
    top = $rect.Top
    right = $rect.Right
    bottom = $rect.Bottom
    width = $width
    height = $height
  }
}

function Find-BrowserWindow {
  $matches = New-Object System.Collections.Generic.List[object]
  $callback = [Win32PetTools+EnumWindowsProc]{
    param([IntPtr]$hWnd, [IntPtr]$lParam)

    if (-not [Win32PetTools]::IsWindowVisible($hWnd)) {
      return $true
    }

    $info = Get-WindowInfo $hWnd
    if ($null -eq $info) {
      return $true
    }

    if ($browserProcesses -contains $info.process.ToLowerInvariant()) {
      $matches.Add($info)
    }

    return $true
  }

  [void][Win32PetTools]::EnumWindows($callback, [IntPtr]::Zero)
  return $matches | Sort-Object -Property width, height -Descending | Select-Object -First 1
}

function Move-WindowBy([IntPtr]$HWnd, [int]$OffsetX, [int]$OffsetY) {
  $info = Get-WindowInfo $HWnd
  if ($null -eq $info) {
    return $false
  }

  $flags = 0x0001 -bor 0x0004 -bor 0x0010
  return [Win32PetTools]::SetWindowPos($HWnd, [IntPtr]::Zero, $info.left + $OffsetX, $info.top + $OffsetY, 0, 0, $flags)
}

if ($Action -eq "get-browser") {
  $window = Find-BrowserWindow
  if ($null -eq $window) {
    Write-Json ([pscustomobject]@{ ok = $false; error = "No supported browser window found." })
    exit 0
  }

  Write-Json ([pscustomobject]@{ ok = $true; window = $window })
  exit 0
}

if ($Handle -eq 0) {
  Write-Json ([pscustomobject]@{ ok = $false; error = "Missing window handle." })
  exit 0
}

$target = [IntPtr]::new($Handle)

if ($Action -eq "nudge-browser") {
  $ok = Move-WindowBy $target $Dx $Dy
  Write-Json ([pscustomobject]@{ ok = $ok })
  exit 0
}

if ($Action -eq "tug-browser") {
  $steps = @(18, 18, 14, 10, 6, -14, -18, -16, -10, -6)
  foreach ($step in $steps) {
    [void](Move-WindowBy $target ([Math]::Round($Distance * $step / 100)) 0)
    Start-Sleep -Milliseconds 42
  }
  Write-Json ([pscustomobject]@{ ok = $true })
  exit 0
}

if ($Action -eq "push-browser") {
  $stepCount = [Math]::Max(8, $Steps)
  $remaining = $Distance
  for ($i = 0; $i -lt $stepCount; $i++) {
    $move = [Math]::Round($remaining / ($stepCount - $i))
    [void](Move-WindowBy $target $move 0)
    $remaining -= $move
    Start-Sleep -Milliseconds 42
  }
  Write-Json ([pscustomobject]@{ ok = $true })
  exit 0
}
