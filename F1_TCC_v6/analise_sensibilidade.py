#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Analise unifatorial (OAT): variar SOMENTE clima OU cultura por rodada.
Os oito blocos, matriz, vetos e peso do outro criterio ficam constantes.
"""
from __future__ import annotations
import argparse,csv,hashlib,json,math,time
from pathlib import Path
from datetime import datetime,timezone
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from otimizar_tcc import (ROOT,DATA,carregar_instancia,construir_avaliacoes,indicadores,
                         relatorio_linhas,resolver,salvar_csv)
from modelo_logistico import (carregar_logistica,resolver_logistica,indicadores_logisticos,linhas_arcos)

def br(v,dec=0):return f"{v:,.{dec}f}".replace(',', 'X').replace('.', ',').replace('X','.')
def valores(v):
    nums=sorted(set(float(x.replace(',','.')) for x in v))
    if not nums or any(not math.isfinite(x) or x<0 for x in nums):raise ValueError('Pesos invalidos')
    return nums

def figura(reg,variavel,saida):
    r=[x for x in reg if x['status']=='OK']
    if not r:return
    eixo='lambda_clima_km_por_ponto' if variavel=='clima' else 'lambda_cultura_km_por_ponto'
    for campo,titulo,arquivo in (
        ('distancia_total_km','Distancia (km)','grafico_distancia.png'),
        ('pontos_climaticos','Pontuacao climatica avaliada','grafico_pontuacao_clima.png'),
        ('pontos_culturais','Pontuacao cultural avaliada','grafico_pontuacao_cultura.png')):
        fig,ax=plt.subplots(figsize=(8.5,4.5))
        ax.plot([x[eixo] for x in r],[x[campo] for x in r],marker='o')
        ax.set(xlabel=f'Peso {variavel} (km equivalentes/ponto)',ylabel=titulo,
               title=f'Sensibilidade unifatorial - {variavel}')
        ax.grid(alpha=.25)
        fig.tight_layout();fig.savefig(saida/arquivo,dpi=180);plt.close(fig)

def main():
    ap=argparse.ArgumentParser(description='Analise de sensibilidade UM criterio por vez (OAT)')
    ap.add_argument('--variavel',choices=['clima','cultura'],required=True)
    ap.add_argument('--pesos',nargs='+',default=['0','500','1000','2500','5000'])
    ap.add_argument('--fixar-peso-clima',type=float,default=1000.)
    ap.add_argument('--fixar-peso-cultura',type=float,default=1000.)
    ap.add_argument('--logistica',action='store_true')
    ap.add_argument('--limiar-temp',type=float,default=30.)
    ap.add_argument('--buffer-dias',type=float,default=None)
    ap.add_argument('--habilitar-ferrovia',action='store_true')
    ap.add_argument('--fixar-extremos',action='store_true')
    ap.add_argument('--tempo-limite',type=float,default=60.)
    ap.add_argument('--gap',type=float,default=.001)
    ap.add_argument('--saida',type=Path,default=None)
    a=ap.parse_args()
    try:pesos=valores(a.pesos)
    except ValueError as ex:ap.error(str(ex))
    vv=[a.fixar_peso_clima,a.fixar_peso_cultura,a.limiar_temp,a.tempo_limite,a.gap]
    if any(not math.isfinite(v) for v in vv) or min(a.fixar_peso_clima,a.fixar_peso_cultura)<0 or a.tempo_limite<=0 or not 0<=a.gap<1:
        ap.error('Parametros invalidos')
    inst=carregar_instancia();clima,cultura=construir_avaliacoes(inst,a.limiar_temp)
    log=carregar_logistica(inst,DATA) if a.logistica else None
    if log is not None and a.buffer_dias is not None:log.parametros['dias_buffer']=a.buffer_dias
    if a.buffer_dias is not None and (not math.isfinite(a.buffer_dias) or a.buffer_dias<0):ap.error('Buffer invalido')
    saida=(a.saida or ROOT/'resultados'/('sensibilidade_'+a.variavel)).resolve();saida.mkdir(parents=True,exist_ok=True)
    registros=[]
    fixo=a.fixar_peso_cultura if a.variavel=='clima' else a.fixar_peso_clima
    print('\n'+'='*81)
    print(f' ANALISE DE SENSIBILIDADE - UMA VARIAVEL POR VEZ: {a.variavel.upper()}')
    print('='*81)
    print(f' Variavel alterada: λ {a.variavel} | peso do OUTRO criterio fixo: {br(fixo)}')
    print(f' Pesos testados: {", ".join(br(p) for p in pesos)}')
    print(' 8 blocos, 24 circuitos, datas, dados e restricoes constantes em todos os testes.')
    print(f' Logistica: {"ATIVA (somente viabilidade)" if a.logistica else "DESATIVADA"}')
    print('-'*81)
    print(f'{"PESO":>8} {"DISTANCIA":>13} {"CLIMA":>8} {"CULTURA":>9} {"GAP":>9} {"RESULTADO":>14}')
    for valor in pesos:
        pc=valor if a.variavel=='clima' else a.fixar_peso_clima
        pu=valor if a.variavel=='cultura' else a.fixar_peso_cultura
        ini=time.perf_counter()
        try:
            if log is None:
                ordem, info=resolver(inst,clima,cultura,pc,pu,a.fixar_extremos,a.tempo_limite,a.gap)
                status=info['status'];gap=info['gap'];otimo=info['otimo_global_comprovado'];arcos=None;ilog=None
            else:
                ordem,arcos,info,todos=resolver_logistica(inst,clima,cultura,log,pc,pu,
                    a.fixar_extremos,a.habilitar_ferrovia,a.tempo_limite,a.gap)
                status=info['status_solver'];gap=info['gap_solver'];otimo=info['otimo_global_comprovado']
                ilog=indicadores_logisticos(arcos)
            ind=indicadores(inst,ordem,clima,cultura)
            if len(ordem)!=24 or ind['mudancas_de_bloco']!=7:raise AssertionError('Blocos alterados')
            sub=saida/('peso_'+str(valor).replace('.','_'))
            salvar_csv(sub/'calendario.csv',relatorio_linhas(inst,ordem,clima,cultura))
            if arcos is not None:salvar_csv(sub/'trechos_logisticos.csv',linhas_arcos(inst,arcos))
            row={'peso_variado':a.variavel,'valor_variado':valor,
                'lambda_clima_km_por_ponto':pc,'lambda_cultura_km_por_ponto':pu,
                'distancia_total_km':ind['distancia_total_km'],
                'km_dentro_blocos':ind['distancia_interna_blocos_km'],
                'km_entre_blocos':ind['distancia_entre_blocos_km'],
                'pontos_climaticos':ind['pontuacao_clima_somente_cobertura'],
                'pontos_culturais':ind['pontuacao_cultura_somente_cobertura'],
                'gap_solver':gap,'status_solver':status,'otimo_comprovado':int(bool(otimo)),
                'duracao_s':round(time.perf_counter()-ini,2),'status':'OK','erro':''}
            (sub/'resumo.json').write_text(json.dumps({'parametros':{'clima':pc,'cultura':pu},
                'indicadores':ind,'solver':info,'indicadores_logisticos':ilog,
                'ordem':[inst.nomes[i] for i in ordem]},indent=2,ensure_ascii=False),encoding='utf-8')
            print(f'{br(valor):>8} {br(ind["distancia_total_km"]):>13} '
                  f'{ind["pontuacao_clima_somente_cobertura"]:>8} '
                  f'{ind["pontuacao_cultura_somente_cobertura"]:>9} '
                  f'{gap:>8.3%} {"OTIMO" if otimo else "VIAVEL":>14}',flush=True)
        except Exception as ex:
            row={'peso_variado':a.variavel,'valor_variado':valor,
                 'lambda_clima_km_por_ponto':pc,'lambda_cultura_km_por_ponto':pu,
                 'status':'ERRO','erro':str(ex)}
            print(f'{br(valor):>8} {"-":>13} {"-":>8} {"-":>9} {"-":>9} ERRO: {ex}',flush=True)
        registros.append(row)
    col=list(dict.fromkeys(k for row in registros for k in row))
    with (saida/'comparacao_sensibilidade.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=col,delimiter=';');w.writeheader();w.writerows(registros)
    figura(registros,a.variavel,saida)
    (saida/'metadados_experimento.json').write_text(json.dumps({
       'metodo':'OAT - apenas um coeficiente muda por rodada',
       'variavel':a.variavel,'peso_do_outro_criterio_fixo':fixo,
       'pesos_testados':pesos,'logistica_ativa':a.logistica,
       'dados_sha256':{f:hashlib.sha256((DATA/f).read_bytes()).hexdigest()
         for f in ('circuitos.csv','distancias.csv','datas_2027.csv','eventos_culturais.csv','normais_climaticas.csv')},
       'data_utc':datetime.now(timezone.utc).isoformat()},ensure_ascii=False,indent=2),encoding='utf-8')
    print('-'*81+f'\n CSV e graficos: {saida}\n'+'='*81,flush=True)
    if not any(r['status']=='OK' for r in registros):raise RuntimeError('Nenhuma solucao viavel')

if __name__=='__main__':main()
