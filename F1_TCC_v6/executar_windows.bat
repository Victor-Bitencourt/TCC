@echo off
chcp 65001 >nul
cd /d "%~dp0"
python testar_modelo.py
python testar_logistica.py
python otimizar_tcc.py --logistica --saida resultados/principal_v6
pause
