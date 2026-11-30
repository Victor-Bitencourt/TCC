# TCC F1 2027 – versão 6 (correções solicitadas pelo orientador)

**Tema:** Otimização de distâncias na programação logística do calendário de 2027 da Fórmula 1.

## O que foi modificado

1. A função objetivo **não** possui qualquer coeficiente associado ao transporte aéreo, rodoviário ou ferroviário. Os modais só entram na viabilidade temporal de cada ligação. O modal exposto no relatório é escolha descritiva determinística dentre os elegíveis (rodoviário, ferroviário, aéreo), **não** medição de emissões.
2. A análise de sensibilidade é **unifatorial** (OAT): uma variável por experimento, com a outra fixa. Não há mais grade clima × cultura.
3. Terminal apresenta resumo tabular, distâncias internas e externas, percentuais, status do solver e o calendário detalhado com blocos.
4. Cenários comparativos agora são: (00) referência, (01) mínima distância, (02) só peso climático, (03) só peso cultural, (04) clima+cultura. **Os resultados de C3 com penalização aérea da v5 não devem mais ser citados como resultados do modelo atual.**
5. Não há quantificação de CO2e; qualquer benefício ambiental é hipótese futura. Os dados climáticos são parciais (4/24 circuitos) e os culturais abrangem 14/24.

## Executar no VS Code

Abra a pasta que contém `otimizar_tcc.py`:

```powershell
python -m pip install -r requirements.txt
python testar_modelo.py
python testar_logistica.py
python otimizar_tcc.py --logistica --gap 0.001 --tempo-limite 90 --saida resultados/principal_v6
```

### Análise de sensibilidade: variar apenas UM coeficiente em cada rodada

1. Varia **somente o clima**, fixando cultura = 1000:

```powershell
python analise_sensibilidade.py --variavel clima --pesos 0 500 1000 2500 5000 --fixar-peso-cultura 1000 --logistica --saida resultados/sensibilidade_clima
```

2. Varia **somente a cultura**, fixando clima = 1000:

```powershell
python analise_sensibilidade.py --variavel cultura --pesos 0 500 1000 2500 5000 --fixar-peso-clima 1000 --logistica --saida resultados/sensibilidade_cultura
```

3. Varia **somente o buffer de transporte**, com os dois pesos constantes:

```powershell
python analise_logistica.py --buffers-dias 0.25 0.5 0.75 --peso-clima-km 1000 --peso-cultura-km 1000
```

**Nota:** Os 8 blocos e os 24 fins de semana ficam intocados. O programa pode alterar a ordem dos circuitos *dentro* de cada bloco e, com isso, minimizar também as 7 conexões entre blocos. Nenhum circuito muda de bloco.

## Equações e texto acadêmico

Use o arquivo `equacoes_latex.tex`: objetivo com índices nas três parcelas, restrições com domínios, orçamento de tempo logístico e hipótese de transporte. A penalidade modal foi retirada. Não inclua a equação de emissões como resultado implementado; no máximo descreva-a como trabalho futuro.

## Principais arquivos

- `otimizar_tcc.py`: base dos dados, clima/cultura, solução principal;
- `modelo_logistico.py`: tempo de transporte e possibilidade dos modais;
- `executar_v6.py`: impressão comparativa legível e saída de resultados;
- `analise_sensibilidade.py`: um peso por vez;
- `analise_logistica.py`: um buffer por vez;
- `resultados/principal_v6/comparacao_cenarios.csv`: resultados dos novos experimentos (gerado na execução);
- `resultados/sensibilidade_clima` e `resultados/sensibilidade_cultura`: relatórios e gráficos separados.

Todos os tempos operacionais são **hipóteses experimentais** e não requisitos oficiais da F1. Distância geográfica da matriz original não equivale a rota efetiva por modal nem a redução comprovada de CO2e.
