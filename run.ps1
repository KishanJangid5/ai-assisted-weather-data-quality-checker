<#
.SYNOPSIS
  One-step setup and run for the Ridgeline checker on Windows.

.DESCRIPTION
  1. Finds Python 3.8+ (skipping the Microsoft Store placeholder). If there is none,
     installs Python 3.12 for the current user with winget.
  2. Installs anything listed in requirements.txt (currently nothing: standard library only).
  3. Runs the checker (or the tests with -Test). flags.csv is written into the folder
     you run this from.
  4. On Intel 13th/14th-gen Core CPUs it runs Python on the efficiency cores and retries
     once after a crash: these CPUs can corrupt memory under load (see README).

.EXAMPLE
  .\run.ps1 C:\data\ridgeline_data_pack
.EXAMPLE
  .\run.ps1 C:\data\ridgeline_data_pack -Test
#>
param(
    [Parameter(Mandatory = $true, Position = 0)][string]$Pack,
    [switch]$Test
)
$ErrorActionPreference = "Stop"

if (-not (Test-Path -LiteralPath $Pack -PathType Container)) {
    Write-Host "Data pack folder not found: $Pack" -ForegroundColor Red
    exit 2
}
$Pack = (Resolve-Path -LiteralPath $Pack).Path

function Find-Python {
    $candidates = @(@("py", "-3"), @("python"), @("python3"))
    foreach ($c in $candidates) {
        $cmd = Get-Command $c[0] -ErrorAction SilentlyContinue
        if (-not $cmd) { continue }
        if ($cmd.Source -like "*\WindowsApps\*") { continue }   # Store placeholder, not a real Python
        $extra = @()
        if ($c.Count -gt 1) { $extra = $c[1..($c.Count - 1)] }
        try {
            $exe = & $c[0] @extra -c "import sys; print(sys.executable if sys.version_info >= (3, 8) else '')" 2>$null
        } catch { continue }
        if ($exe -and (Test-Path -LiteralPath $exe)) { return $exe }
    }
    return $null
}

$python = Find-Python
if (-not $python) {
    Write-Host "Python 3.8+ was not found. Installing Python 3.12 with winget..." -ForegroundColor Yellow
    winget install -e --id Python.Python.3.12 --scope user --accept-source-agreements --accept-package-agreements
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "User") + ";" + [Environment]::GetEnvironmentVariable("Path", "Machine")
    $python = Find-Python
    if (-not $python) {
        Write-Host "Python could not be installed automatically. Install Python 3.8+ from https://www.python.org/downloads/ and run this again." -ForegroundColor Red
        exit 3
    }
}
Write-Host "Using Python: $python"

$req = Join-Path $PSScriptRoot "requirements.txt"
if ((Test-Path $req) -and @(Get-Content $req | Where-Object { $_ -match '^\s*[^#\s]' }).Count -gt 0) {
    & $python -m pip install --user -r $req
}

# Efficiency-core affinity for Intel 13th/14th-gen Core processors
$mask = $null
$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
if ($cpu.Name -match '1[34]th Gen Intel') {
    $pThreads = 2 * ($cpu.NumberOfLogicalProcessors - $cpu.NumberOfCores)   # P-cores have two threads each
    $eCores = $cpu.NumberOfLogicalProcessors - $pThreads
    if ($pThreads -gt 0 -and $eCores -gt 0) {
        $mask = [int64](([math]::Pow(2, $eCores) - 1) * [math]::Pow(2, $pThreads))
        Write-Host ("{0}: running on the efficiency cores (mask 0x{1:X})." -f $cpu.Name.Trim(), $mask)
    }
}

if ($Test) { $script = Join-Path $PSScriptRoot "tests\test_checker.py" } else { $script = Join-Path $PSScriptRoot "check.py" }
$argList = @("`"$script`"", "`"$Pack`"")

$code = 1
for ($attempt = 1; $attempt -le 3; $attempt++) {
    $proc = Start-Process -FilePath $python -ArgumentList $argList -NoNewWindow -PassThru
    $null = $proc.Handle
    if ($mask) { try { $proc.ProcessorAffinity = [IntPtr]$mask } catch { } }
    $proc.WaitForExit()
    $code = $proc.ExitCode
    if ($code -eq 0) { break }
    if ($attempt -lt 3) { Write-Host "Python stopped with exit code $code - trying again ($attempt/3)." -ForegroundColor Yellow }
}
if ($code -eq 0 -and -not $Test) { Write-Host "Done: $(Join-Path (Get-Location) 'flags.csv')" -ForegroundColor Green }
exit $code
