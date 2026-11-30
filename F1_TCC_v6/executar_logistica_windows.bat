@echo off
chcp 65001 >nul
cd /d "%~dp0"
python -m pip install -r requirements.txt
python testar_modelo.py
python testar_logistica.py
python otimizar_tcc.py --logistica --saida resultados/principal_v6
python analise_sensibilidade.py --variavel clima --logistica --saida resultados/sensibilidade_clima
python analise_sensibilidade.py --variavel cultura --logistica --saida resultados/sensibilidade_cultura
pause
