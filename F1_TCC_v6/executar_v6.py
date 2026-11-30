#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Execucoes comparativas v6: modal so restringe viabilidade, nao pesa no objetivo."""
from __future__ import annotations
import json
from pathlib import Path
from modelo_logistico import (auditar_referencia, carregar_logistica,
    indicadores_logisticos, linhas_arcos, resolver_logistica)

def br(valor, n=0):
    return f"{valor:,.{n}f}".replace(',', 'X').replace('.', ',').replace('X','.')

def executar_v6(inst, clima, cultura, args, dados:Path, salvar_csv, indicadores, relatorio_linhas):
    pasta=args.saida.resolve(); pasta.mkdir(parents=True, exist_ok=True)
    base=carregar_logistica(inst,dados)
    if args.buffer_dias is not None: base.parametros['dias_buffer']=args.buffer_dias
    _,auditoria=auditar_referencia(inst,base,args.habilitar_ferrovia)
    salvar_csv(pasta/'auditoria_calendario_referencia.csv',auditoria)
    qtd_ref=sum(a['viavel_algum_modal'] for a in auditoria)
    ref=indicadores(inst,list(range(24)),clima,cultura)
    cenarios=[
        ('01_distancia_minima',0.,0.),
        ('02_somente_clima',args.peso_clima_km,0.),
        ('03_somente_cultura',0.,args.peso_cultura_km),
        ('04_clima_e_cultura',args.peso_clima_km,args.peso_cultura_km),
    ]
    resultados=[{'cenario':'00_referencia','distancia_total_km':ref['distancia_total_km'],
        'km_internos':ref['distancia_interna_blocos_km'],
        'km_entre_blocos':ref['distancia_entre_blocos_km'],
        'reducao_percentual':0.,'pontos_clima':ref['pontuacao_clima_somente_cobertura'],
        'pontos_cultura':ref['pontuacao_cultura_somente_cobertura'],
        'lambda_clima':0.,'lambda_cultura':0.,'gap_solver':'',
        'status_solver':'REFERENCIA','transicoes_aereas':'',
        'transicoes_rodoviarias':'','folga_minima_dias':''}]
    print('\n'+'='*86)
    print(' TCC F1 2027 | OTIMIZACAO MATEMATICA | VERSAO 6')
    print('='*86)
    print(' 24 circuitos | 8 blocos fixos | 23 deslocamentos | 7 conexoes entre blocos')
    print(' OBJETIVO: distancia + lambda_clima * Pclima + lambda_cultura * Pcultura')
    print(' MODAIS: apenas elegibilidade logistica; SEM penalidade aerea, SEM estimativa de CO2e')
    print(f' Referencia: {br(ref["distancia_total_km"])} km | {qtd_ref}/23 trechos logisticos elegiveis')
    print('-'*86)
    ultima=None
    for nome,pc,pu in cenarios:
        print(f' > Resolvendo {nome} | clima={br(pc)} | cultura={br(pu)} ...',flush=True)
        ordem,arcos,info,todos=resolver_logistica(inst,clima,cultura,base,pc,pu,
            args.fixar_extremos,args.habilitar_ferrovia,args.tempo_limite,args.gap)
        ind=indicadores(inst,ordem,clima,cultura);ilog=indicadores_logisticos(arcos)
        if ind['mudancas_de_bloco']!=7:raise AssertionError('Oito blocos nao preservados')
        sub=pasta/nome
        salvar_csv(sub/'calendario.csv',relatorio_linhas(inst,ordem,clima,cultura))
        salvar_csv(sub/'trechos_logisticos.csv',linhas_arcos(inst,arcos))
        (sub/'resumo.json').write_text(json.dumps({'cenario':nome,
            'lambda_clima':pc,'lambda_cultura':pu,'limiar_temp_c':args.limiar_temp,
            'fixar_extremos':args.fixar_extremos,'ordem':[inst.nomes[i] for i in ordem],
            'indicadores':ind,'indicadores_logisticos':ilog,'solver':info,
            'nota':'Sem emissao de carbono estimada. Modais escolhidos descritivamente entre os elegiveis.'},
            ensure_ascii=False,indent=2),encoding='utf-8')
        resultados.append({'cenario':nome,'distancia_total_km':ind['distancia_total_km'],
           'km_internos':ind['distancia_interna_blocos_km'],
           'km_entre_blocos':ind['distancia_entre_blocos_km'],
           'reducao_percentual':round(100*(ref['distancia_total_km']-ind['distancia_total_km'])/ref['distancia_total_km'],2),
           'pontos_clima':ind['pontuacao_clima_somente_cobertura'],
           'pontos_cultura':ind['pontuacao_cultura_somente_cobertura'],
           'lambda_clima':pc,'lambda_cultura':pu,
           'gap_solver':info['gap_solver'],'status_solver':info['status_solver'],
           'transicoes_aereas':ilog['transicoes_aereas'],
           'transicoes_rodoviarias':ilog['transicoes_rodoviarias'],
           'folga_minima_dias':ilog['folga_minima_dias']})
        print(f'   -> {br(ind["distancia_total_km"])} km | -{resultados[-1]["reducao_percentual"]:.2f}% '
              f'| gap={info["gap_solver"]:.3%} | blocos OK',flush=True)
        ultima=(nome,ordem,ind,ilog,info)
        if nome=='01_distancia_minima': salvar_csv(pasta/'auditoria_arcos_candidatos.csv',linhas_arcos(inst,todos))
    salvar_csv(pasta/'comparacao_cenarios.csv',resultados)
    print('\n'+'='*86+'\n RESUMO COMPARATIVO (as distancias NAO sao CO2e)')
    print(f'{"CENARIO":<23} {"KM TOTAIS":>12} {"DENTRO":>11} {"ENTRE":>11} {"REDUCAO":>11}')
    for r in resultados:
        print(f'{r["cenario"]:<23} {br(r["distancia_total_km"]):>12} '
              f'{br(r["km_internos"]):>11} {br(r["km_entre_blocos"]):>11} '
              f'{r["reducao_percentual"]:>10.2f}%')
    nome,ordem,ind,ilog,info=ultima
    print('\n'+'='*86+'\n CALENDARIO DO CENARIO 04 - CLIMA E CULTURA')
    print(f'{"ETAPA":<6} {"BLOCO":<6} {"DATA":<12} {"CIRCUITO":<35} {"KM DESDE ANTERIOR":>16}')
    for p,i in enumerate(ordem):
        b=inst.bloco_por_posicao[p]
        km=0 if p==0 else inst.dist[ordem[p-1],i]
        marca='*' if p and inst.bloco_por_posicao[p]!=inst.bloco_por_posicao[p-1] else ' '
        nm=inst.nomes[i]
        print(f'{p+1:<6} {b+1:<6} {inst.datas[p]["data_fim_referencia"]:<12} {nm[:35]:<35} {br(km):>15}{marca}')
    print('* Entrada de um novo bloco (7 transicoes obrigatorias)')
    print(f' DISTANCIA TOTAL: {br(ind["distancia_total_km"])} km')
    print(f' PONTOS (dados parciais): clima={ind["pontuacao_clima_somente_cobertura"]}, '
          f'cultura={ind["pontuacao_cultura_somente_cobertura"]}')
    print(f' SOLVER: status={info["status_solver"]}, gap={info["gap_solver"]:.3%}; '
          'resultado otimo somente no problema formulado.')
    print(' NOTA: os modais representam possibilidades, nao rotas reais contratadas.')
    print(f' Arquivos CSV/JSON em: {pasta}\n'+'='*86,flush=True)
    (pasta/'parametros_experimento.json').write_text(json.dumps({
       'versao':'6 - devolutiva orientador', 'pesos':{'clima':args.peso_clima_km,
       'cultura':args.peso_cultura_km},'logistica':base.parametros,
       'formula_objetivo':'D + lambda_clima*P_clima + lambda_cultura*P_cultura',
       'sem_penalidade_modal':True,'sem_estimativa_de_emissoes':True},
       ensure_ascii=False,indent=2),encoding='utf-8')
