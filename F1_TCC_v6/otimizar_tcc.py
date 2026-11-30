#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TCC F1 2027, v6: PLIM com blocos fixos, clima, cultura e logistica opcional.

Os blocos sao sequencias CONTIGUAS do mesmo grupo regional na planilha
original. Grupos repetidos em momentos diferentes sao blocos distintos.

Instalar: python -m pip install -r requirements.txt
Executar v5: python otimizar_tcc.py --logistica
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
from scipy.optimize import milp, Bounds, LinearConstraint
from scipy.sparse import coo_matrix

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'dados'


def ler_csv(path: Path) -> list[dict[str, str]]:
    with path.open('r', encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f, delimiter=';'))


def salvar_csv(path: Path, linhas: list[dict[str, Any]]) -> None:
    if not linhas:
        raise ValueError('Nao ha linhas para salvar')
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(linhas[0]), delimiter=';')
        writer.writeheader()
        writer.writerows(linhas)


def grau_temperatura(tx: float) -> int:
    """Escala EXPLORATORIA baseada apenas na maxima diaria media mensal.

    Esses limiares sao hipoteses do TCC, nao regras da FIA.
    Nao medem probabilidade de cancelamento nem chuva ou vento.
    """
    if tx <= 24:
        return 1
    if tx <= 27:
        return 2
    if tx <= 30:
        return 3
    if tx <= 32:
        return 4
    return 5


@dataclass(frozen=True)
class Bloco:
    numero: int
    nome: str
    inicio: int  # indice de posicao base 0
    fim: int     # exclusivo
    circuitos: tuple[int, ...]


@dataclass(frozen=True)
class Clima:
    peso: int | None
    permitido: bool
    tx_media: float | None
    origem: str
    fonte: str
    justificativa: str


@dataclass
class EventoCultural:
    circuito: str
    nome: str
    inicio: date
    fim: date
    fonte: str
    status: str
    observacao: str


@dataclass(frozen=True)
class Cultura:
    peso: int | None
    permitido: bool
    evento: str
    distancia_dias: int | None
    origem: str
    fonte: str
    justificativa: str


@dataclass
class Instancia:
    circuitos: list[dict[str, str]]
    nomes: list[str]
    dist: np.ndarray
    datas: list[dict[str, str]]
    blocos: list[Bloco]
    bloco_por_posicao: list[int]
    bloco_por_circuito: list[int]
    normais: dict[tuple[str, int], dict[str, str]]
    ajustes: dict[tuple[str, int], dict[str, str]]
    eventos_culturais: dict[str, list[EventoCultural]]
    ajustes_culturais: dict[tuple[str, int], dict[str, str]]

    def candidatos(self, pos: int) -> list[int]:
        return list(self.blocos[self.bloco_por_posicao[pos]].circuitos)


def carregar_instancia() -> Instancia:
    circuitos = ler_csv(DATA / 'circuitos.csv')
    nomes = [r['circuito'] for r in circuitos]
    n = len(nomes)
    if len(set(nomes)) != n or n != 24:
        raise ValueError('A planilha deve listar exatamente 24 circuitos diferentes')

    dados_dist = ler_csv(DATA / 'distancias.csv')
    if len(dados_dist) != n or [r['origem'] for r in dados_dist] != nomes:
        raise ValueError('Ordem/numero de linhas da matriz de distancias inconsistente')
    if set(dados_dist[0]) != set(['origem', *nomes]):
        raise ValueError('Cabecalho da matriz de distancias diferente dos circuitos')
    dist = np.array([[float(r[nome].replace(',', '.')) for nome in nomes] for r in dados_dist])
    if not np.all(np.isfinite(dist)) or not np.allclose(dist, dist.T):
        raise ValueError('Distancias invalidas ou assimetricas')
    if not np.all(np.diag(dist) == 0) or np.any(dist[~np.eye(n, dtype=bool)] <= 0):
        raise ValueError('Distancias devem ser positivas entre circuitos distintos e zero na diagonal')

    datas = ler_csv(DATA / 'datas_2027.csv')
    if len(datas) != n or [int(r['posicao']) for r in datas] != list(range(1, n+1)):
        raise ValueError('Datas oficiais devem conter 24 posicoes em ordem')
    if [r['circuito_referencia'] for r in datas] != nomes:
        raise ValueError('A ordem dos circuitos difere da ordem do calendario oficial')
    for d in datas:
        date.fromisoformat(d['data_fim_referencia'])

    blocos: list[Bloco] = []
    bloco_por_posicao: list[int] = [-1] * n
    bloco_por_circuito: list[int] = [-1] * n
    inicio = 0
    for p in range(1, n + 1):
        if p == n or circuitos[p]['bloco_regional'] != circuitos[inicio]['bloco_regional']:
            b_id = len(blocos)
            ids = tuple(range(inicio, p))
            blocos.append(Bloco(b_id+1, circuitos[inicio]['bloco_regional'], inicio, p, ids))
            for k in range(inicio, p):
                bloco_por_posicao[k] = b_id
                bloco_por_circuito[k] = b_id
            inicio = p

    normais = {}
    for r in ler_csv(DATA / 'normais_climaticas.csv'):
        chave = (r['circuito'], int(r['mes']))
        if r['circuito'] not in nomes or not 1 <= chave[1] <= 12 or chave in normais:
            raise ValueError(f'Linha duplicada ou invalida nas normais climaticas: {chave}')
        float(r['temperatura_maxima_media_c'])
        normais[chave] = r

    ajustes = {}
    for r in ler_csv(DATA / 'ajustes_climaticos.csv'):
        chave = (r['circuito'], int(r['posicao']))
        if r['circuito'] not in nomes or not 1 <= chave[1] <= n or chave in ajustes:
            raise ValueError(f'Ajuste climatico invalido ou duplicado: {chave}')
        if r['permitido'].strip() not in ('0', '1'):
            raise ValueError(f'permitido deve ser 0 ou 1: {chave}')
        if r['peso_clima'].strip() and not 1 <= int(r['peso_clima']) <= 5:
            raise ValueError(f'peso_clima fora de 1 a 5: {chave}')
        ajustes[chave] = r

    eventos: dict[str, list[EventoCultural]] = {nome: [] for nome in nomes}
    for r in ler_csv(DATA / 'eventos_culturais.csv'):
        nome = r['circuito']
        if nome not in eventos or not r['nome_evento'].strip() or not r['fonte'].strip():
            raise ValueError(f'Evento cultural com circuito, nome ou fonte invalida: {r}')
        inicio, fim = date.fromisoformat(r['inicio']), date.fromisoformat(r['fim'])
        if fim < inicio:
            raise ValueError(f'Evento cultural com datas invertidas: {r}')
        eventos[nome].append(EventoCultural(nome, r['nome_evento'], inicio, fim,
                            r['fonte'], r['status_confirmacao'], r['observacao']))

    ajustes_culturais = {}
    for r in ler_csv(DATA / 'ajustes_culturais.csv'):
        chave = (r['circuito'], int(r['posicao']))
        if r['circuito'] not in nomes or not 1 <= chave[1] <= n or chave in ajustes_culturais:
            raise ValueError(f'Ajuste cultural invalido ou duplicado: {chave}')
        if r['permitido'].strip() not in ('0', '1'):
            raise ValueError(f'permitido cultural deve ser 0 ou 1: {chave}')
        if r['peso_cultura'].strip() and not 1 <= int(r['peso_cultura']) <= 5:
            raise ValueError(f'Nota cultural fora de 1-5: {chave}')
        if r['permitido'].strip() == '0' and (not r['justificativa'].strip() or not r['fonte'].strip()):
            raise ValueError(f'Veto cultural precisa de justificativa e fonte: {chave}')
        ajustes_culturais[chave] = r

    return Instancia(circuitos, nomes, dist, datas, blocos, bloco_por_posicao,
                     bloco_por_circuito, normais, ajustes, eventos, ajustes_culturais)


def avaliar_clima(inst: Instancia, circuito: int, pos: int, limiar_temp: float | None) -> Clima:
    """Dados datados por posicao; falta de dados = NAO AVALIADO, nunca 'seguro'."""
    nome = inst.nomes[circuito]
    mes = date.fromisoformat(inst.datas[pos]['data_fim_referencia']).month
    row = inst.normais.get((nome, mes))
    tx = float(row['temperatura_maxima_media_c']) if row else None
    peso = grau_temperatura(tx) if tx is not None else None
    permitido = (limiar_temp is None or tx is None or tx < limiar_temp)
    origem = 'NORMAL CLIMATOLOGICA / REGRA EXPLORATORIA' if row else 'NAO AVALIADO'
    fonte = row['fonte'] if row else ''
    justificativa = ('Nota calculada apenas pela maxima media mensal; '
                     + row['observacao']) if row else 'Sem normal mensal cadastrada para este circuito/mes'
    if (nome, pos + 1) in inst.ajustes:
        a = inst.ajustes[(nome, pos + 1)]
        if a['peso_clima'].strip():
            peso = int(a['peso_clima'])
        permitido = permitido and a['permitido'].strip() == '1'
        origem = 'AJUSTE MANUAL - HIPOTESE'
        fonte = a['fonte']
        justificativa = a['justificativa']
    return Clima(peso, permitido, tx, origem, fonte, justificativa)


def avaliar_cultura(inst: Instancia, circuito: int, pos: int) -> Cultura:
    """Proximidade temporal a evento documentado, NAO impacto operacional comprovado.

    Escala EXPERIMENTAL: sobreposicao -> 5, 1-3d -> 4, 4-7d -> 3,
    8-14d -> 2, >=15d -> 1. Nao cadastrado -> NAO AVALIADO.
    Penalizar a proximidade NAO significa proibir a realizacao.
    """
    nome = inst.nomes[circuito]
    ini = date.fromisoformat(inst.datas[pos]['data_inicio_referencia'])
    fim = date.fromisoformat(inst.datas[pos]['data_fim_referencia'])
    lista = inst.eventos_culturais.get(nome, [])
    if not lista:
        resultado = Cultura(None, True, '', None, 'NAO AVALIADO', '',
                            'Nao ha evento cultural cadastrado para este circuito; nao significa baixo risco')
    else:
        candidatos = []
        for evento in lista:
            gap = ((evento.inicio - fim).days if fim < evento.inicio
                   else (ini - evento.fim).days if evento.fim < ini else 0)
            nota = 5 if gap == 0 else 4 if gap <= 3 else 3 if gap <= 7 else 2 if gap <= 14 else 1
            candidatos.append((nota, -gap, evento, gap))
        _, _, mais_relevante, gap = max(candidatos, key=lambda x: (x[0], x[1]))
        nota = max(x[0] for x in candidatos)
        resultado = Cultura(nota, True, mais_relevante.nome, gap,
                 'PROXIMIDADE DE EVENTO - HIPOTESE EXPERIMENTAL' +
                 (' / DATA PROVISORIA' if 'provis' in mais_relevante.status.lower() else ''),
                 mais_relevante.fonte,
                 f'Proximidade de {gap} dia(s). {mais_relevante.observacao} '
                 'A escala e uma hipotese de analise, nao um veto ou regra da FIA.')
    chave = (nome, pos+1)
    if chave in inst.ajustes_culturais:
        a = inst.ajustes_culturais[chave]
        nota = int(a['peso_cultura']) if a['peso_cultura'].strip() else resultado.peso
        resultado = Cultura(nota, resultado.permitido and a['permitido']=='1',
               resultado.evento, resultado.distancia_dias,
               'AJUSTE MANUAL CULTURAL', a['fonte'] or resultado.fonte,
               a['justificativa'] or resultado.justificativa)
    return resultado


def construir_avaliacoes(inst: Instancia, limiar_temp: float | None):
    clima = {(i,p): avaliar_clima(inst, i, p, limiar_temp)
             for p in range(len(inst.nomes)) for i in inst.candidatos(p)}
    cultura = {(i,p): avaliar_cultura(inst, i, p)
               for p in range(len(inst.nomes)) for i in inst.candidatos(p)}
    return clima, cultura


def indicadores(inst: Instancia, ordem: list[int], clima: dict[tuple[int,int], Clima], cultura: dict[tuple[int,int], Cultura]):
    if len(ordem) != len(inst.nomes) or set(ordem) != set(range(len(inst.nomes))):
        raise ValueError('Rota deve visitar cada circuito exatamente uma vez')
    if any(inst.bloco_por_circuito[ordem[p]] != inst.bloco_por_posicao[p] for p in range(len(ordem))):
        raise ValueError('A rota modificou a estrutura de blocos originais')
    km = float(sum(inst.dist[a,b] for a,b in zip(ordem, ordem[1:])))
    total_interno = 0.0
    total_conexoes = 0.0
    transicoes = []
    for p, (a,b) in enumerate(zip(ordem, ordem[1:])):
        if inst.bloco_por_posicao[p] == inst.bloco_por_posicao[p+1]:
            total_interno += inst.dist[a,b]
        else:
            total_conexoes += inst.dist[a,b]
            transicoes.append({'de': inst.nomes[a], 'para': inst.nomes[b],
                               'km': int(inst.dist[a,b]),
                               'bloco_origem': inst.blocos[inst.bloco_por_posicao[p]].numero,
                               'bloco_destino': inst.blocos[inst.bloco_por_posicao[p+1]].numero})
    pontos = sum((clima[(i,p)].peso - 1) for p,i in enumerate(ordem)
                 if clima[(i,p)].peso is not None)
    conhecidos = sum(clima[(i,p)].peso is not None for p,i in enumerate(ordem))
    proibidos = [(p,i) for p,i in enumerate(ordem) if not clima[(i,p)].permitido]
    pontos_cultura = sum(cultura[(i,p)].peso-1 for p,i in enumerate(ordem)
                         if cultura[(i,p)].peso is not None)
    cultura_conhecidos = sum(cultura[(i,p)].peso is not None for p,i in enumerate(ordem))
    cultura_vetos = sum(not cultura[(i,p)].permitido for p,i in enumerate(ordem))
    return {'distancia_total_km': round(km,2),
            'distancia_interna_blocos_km': round(total_interno,2),
            'distancia_entre_blocos_km': round(total_conexoes,2),
            'mudancas_de_bloco': len(transicoes),
            'pontuacao_clima_somente_cobertura': int(pontos),
            'circuitos_com_avaliacao_climatica': int(conhecidos),
            'circuitos_sem_avaliacao_climatica': len(ordem) - int(conhecidos),
            'atribuicoes_em_veto': len(proibidos),
            'pontuacao_cultura_somente_cobertura': int(pontos_cultura),
            'circuitos_com_avaliacao_cultural': int(cultura_conhecidos),
            'circuitos_sem_avaliacao_cultural': len(ordem)-int(cultura_conhecidos),
            'vetos_culturais_violados': cultura_vetos,
            'transicoes': transicoes}


def resolver(
    inst: Instancia,
    clima: dict[tuple[int,int], Clima],
    cultura: dict[tuple[int,int], Cultura],
    peso_clima_km: float,
    peso_cultura_km: float,
    fixar_extremos: bool,
    tempo_limite: float,
    gap: float,
) -> tuple[list[int], dict]:
    """PLIM de atribuicao ordenada com variaveis de transicao.

    x_(i,p): circuito i ocupa o slot p;
    y_(p,i,j): circuito i no slot p, seguido de j no slot p+1.
    Custo = distancia_ij * y + lambda_clima * (nota_clima-1) * x
            + lambda_cultura * (nota_cultura-1) * x; NOTA ausente = nao avaliada.
    A elegibilidade x_(i,p) limita cada circuito ao seu BLOCO ORIGINAL.
    """
    n = len(inst.nomes)
    elegiveis: dict[int,list[int]] = {}
    for p in range(n):
        elegiveis[p] = [i for i in inst.candidatos(p)
                        if clima[(i,p)].permitido and cultura[(i,p)].permitido and
                        (not fixar_extremos or p not in (0,n-1) or i == p)]
        if not elegiveis[p]:
            raise ValueError(f'Slot {p+1} sem circuitos elegiveis; reduza vetos climaticos')
    for i in range(n):
        if not any(i in elegiveis[p] for p in range(n)):
            raise ValueError(f'Circuito {inst.nomes[i]} sem datas elegiveis')

    xvars: list[tuple[int,int]] = [(i,p) for p in range(n) for i in elegiveis[p]]
    xindex = {x:k for k,x in enumerate(xvars)}
    yvars: list[tuple[int,int,int]] = [(p,i,j) for p in range(n-1)
               for i in elegiveis[p] for j in elegiveis[p+1] if i != j]
    yindex = {y:len(xvars)+k for k,y in enumerate(yvars)}
    nvars = len(xvars)+len(yvars)
    custo = np.zeros(nvars)
    for (i,p), k in xindex.items():
        nota = clima[(i,p)].peso
        nota_cultura = cultura[(i,p)].peso
        custo[k] = (peso_clima_km*(nota-1) if nota is not None else 0.0) + \
                   (peso_cultura_km*(nota_cultura-1) if nota_cultura is not None else 0.0)
    for (p,i,j), k in yindex.items():
        custo[k] = inst.dist[i,j]

    r_idx=[];c_idx=[];coef=[];lower=[];upper=[]
    def add(terms, lo, hi):
        r = len(lower)
        for col, val in terms:
            if abs(val) > 1e-12:
                r_idx.append(r);c_idx.append(col);coef.append(val)
        lower.append(lo);upper.append(hi)

    # Cada circuito em exatamente uma posicao do seu bloco.
    for i in range(n):
        add([(k,1) for (ci,p),k in xindex.items() if ci == i],1,1)
    # Cada posicao tem exatamente um circuito.
    for p in range(n):
        add([(xindex[(i,p)],1) for i in elegiveis[p]],1,1)
    # Transicoes exatamente coerentes com a atribuicao x nos slots adjacentes.
    # Nao existem arcos entre posicoes nao consecutivas.
    for p in range(n-1):
        for i in elegiveis[p]:
            add([(yindex[(p,i,j)],1) for j in elegiveis[p+1] if (p,i,j) in yindex]
                + [(xindex[(i,p)],-1)],0,0)
        for j in elegiveis[p+1]:
            add([(yindex[(p,i,j)],1) for i in elegiveis[p] if (p,i,j) in yindex]
                + [(xindex[(j,p+1)],-1)],0,0)

    A = coo_matrix((coef,(r_idx,c_idx)),shape=(len(lower),nvars)).tocsr()
    sol = milp(c=custo, integrality=np.ones(nvars,dtype=np.uint8),
               bounds=Bounds(np.zeros(nvars),np.ones(nvars)),
               constraints=LinearConstraint(A,lower,upper),
               options={'time_limit':tempo_limite,'mip_rel_gap':gap,'presolve':True})
    if sol.x is None:
        raise RuntimeError(f'Nao houve solucao viavel: {sol.message}. '
                           'Revise limiares climaticos e vetos manuais.')
    ordem=[]
    for p in range(n):
        selecionados=[i for i in elegiveis[p] if sol.x[xindex[(i,p)]]>0.5]
        if len(selecionados)!=1:
            raise RuntimeError(f'Solver retornou atribuicao invalida na posicao {p+1}')
        ordem.append(selecionados[0])
    if len(set(ordem))!=n:
        raise RuntimeError('Solucao repetiu circuito')
    if any(not clima[(i,p)].permitido or not cultura[(i,p)].permitido
           for p,i in enumerate(ordem)):
        raise RuntimeError('Solucao violou veto climatico ou cultural')
    info={'status':int(sol.status),'mensagem':str(sol.message),
          'gap':float(getattr(sol,'mip_gap',float('nan'))),
          'limite_inferior':float(getattr(sol,'mip_dual_bound',float('nan'))),
          'nos':int(getattr(sol,'mip_node_count',0)),
          'variaveis':nvars,'restricoes':len(lower),
          'solucao_dentro_tolerancia':bool(sol.status==0),
          'otimo_global_comprovado':bool(sol.status==0 and
                                        float(getattr(sol,'mip_gap',math.inf))<1e-8)}
    return ordem,info


def relatorio_linhas(inst, ordem, clima, cultura):
    linhas=[]
    for p,i in enumerate(ordem):
        c=clima[(i,p)]
        h=cultura[(i,p)]
        ant=ordem[p-1] if p else None
        linhas.append({'posicao':p+1,
           'inicio_da_etapa':inst.datas[p]['data_inicio_referencia'],
           'fim_da_etapa':inst.datas[p]['data_fim_referencia'],
           'bloco_id':inst.blocos[inst.bloco_por_posicao[p]].numero,
           'bloco_regional':inst.blocos[inst.bloco_por_posicao[p]].nome,
           'circuito':inst.nomes[i],
           'sprint_do_circuito_na_referencia':inst.datas[i]['sprint_referencia'],
           'sprint_original_do_slot':inst.datas[p]['sprint_referencia'],
           'km_desde_etapa_anterior':int(inst.dist[ant,i]) if ant is not None else 0,
           'trecho_entre_blocos':int(ant is not None and
             inst.bloco_por_posicao[p]!=inst.bloco_por_posicao[p-1]),
           'temperatura_maxima_media_mes_c': '' if c.tx_media is None else c.tx_media,
           'peso_climatico': '' if c.peso is None else c.peso,
           'tipo_evidencia_clima':c.origem,
           'permitido_clima':int(c.permitido),
           'fonte_clima':c.fonte,
           'nota_clima':c.justificativa,
           'peso_cultural':'' if h.peso is None else h.peso,
           'evento_cultural':h.evento,
           'distancia_evento_dias':'' if h.distancia_dias is None else h.distancia_dias,
           'tipo_evidencia_cultura':h.origem,
           'permitido_cultura':int(h.permitido),
           'fonte_cultura':h.fonte,
           'nota_cultura':h.justificativa})
    return linhas


def exportar_tabela_elegibilidade(inst, clima, cultura, saida):
    linhas=[]
    for p in range(len(inst.nomes)):
        for i in inst.candidatos(p):
            c=clima[(i,p)]
            h=cultura[(i,p)]
            linhas.append({'posicao':p+1,
                'data_da_corrida':inst.datas[p]['data_fim_referencia'],
                'bloco':inst.blocos[inst.bloco_por_posicao[p]].numero,
                'circuito':inst.nomes[i],
                'permitido':int(c.permitido),
                'temperatura_maxima_media_c':'' if c.tx_media is None else c.tx_media,
                'nota_clima':'' if c.peso is None else c.peso,
                'evidencia':c.origem, 'fonte':c.fonte,
                'justificativa':c.justificativa,
                'nota_cultura':'' if h.peso is None else h.peso,
                'permitido_cultura':int(h.permitido),
                'evento_cultural':h.evento,
                'distancia_evento_dias':'' if h.distancia_dias is None else h.distancia_dias,
                'origem_cultura':h.origem,
                'fonte_cultura':h.fonte,
                'justificativa_cultura':h.justificativa})
    salvar_csv(saida / 'elegibilidade_climatica_cultural.csv', linhas)


def main():
    parser = argparse.ArgumentParser(description='TCC F1 2027 v6: blocos fixos, clima, cultura e logistica')
    parser.add_argument('--peso-clima-km', type=float, default=1000., help='Lambda climatico: km equivalentes/ponto')
    parser.add_argument('--peso-cultura-km', type=float, default=1000., help='Lambda cultural: km equivalentes/ponto')
    parser.add_argument('--limiar-temp', type=float, default=30., help='Veto climatico experimental para TX media >= limiar; use 99 para desativar')
    parser.add_argument('--fixar-extremos', action='store_true', help='Sakhir primeiro e Yas Island ultimo')
    parser.add_argument('--tempo-limite', type=float, default=90., help='Limite por cenario, em segundos')
    parser.add_argument('--gap', type=float, default=.001, help='Gap relativo alvo; .001=0.1%%')
    parser.add_argument('--saida', type=Path, default=ROOT/'resultados'/'principal')
    parser.add_argument('--logistica', action='store_true', help='Ativa a camada logistica v5 mantendo os oito blocos')
    parser.add_argument('--habilitar-ferrovia', action='store_true', help='Habilita o piloto ferroviario Miami->Montreal de 2026 como HIPOTESE de 2027')
    parser.add_argument('--buffer-dias', type=float, default=None, help='Sobrescreve dias de reserva da planilha logistica para testar robustez (ex.: .5)')
    args = parser.parse_args()
    if any(not math.isfinite(v) for v in [args.peso_clima_km, args.peso_cultura_km, args.limiar_temp, args.gap, args.tempo_limite]) or args.peso_clima_km < 0 or args.peso_cultura_km < 0 or not 0<=args.gap<1 or args.tempo_limite<=0:
        parser.error('Pesos finitos e nao negativos; 0<=gap<1; tempo >0.')
    if args.buffer_dias is not None and (not math.isfinite(args.buffer_dias) or args.buffer_dias < 0):
        parser.error('O buffer logistico deve ser finito e nao negativo')
    inst = carregar_instancia()
    clima, cultura = construir_avaliacoes(inst, args.limiar_temp)
    if args.logistica:
        from executar_v6 import executar_v6
        executar_v6(inst,clima,cultura,args,DATA,salvar_csv,indicadores,relatorio_linhas)
        return
    saida=args.saida.resolve();saida.mkdir(parents=True, exist_ok=True)
    exportar_tabela_elegibilidade(inst, clima, cultura, saida)
    blocos=[{'bloco':b.numero, 'regiao':b.nome, 'primeiro_slot':b.inicio+1, 'ultimo_slot':b.fim,
         'circuitos_originais':' | '.join(inst.nomes[i] for i in b.circuitos)} for b in inst.blocos]
    salvar_csv(saida/'blocos_preservados.csv', blocos)
    ref = list(range(len(inst.nomes)))
    base = indicadores(inst, ref, clima, cultura)
    cenarios={
        'distancia_somente':(0.,0.),
        'distancia_clima':(args.peso_clima_km,0.),
        'distancia_clima_cultura':(args.peso_clima_km,args.peso_cultura_km),
    }
    comparacao=[{
         'cenario':'referencia_da_planilha', 'km_total':base['distancia_total_km'],
         'km_internos':base['distancia_interna_blocos_km'], 'km_entre_blocos':base['distancia_entre_blocos_km'],
         'transicoes':base['mudancas_de_bloco'], 'pontos_clima':base['pontuacao_clima_somente_cobertura'],
         'pontos_cultura':base['pontuacao_cultura_somente_cobertura'],
         'cobertura_clima':base['circuitos_com_avaliacao_climatica'],
         'cobertura_cultura':base['circuitos_com_avaliacao_cultural'],
         'vetos_clima':base['atribuicoes_em_veto'], 'vetos_cultura':base['vetos_culturais_violados'],
         'lambda_clima':0,'lambda_cultura':0,'gap_solver':'','status_solver':'calendario_referencia'}]
    for nome,(pc,pu) in cenarios.items():
        ordem,info = resolver(inst,clima,cultura,pc,pu,args.fixar_extremos,args.tempo_limite,args.gap)
        dados = indicadores(inst,ordem,clima,cultura)
        salvar_csv(saida/nome/'calendario.csv',relatorio_linhas(inst,ordem,clima,cultura))
        (saida/nome/'resumo.json').write_text(json.dumps({
           'cenario':nome,'lambda_clima':pc,'lambda_cultura':pu,
           'limiar_temp':args.limiar_temp,'fixar_extremos':args.fixar_extremos,
           'dados':dados,'solver':info,'ordem':[inst.nomes[i] for i in ordem],
           'observacao':'Notas culturais e climaticas exploratorias, sem inferencia de CO2e'},
           indent=2,ensure_ascii=False),encoding='utf-8')
        comparacao.append({'cenario':nome,'km_total':dados['distancia_total_km'],
          'km_internos':dados['distancia_interna_blocos_km'],
          'km_entre_blocos':dados['distancia_entre_blocos_km'],
          'transicoes':dados['mudancas_de_bloco'],
          'pontos_clima':dados['pontuacao_clima_somente_cobertura'],
          'pontos_cultura':dados['pontuacao_cultura_somente_cobertura'],
          'cobertura_clima':dados['circuitos_com_avaliacao_climatica'],
          'cobertura_cultura':dados['circuitos_com_avaliacao_cultural'],
          'vetos_clima':dados['atribuicoes_em_veto'],'vetos_cultura':dados['vetos_culturais_violados'],
          'lambda_clima':pc,'lambda_cultura':pu,
          'gap_solver':info['gap'],'status_solver':info['status']})
    salvar_csv(saida/'comparacao_cenarios.csv',comparacao)
    print('=== F1 TCC v4 - BLOCOS FIXOS + CLIMA + CULTURA ===',flush=True)
    print(f'{len(inst.blocos)} blocos, {len(inst.blocos)-1} fronteiras entre blocos preservadas',flush=True)
    for row in comparacao:
        print(f"{row['cenario']:<27}: {row['km_total']:>9,.0f} km | dentro {row['km_internos']:>8,.0f} | entre {row['km_entre_blocos']:>8,.0f} | clima {row['pontos_clima']:>2} | cultura {row['pontos_cultura']:>2}",flush=True)
    print('Limites de temperatura e notas culturais sao EXPLORATORIOS, nao vetos oficiais.',flush=True)
    print('Dados incompletos nao significam risco zero; km economizados nao sao CO2e.',flush=True)
    print(f'Saida: {saida}',flush=True)


if __name__ == '__main__':
    main()
