#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Analise logistica unifatorial: altera SOMENTE dias de reserva operacional."""
from __future__ import annotations
import argparse,copy,csv,json,math
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from otimizar_tcc import DATA,ROOT,carregar_instancia,construir_avaliacoes,indicadores,relatorio_linhas,salvar_csv
from modelo_logistico import carregar_logistica,resolver_logistica,indicadores_logisticos,linhas_arcos

def valores(vals):
    r=sorted(set(float(x.replace(',','.')) for x in vals))
    if not r or any(not math.isfinite(v) or v<0 for v in r):raise ValueError('Buffer invalido')
    return r

def main():
    ap=argparse.ArgumentParser(description='Sensibilidade OAT do buffer logistico (sem penalidade modal)')
    ap.add_argument('--buffers-dias',nargs='+',default=['0.25','0.5','0.75'])
    ap.add_argument('--peso-clima-km',type=float,default=1000.)
    ap.add_argument('--peso-cultura-km',type=float,default=1000.)
    ap.add_argument('--limiar-temp',type=float,default=30.)
    ap.add_argument('--fixar-extremos',action='store_true')
    ap.add_argument('--habilitar-ferrovia',action='store_true')
    ap.add_argument('--gap',type=float,default=.001)
    ap.add_argument('--tempo-limite',type=float,default=60.)
    ap.add_argument('--saida',type=Path,default=ROOT/'resultados'/'sensibilidade_logistica')
    a=ap.parse_args()
    try:buffers=valores(a.buffers_dias)
    except ValueError as ex:ap.error(str(ex))
    inst=carregar_instancia();clima,cultura=construir_avaliacoes(inst,a.limiar_temp)
    base=carregar_logistica(inst,DATA)
    out=a.saida.resolve();out.mkdir(parents=True,exist_ok=True)
    linhas=[]
    print('\n=== SENSIBILIDADE OAT: BUFFER LOGISTICO ===')
    print('Alterar APENAS a reserva em dias; pesos climaticos/culturais constantes.')
    print(f'{"BUFFER (d)":>12} {"DISTANCIA (km)":>17} {"GAP":>8} {"SITUACAO":>15}')
    for buffer in buffers:
        novo=copy.deepcopy(base);novo.parametros['dias_buffer']=buffer
        try:
            ordem,arcos,info,_=resolver_logistica(inst,clima,cultura,novo,
                a.peso_clima_km,a.peso_cultura_km,a.fixar_extremos,a.habilitar_ferrovia,
                a.tempo_limite,a.gap)
            ind=indicadores(inst,ordem,clima,cultura)
            ilog=indicadores_logisticos(arcos)
            sub=out/('buffer_'+str(buffer).replace('.','_'))
            salvar_csv(sub/'calendario.csv',relatorio_linhas(inst,ordem,clima,cultura))
            salvar_csv(sub/'trechos_logisticos.csv',linhas_arcos(inst,arcos))
            row={'buffer_dias':buffer,'distancia_total_km':ind['distancia_total_km'],
                 'pontos_clima':ind['pontuacao_clima_somente_cobertura'],
                 'pontos_cultura':ind['pontuacao_cultura_somente_cobertura'],
                 'folga_minima_dias':ilog['folga_minima_dias'],
                 'gap_solver':info['gap_solver'],'status_solver':info['status_solver'],
                 'status':'OK','erro':''}
            print(f'{buffer:>12.2f} {ind["distancia_total_km"]:>17,.0f} {info["gap_solver"]:>7.2%} {"OK":>15}',flush=True)
        except Exception as exc:
            row={'buffer_dias':buffer,'status':'INVIAVEL_OU_ERRO','erro':str(exc)}
            print(f'{buffer:>12.2f} {"—":>17} {"—":>8} {"SEM SOLUCAO":>15}',flush=True)
        linhas.append(row)
    campos=list(dict.fromkeys(k for r in linhas for k in r))
    with (out/'comparacao_sensibilidade_logistica.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=campos,delimiter=';');w.writeheader();w.writerows(linhas)
    ok=[r for r in linhas if r['status']=='OK']
    if ok:
        fig,ax=plt.subplots(figsize=(8,4.5))
        ax.plot([r['buffer_dias'] for r in ok],[r['distancia_total_km'] for r in ok],marker='o')
        ax.set(xlabel='Reserva operacional (dias)',ylabel='Distancia (km)',
               title='Sensibilidade unifatorial da reserva logistica')
        ax.grid(alpha=.2);fig.tight_layout();fig.savefig(out/'grafico_buffer.png',dpi=180);plt.close(fig)
    (out/'metadados.json').write_text(json.dumps({'unica_variavel':'buffer_dias',
          'peso_clima_fixo':a.peso_clima_km,'peso_cultura_fixo':a.peso_cultura_km,
          'sem_penalidade_modal':True},indent=2,ensure_ascii=False),encoding='utf-8')
    print(f'Arquivos em: {out}',flush=True)

if __name__=='__main__':main()
