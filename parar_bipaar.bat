@echo off
powershell -NoProfile -ExecutionPolicy Bypass -Command $conn = Get-NetTCPConnection -LocalPort 5000 -ErrorAction SilentlyContinue  Select-Object -First 1; if ($conn) { Stop-Process -Id $conn.OwningProcess -Force; Write-Host 'Servidor BipaAR 2.0 encerrado.' } else { Write-Host 'Nenhum servidor rodando na porta 5000.' }
pause