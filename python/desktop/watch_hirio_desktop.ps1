#Requires -Version 5.1
<#
.SYNOPSIS
  Watchdog for HIRIO desktop GUI (python\desktop\main.py).
  If the app is not running, start start_hirio.bat.

  Skips while a nightly restart is in progress (busy flag, up to 15 min).
  Skips when desktop.paused exists (intentional stop).

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\watch_hirio_desktop.ps1
  powershell -ExecutionPolicy Bypass -File .\watch_hirio_desktop.ps1 -Install
#>
param(
    [switch]$Install
)

$ErrorActionPreference = "Continue"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Repo = Split-Path (Split-Path $ScriptDir -Parent) -Parent
$Bat = Join-Path $Repo "start_hirio.bat"
$LogDir = Join-Path $ScriptDir "logs"
$Log = Join-Path $LogDir "desktop_watchdog.log"
$BusyFlag = Join-Path $LogDir "nightly_restart.busy"
$PauseFlag = Join-Path $ScriptDir "desktop.paused"
$TaskName = "HIRIO_desktop"
$BusyGraceMinutes = 15
$PollSeconds = 20

function Write-WatchLog([string]$Message) {
    $line = "{0} {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Message
    try {
        if (-not (Test-Path $LogDir)) {
            New-Item -ItemType Directory -Path $LogDir -Force | Out-Null
        }
        if ((Test-Path $Log) -and ((Get-Item $Log).Length -gt 512KB)) {
            Remove-Item $Log -Force -ErrorAction SilentlyContinue
        }
        Add-Content -Path $Log -Value $line -Encoding UTF8
    } catch {}
    Write-Host $line
}

function Get-WatchProcesses {
    Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        Where-Object {
            $_.CommandLine -and
            $_.CommandLine -like "*watch_hirio_desktop.ps1*" -and
            $_.CommandLine -notlike "*-Install*"
        }
}

function Get-AppProcesses {
    Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        Where-Object {
            $_.CommandLine -and
            (
                $_.CommandLine -like "*python\desktop\main.py*" -or
                $_.CommandLine -like "*python/desktop/main.py*" -or
                $_.CommandLine -like "*desktop\main.py*" -or
                $_.CommandLine -like "*desktop/main.py*"
            ) -and
            $_.CommandLine -notlike "*watch_hirio_desktop*"
        }
}

function Get-CurrentSessionId {
    try {
        return [int]([System.Diagnostics.Process]::GetCurrentProcess().SessionId)
    } catch {
        return -1
    }
}

function Test-InteractiveGuiSession {
    # Session 0 はサービス用。ここに GUI を出すと RDP/コンソールから見えず
    # 「すでに起動しています」だけが出るゾンビになる。
    $sid = Get-CurrentSessionId
    if ($sid -le 0) {
        return $false
    }
    return $true
}

function Stop-SessionZeroDesktop {
    $killed = 0
    foreach ($proc in @(Get-AppProcesses)) {
        try {
            $p = Get-Process -Id $proc.ProcessId -ErrorAction Stop
            if ([int]$p.SessionId -le 0) {
                Write-WatchLog ("kill session0 desktop pid={0}" -f $proc.ProcessId)
                Stop-Process -Id $proc.ProcessId -Force -ErrorAction SilentlyContinue
                $killed++
            }
        } catch {}
    }
    return $killed
}

function Test-HirioWindowAlive {
    # Qt は MainWindowHandle が 0 のままのことがあるので EnumWindows でタイトルを見る
    $procs = @(Get-AppProcesses)
    if ($procs.Count -eq 0) {
        return $false
    }
    $pids = @($procs | ForEach-Object { [int]$_.ProcessId })
    try {
        if (-not ("HirioWinEnum" -as [type])) {
            Add-Type -TypeDefinition @"
using System;
using System.Text;
using System.Runtime.InteropServices;
public class HirioWinEnum {
  public delegate bool EnumProc(IntPtr hWnd, IntPtr lParam);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc cb, IntPtr l);
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint processId);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr hWnd, StringBuilder s, int n);
  public static bool HasHirioWindow(int[] targets) {
    bool found = false;
    EnumWindows((h, l) => {
      uint processId = 0;
      GetWindowThreadProcessId(h, out processId);
      for (int i = 0; i < targets.Length; i++) {
        if ((int)processId == targets[i]) {
          var sb = new StringBuilder(256);
          GetWindowText(h, sb, 256);
          if (sb.ToString().IndexOf("HIRIO") >= 0) { found = true; return false; }
        }
      }
      return true;
    }, IntPtr.Zero);
    return found;
  }
}
"@
        }
        return [HirioWinEnum]::HasHirioWindow($pids)
    } catch {
        # 判定失敗時はプロセス有無にフォールバック（落とさない）
        return $true
    }
}

function Test-AppRunning {
    $procs = @(Get-AppProcesses)
    if ($procs.Count -eq 0) {
        return $false
    }
    # 起動直後は窓タイトルがまだ無いことがある
    $youngestMin = 99
    foreach ($proc in $procs) {
        try {
            $p = Get-Process -Id $proc.ProcessId -ErrorAction Stop
            $age = ((Get-Date) - $p.StartTime).TotalMinutes
            if ($age -lt $youngestMin) { $youngestMin = $age }
        } catch {}
    }
    if ($youngestMin -lt 2) {
        return $true
    }
    if (Test-HirioWindowAlive) {
        return $true
    }
    # プロセスはあるが HIRIO 窓が無い = ゾンビ。二重起動ガードの原因になるので掃除
    Write-WatchLog ("zombie desktop detected (procs={0}, no HIRIO window) -> kill" -f $procs.Count)
    foreach ($proc in $procs) {
        Stop-Process -Id $proc.ProcessId -Force -ErrorAction SilentlyContinue
    }
    Start-Sleep -Seconds 1
    return $false
}

function Test-NightlyBusy {
    if (-not (Test-Path -LiteralPath $BusyFlag)) {
        return $false
    }
    try {
        $age = (Get-Date) - (Get-Item -LiteralPath $BusyFlag).LastWriteTime
        if ($age.TotalMinutes -lt $BusyGraceMinutes) {
            return $true
        }
        Write-WatchLog ("nightly busy flag stale ({0:N0} min) -> clear" -f $age.TotalMinutes)
        Remove-Item -LiteralPath $BusyFlag -Force -ErrorAction SilentlyContinue
    } catch {
        Remove-Item -LiteralPath $BusyFlag -Force -ErrorAction SilentlyContinue
    }
    return $false
}

function Start-HirioDesktop {
    if (-not (Test-Path -LiteralPath $Bat)) {
        Write-WatchLog "bat missing: $Bat"
        return
    }
    if (-not (Test-InteractiveGuiSession)) {
        Write-WatchLog ("start skipped (no interactive session; sid={0})" -f (Get-CurrentSessionId))
        return
    }
    # 番人二重起動レース対策: 短い starting ロック中は再起動しない
    $startLock = Join-Path $LogDir "desktop_starting.lock"
    if (Test-Path -LiteralPath $startLock) {
        try {
            $age = (Get-Date) - (Get-Item -LiteralPath $startLock).LastWriteTime
            if ($age.TotalSeconds -lt 45) {
                Write-WatchLog ("start skipped (starting.lock age={0:N0}s)" -f $age.TotalSeconds)
                return
            }
        } catch {}
    }
    try {
        if (-not (Test-Path -LiteralPath $LogDir)) {
            New-Item -ItemType Directory -Path $LogDir -Force | Out-Null
        }
        Set-Content -LiteralPath $startLock -Value ("{0} pid={1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $PID) -Encoding UTF8
    } catch {}
    Write-WatchLog "desktop not running -> start_hirio.bat"
    try {
        Start-Process -FilePath $Bat -WorkingDirectory $Repo | Out-Null
    } catch {
        Write-WatchLog "start failed: $($_.Exception.Message)"
    }
}

function Install-WatchTask {
    $script = Join-Path $ScriptDir "watch_hirio_desktop.ps1"
    $ps = Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe"
    $action = New-ScheduledTaskAction `
        -Execute $ps `
        -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$script`"" `
        -WorkingDirectory $ScriptDir
    # AtStartup は Session 0 で動きやすく、見えない HIRIO ゾンビの原因になるため使わない
    $triggerLogon = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
    $triggerRepeat = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) `
        -RepetitionInterval (New-TimeSpan -Minutes 5) `
        -RepetitionDuration (New-TimeSpan -Days 3650)
    $settings = New-ScheduledTaskSettingsSet `
        -AllowStartIfOnBatteries `
        -DontStopIfGoingOnBatteries `
        -DontStopOnIdleEnd `
        -StartWhenAvailable `
        -MultipleInstances IgnoreNew `
        -RestartCount 999 `
        -RestartInterval (New-TimeSpan -Minutes 1) `
        -ExecutionTimeLimit ([TimeSpan]::Zero)
    # GUI needs an interactive desktop session (RDP/コンソール)
    $principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
    Register-ScheduledTask `
        -TaskName $TaskName `
        -Action $action `
        -Trigger @($triggerLogon, $triggerRepeat) `
        -Settings $settings `
        -Principal $principal `
        -Force | Out-Null
    Write-WatchLog "Registered task $TaskName (logon+5min; no AtStartup)"
    Write-Host "Manual start: Start-ScheduledTask -TaskName `"$TaskName`""
    Write-Host "Pause: create $PauseFlag"
    Write-Host "Resume: remove $PauseFlag"
}

if ($Install) {
    Install-WatchTask
    exit 0
}

$others = @(Get-WatchProcesses | Where-Object { $_.ProcessId -ne $PID })
if ($others.Count -gt 0) {
    Write-WatchLog "another watchdog already running (pid=$($others[0].ProcessId)); exit"
    exit 0
}

if (-not (Test-Path -LiteralPath $Bat)) {
    Write-WatchLog "bat missing: $Bat"
    exit 1
}

Write-WatchLog ("watchdog start (desktop GUI) sid={0}" -f (Get-CurrentSessionId))
if (-not (Test-InteractiveGuiSession)) {
    Write-WatchLog "watchdog exit (session 0 / non-interactive; GUI 番人は RDP/ログオンセッションで動かす)"
    exit 0
}
while ($true) {
    if (Test-Path -LiteralPath $PauseFlag) {
        Start-Sleep -Seconds $PollSeconds
        continue
    }
    if (Test-NightlyBusy) {
        Start-Sleep -Seconds $PollSeconds
        continue
    }
    $null = Stop-SessionZeroDesktop
    if (-not (Test-AppRunning)) {
        Start-HirioDesktop
        Start-Sleep -Seconds 25
    }
    Start-Sleep -Seconds $PollSeconds
}
