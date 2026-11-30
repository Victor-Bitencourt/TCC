# Guia de atualização do texto acadêmico após a devolutiva

Documento de apoio elaborado **somente com os comentários anotados no PDF** e com as alterações implementadas no código.

## Mudanças imprescindíveis

1. **Título**: deixar de prometer medição de emissões; sugestão: **Otimização de distâncias no calendário de 2027 da Fórmula 1 com restrições climáticas, culturais e logísticas**.
2. **Resumo/abstract**: declarar objetivo real (distância), método PLIM, resultados da versão 6 (116.001 km vs 91.655 km; 20,99%) e limitação (sem tCO2e medido). O orientador observou ausência de resultados e inconsistência entre objetivo e título (p. 1).
3. **Fundamentação**: resumir para o indispensável (p. 4), corrigir afirmação sobre Dantzig, Fulkerson e Johnson (p. 5), retirar figura de grafo genérico e 2-opt caso não usados/discutidos (pp. 5, 8).
4. **Documentação**: dizer exatamente como se construiu a matriz de distâncias e como se selecionaram notas e faixas; separar **critérios de criação própria** de fontes que oferecem dados (comentários pp. 9, 11, 13-16).
5. **Equações**: trocar a versão antiga com alpha_a Da pela equação com somatórios explícitos em `equacoes_latex.tex` (p. 17). Definir I, T, M, A_c, A_u, A_L e o domínio binário de x_it/y_ijtm.
6. **Sensibilidade**: usar comparação **um parâmetro por vez** (OAT), apresentada em duas tabelas/gráficos separados para clima e cultura, com o outro peso fixo; retirar a antiga grade bidimensional e qualquer resultado da penalização aérea.
7. **Logística**: modal funciona como filtro da viabilidade (prazos, corredores), não como componente penalizador da função objetivo.
8. **Legibilidade**: ampliar prints, acrescentar espaço antes/depois das figuras, explicar cada figura no corpo do texto (comentários pp. 18, 20, 23, 24).
9. **Resultados**: recalcular e substituir a tabela anterior que continha o cenário de 95.767 km com penalidade aérea; usar os novos resultados.
10. **Considerações finais**: reformular como contribuição técnica limitada à distância e apresentar AHP, quantificação CO2e, validação logística, cobertura meteorológica e outras melhorias como **propostas de futuros projetos de iniciação científica** (comentários p. 22).

## Questao de paginacao

Um comentario da p. 4 diz **"max 20pag"**, divergindo da meta anterior de 23 paginas. Isso precisa ser confirmado diretamente com o orientador; nao presumir que 23 continua sendo o limite valido.

## Equacoes e dominio

A funcao objetivo revisada e: min Z = D + lambda_c P_c + lambda_u P_u, com D calculado a partir dos arcos (incluindo o indice modal, mas sem custo modal adicional). Os conjuntos de atribuicoes avaliadas A_c e A_u impedem que a ausencia de dados climaticos/culturais seja descrita como nota 1 favoravel.

## Interpretacao dos modais

O modelo escolhe uma sequencia que respeita a existencia de pelo menos um modal viavel entre cada par de provas. O relatorio de modal e descritivo: quando ha mais de um modal possivel, o codigo mostra primeiro rodoviario, depois ferroviario e por ultimo aereo. Essa escolha nao faz parte da funcao objetivo. Nao inferir emissao de carbono dessa coluna.
