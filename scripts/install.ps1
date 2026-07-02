<#
Vendor gml-claude-index into a GameMaker project, install the pre-commit hook,
and build the initial index. Windows-native.

  scripts\install.ps1 -Project <path-to-gml-project-dir>   # dir holding the .yyp
#>
param([Parameter(Mandatory = $true)][string]$Project)
$ErrorActionPreference = "Stop"

$Tool = Split-Path -Parent $PSScriptRoot           # scripts\.. = tool root
$Project = (Resolve-Path $Project).Path
$py = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $py) { $py = (Get-Command python3).Source }

if (-not (Get-ChildItem -Path $Project -Filter *.yyp -ErrorAction SilentlyContinue)) {
    Write-Warning "no .yyp found in $Project -- is this a GameMaker project dir?"
}

$repo = (& git -C $Project rev-parse --show-toplevel).Trim()
$sub = [System.IO.Path]::GetRelativePath($repo, $Project).Replace('\', '/')
if ($sub -eq '.') { $sub = '' }
Write-Host "tool:    $Tool"
Write-Host "project: $Project"
Write-Host "repo:    $repo"
Write-Host "subdir:  $(if ($sub) { $sub } else { '<repo root>' })"

# 1. vendor the package + CLI entry
$dest = Join-Path $Project ".claude-index"
New-Item -ItemType Directory -Force (Join-Path $dest "gmlindex") | Out-Null
Copy-Item (Join-Path $Tool "gmlindex\*.py") (Join-Path $dest "gmlindex") -Force
Copy-Item (Join-Path $Tool "gml_index.py") $dest -Force
Set-Content (Join-Path $dest ".gitignore") "__pycache__/`n*.pyc"   # don't version bytecode

# 2. install the hook (UTF-8, no BOM, LF preserved) with PROJECT_SUBDIR substituted
$hook = Join-Path $repo ".git/hooks/pre-commit"
$tpl = (Get-Content (Join-Path $Tool "hooks/pre-commit.template") -Raw).Replace('__PROJECT_SUBDIR__', $sub)
[System.IO.File]::WriteAllText($hook, $tpl, (New-Object System.Text.UTF8Encoding($false)))

# 3. seed a CLAUDE.md if the project has none
$cm = Join-Path $Project "CLAUDE.md"
if (-not (Test-Path $cm)) { Copy-Item (Join-Path $Tool "templates/CLAUDE.md") $cm }

# 4. build the initial index (dialect auto-detected from the .yyp)
& $py (Join-Path $dest "gml_index.py") --root $Project --rebuild

Write-Host ""
Write-Host "installed. review PROJECT_INDEX.md and tags, then commit."
Write-Host "the pre-commit hook now keeps the index fresh on each commit."
