#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Testes unitarios e integracao leve da camada logistica v6."""
from __future__ import annotations

from copy import deepcopy
from otimizar_tcc import DATA, carregar_instancia, construir_avaliacoes, indicadores
from modelo_logistico import (carregar_logistica,avaliar_arco,gerar_arcos,
                              resolver_logistica,indicadores_logisticos,auditar_referencia)


def executar():
    inst=carregar_instancia(); base=carregar_logistica(inst,DATA)
    clima,cultura=construir_avaliacoes(inst,30.)
    assert [len(b.circuitos) for b in inst.blocos]==[2,3,2,8,2,1,4,2]
    assert indicadores(inst,list(range(24)),clima,cultura)['distancia_total_km']==116001
    ref,linhas=auditar_referencia(inst,base)
    assert len(linhas)==23
    assert all(a.viavel for a in ref), [(x['origem'],x['destino']) for x in linhas if not x['viavel_algum_modal']]
    m=inst.nomes.index('Melbourne (Australia)');s=inst.nomes.index('Suzuka (Japan)')
    assert not avaliar_arco(inst,base,2,m,s,'rodoviario').viavel
    assert avaliar_arco(inst,base,2,m,s,'aereo').viavel
    mi=inst.nomes.index('Miami (USA)');mo=inst.nomes.index('Montreal (Canada)')
    assert avaliar_arco(inst,base,5,mi,mo,'rodoviario').viavel
    assert avaliar_arco(inst,base,5,mi,mo,'ferroviario').viavel
    # Ferrovia nao ativa por padrao, apesar de um piloto ter ocorrido em 2026.
    eleg,ok,nok=gerar_arcos(inst,base,clima,cultura,False,False)
    assert all(a.modal!='ferroviario' for a in ok)
    assert len(nok)>len(ok)>0
    # Tornar o parametro de buffer maior nao pode criar novos arcos viaveis.
    bb=deepcopy(base);bb.parametros['dias_buffer']=2.0
    _,ok2,_=gerar_arcos(inst,bb,clima,cultura,False,False)
    assert len(ok2)<=len(ok)
    ordem,arcos,info,_=resolver_logistica(inst,clima,cultura,base,1000,1000,False,False,30,.01)
    ind=indicadores(inst,ordem,clima,cultura)
    ilog=indicadores_logisticos(arcos)
    assert ind['mudancas_de_bloco']==7
    assert len(set(ordem))==24 and len(arcos)==23
    assert ilog['transicoes_logisticas']==23
    assert ilog['transicoes_aereas']+ilog['transicoes_rodoviarias']+ilog['transicoes_ferroviarias']==23
    assert ilog['folga_minima_dias']>=0
    assert ind['distancia_total_km']<116001
    esperado=ind['distancia_total_km']+1000*ind['pontuacao_clima_somente_cobertura']+1000*ind['pontuacao_cultura_somente_cobertura']
    assert abs(info['funcao_objetivo_km_equivalentes']-esperado)<0.01, (info,esperado)
    assert info['status_solver'] in [0,1]
    print('TESTES v6: OK (24 circuitos / 8 blocos / 23 arcos / modais + prazos)',flush=True)
    print(f"Distancia {ind['distancia_total_km']:,.0f} km, "
          f"aereo {ilog['transicoes_aereas']}, folga minima {ilog['folga_minima_dias']} dias")

if __name__=='__main__':executar()
