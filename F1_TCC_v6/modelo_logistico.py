#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Camada logistica experimental do modelo PLIM do TCC F1 2027 (v6).

O transporte sequencial representa uma CARGA CRITICA, e nao toda a infraestrutura
F1 (que pode ser duplicada / enviada com antecedencia). Distancias do arquivo
original sao proxies; os parametros operacionais sao HIPOTESES editaveis, nao
especificacoes contratuais, velocidades oficiais ou emissoes auditadas.
"""
from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
from scipy.optimize import milp, Bounds, LinearConstraint
from scipy.sparse import coo_matrix


@dataclass(frozen=True)
class Arco:
    posicao: int
    origem: int
    destino: int
    modal: str
    distancia_matriz_km: float
    distancia_modal_aprox_km: float
    intervalo_disponivel_dias: float
    tempo_exigido_dias: float
    folga_dias: float
    viavel: bool
    motivo: str


@dataclass
class BaseLogistica:
    parametros: dict[str, float]
    perfis: dict[str, dict[str, str]]
    trens: set[tuple[str, str]]


def ler_csv(path: Path) -> list[dict[str, str]]:
    with path.open('r', encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f, delimiter=';'))


def carregar_logistica(inst: Any, dados: Path) -> BaseLogistica:
    params = {}
    for linha in ler_csv(dados/'hipoteses_logisticas.csv'):
        k=linha['parametro']
        if k in params:
            raise ValueError(f'Parametro logistico duplicado: {k}')
        v=float(linha['valor'].replace(',','.'))
        if not math.isfinite(v) or v<0:
            raise ValueError(f'Parametro logistico invalido: {k}: {v}')
        params[k]=v
    necessarios={
       'dias_desmontagem','dias_montagem','dias_aduana_internacional','dias_buffer',
       'km_efetivos_por_dia_rodoviario','multiplicador_rota_rodoviaria',
       'dias_terminal_rodoviario','km_efetivos_por_dia_aereo',
       'multiplicador_rota_aerea','dias_terminal_aereo',
       'km_efetivos_por_dia_ferroviario','multiplicador_rota_ferroviaria',
       'dias_terminal_ferroviario'
    }
    if params.keys() != necessarios:
        raise ValueError(f'Parametros ausentes/sobrando no CSV: ausentes={necessarios-params.keys()} extras={params.keys()-necessarios}')
    for m, suff in [('rodoviario','rodoviaria'),('aereo','aerea'),('ferroviario','ferroviaria')]:
        if params[f'km_efetivos_por_dia_{m}']<=0 or params[f'multiplicador_rota_{suff}']<=0:
            raise ValueError('Velocidades e multiplicadores devem ser estritamente positivos')

    perfis={}
    for linha in ler_csv(dados/'perfis_logisticos.csv'):
        c=linha['circuito']
        if c in perfis or not all(linha[x] for x in ('pais','corredor_rodoviario','regiao_logistica')):
            raise ValueError(f'Perfil logistico repetido ou incompleto: {c}')
        perfis[c]=linha
    if set(perfis)!=set(inst.nomes):
        raise ValueError('Lista de perfis logisticos difere dos 24 circuitos')
    trens=set()
    for linha in ler_csv(dados/'corredores_ferroviarios.csv'):
        trecho=(linha['origem'],linha['destino'])
        if trecho in trens or any(c not in perfis for c in trecho):
            raise ValueError(f'Corredor ferroviario duplicado ou invalido: {trecho}')
        trens.add(trecho)
    return BaseLogistica(params,perfis,trens)


def avaliar_arco(inst: Any, base: BaseLogistica, p: int, i: int, j: int,
                  modal: str) -> Arco:
    """Tempo entre dom anterior e sex seguinte: hipotese em dias civis.

    Nao considera fuso horario, horarios de FP1 ou transportes pre-posicionados.
    Restricoes podem ser relaxadas pela alteracao do CSV, nao por omissao.
    """
    if p<0 or p>=len(inst.nomes)-1 or i==j:
        raise ValueError('Indices de arco/posicao invalidos')
    if i not in inst.candidatos(p) or j not in inst.candidatos(p+1):
        raise ValueError('Arco troca circuito de bloco')
    no=inst.nomes[i]; nd=inst.nomes[j]
    o=base.perfis[no]; d=base.perfis[nd]
    dias=(date.fromisoformat(inst.datas[p+1]['data_inicio_referencia'])
          - date.fromisoformat(inst.datas[p]['data_fim_referencia'])).days
    km=float(inst.dist[i,j])
    if modal=='rodoviario':
        habilitado=o['corredor_rodoviario']==d['corredor_rodoviario']
        motivo='SEM_CORREDOR_RODOVIARIO_MODELADO' if not habilitado else ''
    elif modal=='ferroviario':
        habilitado=(no,nd) in base.trens
        motivo='TRECHO_FERROVIARIO_NAO_CADASTRADO' if not habilitado else ''
    elif modal=='aereo':
        habilitado=True; motivo=''
    else:
        raise ValueError(f'Modal invalido: {modal}')
    h=base.parametros
    sufixo = {'rodoviario':'rodoviaria','aereo':'aerea','ferroviario':'ferroviaria'}[modal]
    km_mod=km*h[f'multiplicador_rota_{sufixo}']
    alf=h['dias_aduana_internacional'] if o['pais']!=d['pais'] else 0.
    t=(h['dias_desmontagem']+h['dias_montagem']+h['dias_buffer']+alf+
       h[f'dias_terminal_{modal}']+km_mod/h[f'km_efetivos_por_dia_{modal}'])
    folga=dias-t
    viavel=habilitado and folga>=-1e-8
    if habilitado and not viavel:
        motivo='PRAZO_INSUFICIENTE'
    if viavel:motivo='VIAVEL_SEGUNDO_HIPOTESES'
    return Arco(p,i,j,modal,km,km_mod,float(dias),round(t,5),round(folga,5),viavel,motivo)


def gerar_arcos(inst: Any, base: BaseLogistica,
                 clima: dict, cultura: dict,
                 fixar_extremos: bool,
                 habilitar_ferrovia: bool) -> tuple[dict[int,list[int]],list[Arco],list[Arco]]:
    n=len(inst.nomes)
    elegiveis={p:[i for i in inst.candidatos(p)
                  if clima[(i,p)].permitido and cultura[(i,p)].permitido and
                  (not fixar_extremos or p not in (0,n-1) or i==p)] for p in range(n)}
    for p, lista in elegiveis.items():
        if not lista: raise ValueError(f'Posicao {p+1} sem circuitos elegiveis com clima/cultura')
    for i in range(n):
        if not any(i in l for l in elegiveis.values()):
            raise ValueError(f'Circuito sem data elegivel: {inst.nomes[i]}')
    todos=[]; validos=[]
    modais=('rodoviario','aereo','ferroviario') if habilitar_ferrovia else ('rodoviario','aereo')
    for p in range(n-1):
        for i in elegiveis[p]:
            for j in elegiveis[p+1]:
                if i==j: continue
                for modal in modais:
                    a=avaliar_arco(inst,base,p,i,j,modal)
                    todos.append(a)
                    if a.viavel:validos.append(a)
    return elegiveis,validos,todos


def resolver_logistica(inst: Any, clima: dict, cultura: dict,
                       base: BaseLogistica,
                       peso_clima_km: float, peso_cultura_km: float,
                       fixar_extremos: bool,
                       habilitar_ferrovia: bool, tempo_limite: float,
                       gap: float) -> tuple[list[int],list[Arco],dict[str,Any],list[Arco]]:
    """PLIM com x[i,p] e y[p,i,j,m] — modo e prazo fazem parte do arco.

    min sum(dist_ij*y) + lambda_clima*Pclima + lambda_cultura*Pcultura.
    O MODAL determina somente a elegibilidade temporal e geográfica de cada arco.
    Nao ha penalidade modal, fator de emissao ou estimativa de CO2e.
    """
    if (any(not math.isfinite(v) for v in (peso_clima_km,peso_cultura_km,tempo_limite,gap))
        or min(peso_clima_km,peso_cultura_km)<0 or
        tempo_limite<=0 or not 0<=gap<1):
        raise ValueError('Parametros de otimizacao logisticos invalidos')
    n=len(inst.nomes)
    elegiveis,validos,todos=gerar_arcos(inst,base,clima,cultura,fixar_extremos,habilitar_ferrovia)
    for p in range(n-1):
        if not any(a.posicao==p for a in validos):
            raise RuntimeError(f'SEM SOLUCAO: transicao entre posicoes {p+1} e {p+2} ' +
                f'nao possui modal com prazo suficiente nas hipoteses atuais; ' +
                f'verifique tempo, distancias e dados de transportes.')
    xvars=[(i,p) for p in range(n) for i in elegiveis[p]]
    xidx={x:k for k,x in enumerate(xvars)}
    yidx={(a.posicao,a.origem,a.destino,a.modal):len(xvars)+k
          for k,a in enumerate(validos)}
    nvar=len(xvars)+len(validos)
    c=np.zeros(nvar)
    for (i,p),k in xidx.items():
        s=clima[(i,p)].peso; t=cultura[(i,p)].peso
        c[k]=(peso_clima_km*(s-1) if s is not None else 0.)+(peso_cultura_km*(t-1) if t is not None else 0.)
    for a in validos:
        k=yidx[(a.posicao,a.origem,a.destino,a.modal)]
        c[k]=a.distancia_matriz_km

    out_by={};into_by={}
    for a in validos:
        k=yidx[(a.posicao,a.origem,a.destino,a.modal)]
        out_by.setdefault((a.posicao,a.origem),[]).append(k)
        into_by.setdefault((a.posicao+1,a.destino),[]).append(k)
    row=[];cols=[];values=[];low=[];high=[]
    def add(items:list[tuple[int,float]], lo:float, hi:float):
        ri=len(low)
        for col,val in items:
            if val:
                row.append(ri);cols.append(col);values.append(val)
        low.append(lo);high.append(hi)

    for i in range(n):
        add([(k,1.) for (ci,p),k in xidx.items() if ci==i],1.,1.)
    for p in range(n):
        add([(xidx[(i,p)],1.) for i in elegiveis[p]],1.,1.)
    for p in range(n-1):
        for i in elegiveis[p]:
            add([(k,1.) for k in out_by.get((p,i),[])]+[(xidx[(i,p)],-1.)],0.,0.)
        for j in elegiveis[p+1]:
            add([(k,1.) for k in into_by.get((p+1,j),[])]+[(xidx[(j,p+1)],-1.)],0.,0.)
    A=coo_matrix((values,(row,cols)),shape=(len(low),nvar)).tocsr()
    sol=milp(c=c,integrality=np.ones(nvar,dtype=np.uint8),
             bounds=Bounds(np.zeros(nvar),np.ones(nvar)),
             constraints=LinearConstraint(A,low,high),
             options={'time_limit':tempo_limite,'mip_rel_gap':gap,'presolve':True})
    if sol.x is None:
        raise RuntimeError('SEM SOLUCAO LOGISTICA VIAVEL nas hipoteses atuais. '
                           f'Solver: {sol.message}. Revise prazos, corredores ou janela de datas; '
                           'NAO mova circuitos para outros blocos sem justificativa.')
    ordem=[]
    for p in range(n):
        encontrados=[i for i in elegiveis[p] if sol.x[xidx[(i,p)]]>.5]
        if len(encontrados)!=1:raise RuntimeError(f'Atribuicao invalida na posicao {p+1}')
        ordem.append(encontrados[0])
    escolhidos=[]
    for p in range(n-1):
        selecionados=[a for a in validos if a.posicao==p and sol.x[yidx[(a.posicao,a.origem,a.destino,a.modal)]]>.5]
        if len(selecionados)!=1:raise RuntimeError(f'Arco logistico invalido na fronteira {p+1}')
        if (selecionados[0].origem,selecionados[0].destino)!=(ordem[p],ordem[p+1]):
            raise RuntimeError('Modo escolhido incoerente com a sequencia de corridas')
        escolhidos.append(selecionados[0])
    # Modal representativo APOS a otimizacao: rodoviario, ferroviario, aereo.
    # Todos sao elegiveis; esta preferencia nao integra a funcao objetivo.
    ordem_modal={'rodoviario':0,'ferroviario':1,'aereo':2}
    escolhidos=[min((a for a in validos if a.posicao==p
                     and a.origem==ordem[p] and a.destino==ordem[p+1]),
                     key=lambda a:ordem_modal[a.modal]) for p in range(n-1)]
    if set(ordem)!=set(range(n)) or any(inst.bloco_por_circuito[ordem[p]]!=inst.bloco_por_posicao[p] for p in range(n)):
        raise RuntimeError('A solucao alterou os blocos ou duplicou circuitos')
    info={'status_solver':int(sol.status),'mensagem_solver':str(sol.message),
          'gap_solver':float(getattr(sol,'mip_gap',float('nan'))),
          'limite_inferior':float(getattr(sol,'mip_dual_bound',float('nan'))),
          'variaveis':nvar,'restricoes':len(low),'arcos_candidatos':len(todos),
          'arcos_viaveis':len(validos),'arcos_rejeitados':len(todos)-len(validos),
          'otimo_global_comprovado':bool(sol.status==0 and float(getattr(sol,'mip_gap',float('inf')))<1e-8),
          'funcao_objetivo_km_equivalentes':float(sol.fun)}
    return ordem,escolhidos,info,todos


def indicadores_logisticos(arcos: list[Arco])->dict[str,Any]:
    if not arcos or len(arcos)!=23 or not all(a.viavel for a in arcos):
        raise ValueError('Precisa de 23 transicoes logisticas viaveis')
    return {'transicoes_logisticas':len(arcos),
            'transicoes_aereas':sum(a.modal=='aereo' for a in arcos),
            'transicoes_rodoviarias':sum(a.modal=='rodoviario' for a in arcos),
            'transicoes_ferroviarias':sum(a.modal=='ferroviario' for a in arcos),
            'distancia_matriz_em_arcos_aereos_km':round(sum(a.distancia_matriz_km for a in arcos if a.modal=='aereo'),2),
            'distancia_modal_aproximada_km':round(sum(a.distancia_modal_aprox_km for a in arcos),2),
            'folga_minima_dias':round(min(a.folga_dias for a in arcos),3),
            'folga_media_dias':round(sum(a.folga_dias for a in arcos)/len(arcos),3),
            'etapas_com_folga_inferior_a_1_dia':sum(a.folga_dias<1.0 for a in arcos)}


def auditar_referencia(inst: Any,base:BaseLogistica,
                       habilitar_ferrovia:bool=False)->tuple[list[Arco],list[dict[str,Any]]]:
    """Avalia cada trecho na ordem original; nao inventa modal/feasibilidade."""
    resultado=[];linhas=[]
    modos=['rodoviario','aereo']+(['ferroviario'] if habilitar_ferrovia else [])
    for p in range(len(inst.nomes)-1):
        arcos=[avaliar_arco(inst,base,p,p,p+1,m) for m in modos]
        viaveis=[a for a in arcos if a.viavel]
        # Escolha descritiva: primeiro modal rodoviario/ferroviario possivel, depois aereo
        melhor=min(viaveis,key=lambda a:['rodoviario','ferroviario','aereo'].index(a.modal)) if viaveis else None
        if melhor:resultado.append(melhor)
        linhas.append({'posicao':p+1,'origem':inst.nomes[p],'destino':inst.nomes[p+1],
                       'intervalo_disponivel_dias':arcos[0].intervalo_disponivel_dias,
                       'distancia_matriz_km':arcos[0].distancia_matriz_km,
                       'viavel_algum_modal':int(bool(melhor)),
                       'modal_aprox':melhor.modal if melhor else 'SEM_MODAL_VIAVEL',
                       'dias_exigidos':melhor.tempo_exigido_dias if melhor else '',
                       'folga_dias':melhor.folga_dias if melhor else '',
                       'observacao':'Teste da carga critica, NAO certificacao real de fretamento'})
    return resultado,linhas


def linhas_arcos(inst:Any, arcos:list[Arco])->list[dict[str,Any]]:
    saida=[]
    for a in arcos:
        saida.append({'etapa_origem':a.posicao+1,'etapa_destino':a.posicao+2,
              'bloco_origem':inst.blocos[inst.bloco_por_posicao[a.posicao]].numero,
              'bloco_destino':inst.blocos[inst.bloco_por_posicao[a.posicao+1]].numero,
              'origem':inst.nomes[a.origem],'destino':inst.nomes[a.destino],
              'modal':a.modal,'distancia_da_matriz_km':round(a.distancia_matriz_km,2),
              'distancia_modal_aprox_km':round(a.distancia_modal_aprox_km,2),
              'dias_disponiveis':a.intervalo_disponivel_dias,
              'dias_exigidos_hipotese':a.tempo_exigido_dias,
              'folga_dias':a.folga_dias,'viavel':int(a.viavel),
              'motivo':a.motivo})
    return saida
