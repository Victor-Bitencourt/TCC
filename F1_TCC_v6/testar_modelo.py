#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Testes de regressao e de consistencia do projeto F1 2027 v4."""
from __future__ import annotations

import tempfile
from pathlib import Path
from unittest.mock import patch

from otimizar_tcc import (carregar_instancia, construir_avaliacoes, indicadores,
                          avaliar_cultura, resolver, salvar_csv)


def testar():
    inst=carregar_instancia()
    assert len(inst.nomes)==24
    assert len(inst.blocos)==8
    assert [len(b.circuitos) for b in inst.blocos]==[2,3,2,8,2,1,4,2]
    for p in range(24):
        assert all(inst.bloco_por_circuito[i]==inst.bloco_por_posicao[p] for i in inst.candidatos(p))
    clima,cultura=construir_avaliacoes(inst,30.)
    ref=indicadores(inst,list(range(24)),clima,cultura)
    assert ref['distancia_total_km']==116001
    assert ref['distancia_interna_blocos_km']==41881
    assert ref['distancia_entre_blocos_km']==74120
    assert ref['mudancas_de_bloco']==7
    assert ref['circuitos_com_avaliacao_cultural']==14
    assert ref['circuitos_com_avaliacao_climatica']==4

    # Importante: notas variam com a DATA, nao so com o circuito.
    bh=inst.nomes.index('Sakhir (Bahrain)')
    assert cultura[bh,0].peso==5 and cultura[bh,1].peso==3
    mex=inst.nomes.index('Mexico City (Mexico)')
    assert cultura[mex,19].peso==4 and cultura[mex,21].peso==1
    yas=inst.nomes.index('Yas Island (Abu Dhabi)')
    assert cultura[yas,22].peso==5 and cultura[yas,23].peso==3

    # Primeiro teste real: distancia, com vetos climaticos e culturais identicos aos demais.
    ordem, info=resolver(inst,clima,cultura,0,0,False,40.,.002)
    ind=indicadores(inst,ordem,clima,cultura)
    assert len(set(ordem))==24
    assert ind['mudancas_de_bloco']==7
    assert ind['distancia_total_km']<=116001
    assert ind['atribuicoes_em_veto']==0 and ind['vetos_culturais_violados']==0
    assert info['status']==0 or info['status']==1  # status 1 somente com rota viavel
    # Comparacao clima+cultura: a distancia pode aumentar, mas blocos nao mudam.
    ordem2, info2=resolver(inst,clima,cultura,1000,1000,False,40.,.002)
    ind2=indicadores(inst,ordem2,clima,cultura)
    assert ind2['mudancas_de_bloco']==7
    assert ind2['distancia_total_km']<=116001
    assert len(set(ordem2))==24
    assert ind2['vetos_culturais_violados']==0 and ind2['atribuicoes_em_veto']==0

    print('TODOS OS TESTES PASSARAM')
    print('24 circuitos, oito blocos, sete conexoes, calendario original 116001 km.')
    print(f'PCV por blocos (clima+cultura elegiveis): {ind["distancia_total_km"]:.0f} km.')
    print(f'Penalizacao climatica+cultural experimental: {ind2["distancia_total_km"]:.0f} km.')

if __name__=='__main__':
    testar()
