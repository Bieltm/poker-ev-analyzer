$ErrorActionPreference = "Stop"

# Smart App Control blocks the standalone Python downloaded by uv on this
# machine, so the virtual environment must be created with the system
# Python 3.13. Only then does `uv sync` reuse it safely.
if (-not (Test-Path ".venv")) {
    Write-Host "Creating .venv with the system Python 3.13..."
    py -3.13 -m venv .venv
}

uv sync --all-groups
Write-Host ""
Write-Host "Environment ready."
Write-Host "Run the tests with: .venv\Scripts\python.exe -m pytest"
