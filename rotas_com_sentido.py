#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Roteamento de menor periculosidade RESPEITANDO O SENTIDO DAS VIAS
=================================================================
Banco de Dados: instancia_rotas_OFICINA.csv

O grafo e DIRIGIDO: uma linha  A -> B  do CSV significa "e permitido ir
de A para B". O Dijkstra abaixo so percorre arestas de SAIDA de cada no,
entao nunca trafega na contramao: o sentido e respeitado por construcao.

Sentido e o problema das "nao confirmadas"
------------------------------------------
* mao DUPLA  -> existem  A -> B  e  B -> A  (andar nos dois sentidos e OK).
* sem reciproca -> NAO confirmavel: pode ser mao unica real OU lacuna de
  dados (o sentido de volta nao foi cadastrado).

Duas POLITICAS para lidar com as ligacoes sem reciproca:
  Conservadora (padrao): usa o grafo como esta. Nunca anda no sentido
        nao cadastrado. Mais segura (respeita a mao), mas pode bloquear
        rotas por causa de lacunas.
  Permissiva: libera o sentido de volta APENAS nas ligacoes
        classificadas como "provavel lacuna" (ligacao isolada numa rua
        que, no geral, e de mao dupla). As que "aparentam mao unica"
        (rua majoritariamente unidirecional) continuam num sentido so.

Algoritmo
---------
Dijkstra classico com fila de prioridade (heapq). Valido porque todos os
pesos sao nao-negativos (distancia >= 0, periculosidade >= 0).

Portabilidade
-------------
O CSV e localizado automaticamente: procura o arquivo ao lado deste
script e depois na pasta atual. Basta manter os 3 .py e o CSV juntos.
"""

import csv
import os
import heapq
import argparse
from collections import defaultdict

LIMIAR_RECIP = 0.5   # limiar de reciprocidade da rua (ver politica permissiva)

_AQUI = os.path.dirname(os.path.abspath(__file__))


# --------------------------------------------------------------------- #
#  0. Localizacao automatica do CSV (funciona em qualquer PC)
# --------------------------------------------------------------------- #
def encontrar_csv(nome="instancia_rotas_OFICINA.csv"):
    """Procura o CSV ao lado deste script e na pasta atual.
       Devolve o primeiro que existir; se nenhum existir, devolve o
       caminho ao lado do script (o erro de abertura fica claro)."""
    candidatos = [
        os.path.join(_AQUI, nome),
        os.path.join(os.getcwd(), nome),
        nome,
    ]
    for c in candidatos:
        if os.path.isfile(c):
            return c
    return os.path.join(_AQUI, nome)


caminho_csv = encontrar_csv()


# --------------------------------------------------------------------- #
#  1. Leitura + construcao do grafo (dict de adjacencia)
# --------------------------------------------------------------------- #
def construir_grafo(caminho_csv, alpha=1.0, politica='conservadora'):
    """Devolve:
       adj   : dict  no -> lista de (vizinho, dist, peric_dest)
       info  : dict  no -> {'lat','lon','peric','rua'}
    """
    node_lat, node_lon, node_peric, node_rua = {}, {}, {}, {}
    arestas = set()     # (origem, destino) dirigidas, cruas
    dist_de = {}        # (o,d) -> distancia

    with open(caminho_csv, newline='', encoding='utf-8') as f:
        leitor = csv.reader(f)
        next(leitor)
        for lin in leitor:
            try:
                o = int(float(lin[0]))
                d = int(float(lin[6]))
                lat = float(lin[3])
                lon = float(lin[4])
                peric = float(lin[5])
                dist = float(lin[7])
            except (ValueError, IndexError):
                continue
            node_rua[o] = lin[2]
            if -20 < lat < -18 and -49 < lon < -48:
                node_lat[o] = lat
                node_lon[o] = lon
                node_peric[o] = peric
            if o != d:
                arestas.add((o, d))
                dist_de[(o, d)] = dist

    # fracao de reciprocas por rua (para a politica permissiva)
    tot = defaultdict(int)
    rec = defaultdict(int)
    for (o, d) in arestas:
        r = node_rua.get(o, '?')
        tot[r] += 1
        if (d, o) in arestas:
            rec[r] += 1
    frac = {r: rec[r] / tot[r] for r in tot}

    def eh_provavel_lacuna(o, d):
        # sem reciproca e a rua e, no geral, de mao dupla
        return (d, o) not in arestas and frac.get(node_rua.get(o, '?'), 0.0) >= LIMIAR_RECIP

    # montar adjacencia respeitando o sentido
    adj = defaultdict(list)
    for (o, d) in arestas:
        if o in node_lat and d in node_lat:
            adj[o].append((d, dist_de[(o, d)], node_peric[d]))
            # politica permissiva: libera a volta so nas provaveis lacunas
            if politica == 'permissiva' and eh_provavel_lacuna(o, d):
                adj[d].append((o, dist_de[(o, d)], node_peric[o]))

    info = {n: {'lat': node_lat[n], 'lon': node_lon[n],
                'peric': node_peric[n], 'rua': node_rua.get(n, '')}
            for n in node_lat}
    return adj, info


# --------------------------------------------------------------------- #
#  1b. Classificacao do sentido das vias (para o mapa de sentidos)
# --------------------------------------------------------------------- #
def classificar_sentido(caminho_csv, politica='conservadora', limiar=LIMIAR_RECIP):
    """Classifica cada ligacao fisica (par de esquinas) em:
         'dupla'            -> mao dupla CONFIRMADA (existe A->B e B->A)
         'aparenta_unica'   -> nao confirmada, rua majoritariamente unidirecional
         'provavel_lacuna'  -> nao confirmada, ligacao isolada numa rua de mao dupla
       Na politica 'permissiva', as 'provavel_lacuna' viram 'dupla'
       (pois o sentido de volta foi liberado para o roteamento).
       Devolve lista de (lon1, lat1, lon2, lat2, classe).
    """
    arestas = set()
    node_rua = {}
    coord = {}
    with open(caminho_csv, newline='', encoding='utf-8') as f:
        leitor = csv.reader(f)
        next(leitor)
        for lin in leitor:
            try:
                o = int(float(lin[0]))
                d = int(float(lin[6]))
                lat = float(lin[3])
                lon = float(lin[4])
            except (ValueError, IndexError):
                continue
            node_rua[o] = lin[2]
            if -20 < lat < -18 and -49 < lon < -48:
                coord[o] = (lat, lon)
            if o != d:
                arestas.add((o, d))

    tot = defaultdict(int)
    rec = defaultdict(int)
    for (o, d) in arestas:
        r = node_rua.get(o, '?')
        tot[r] += 1
        if (d, o) in arestas:
            rec[r] += 1
    frac = {r: rec[r] / tot[r] for r in tot}

    segmentos = []
    vistos = set()
    for (o, d) in arestas:
        chave = frozenset((o, d))
        if chave in vistos:
            continue
        vistos.add(chave)
        if o not in coord or d not in coord:
            continue
        if (d, o) in arestas:
            classe = 'dupla'
        else:
            f = frac.get(node_rua.get(o, '?'), 0.0)
            classe = 'provavel_lacuna' if f >= limiar else 'aparenta_unica'
            if politica == 'permissiva' and classe == 'provavel_lacuna':
                classe = 'dupla'
        (lat1, lon1) = coord[o]
        (lat2, lon2) = coord[d]
        segmentos.append((lon1, lat1, lon2, lat2, classe))
    return segmentos


# --------------------------------------------------------------------- #
#  2. Dijkstra (implementacao propria, com heapq)
# --------------------------------------------------------------------- #
def peso_aresta(dist, peric, criterio, alpha):
    if criterio == 'dist':
        return dist
    if criterio == 'peric':
        return peric * dist          # exposicao ao perigo ao longo da aresta
    if criterio == 'combo':
        return dist * (1.0 + alpha * peric)
    raise ValueError('criterio invalido: use dist | peric | combo')


def dijkstra(adj, origem, destino, criterio='combo', alpha=1.0):
    """Menor caminho de 'origem' a 'destino' segundo o criterio.
       So percorre arestas de saida => respeita o sentido das vias.
       Devolve (caminho, custo) ou (None, inf) se nao houver rota.
    """
    dist_ac = {origem: 0.0}          # custo acumulado ate cada no
    ant = {origem: None}             # predecessor (para refazer o caminho)
    visto = set()
    heap = [(0.0, origem)]           # (custo, no)

    while heap:
        custo, u = heapq.heappop(heap)
        if u in visto:
            continue
        visto.add(u)
        if u == destino:
            break
        for (v, dist, peric) in adj.get(u, ()):
            if v in visto:
                continue
            novo = custo + peso_aresta(dist, peric, criterio, alpha)
            if novo < dist_ac.get(v, float('inf')):
                dist_ac[v] = novo
                ant[v] = u
                heapq.heappush(heap, (novo, v))

    if destino not in ant:
        return None, float('inf')

    caminho = []
    x = destino
    while x is not None:
        caminho.append(x)
        x = ant[x]
    caminho.reverse()
    return caminho, dist_ac[destino]


# --------------------------------------------------------------------- #
#  3. Resumo de um caminho
# --------------------------------------------------------------------- #
def resumo(adj, info, caminho):
    if not caminho or len(caminho) < 2:
        return None
    dist_total = 0.0
    peric_total = 0.0
    peric_max = 0.0
    for i in range(len(caminho) - 1):
        u, v = caminho[i], caminho[i + 1]
        for (viz, dist, peric) in adj[u]:
            if viz == v:
                dist_total += dist
                peric_total += peric
                peric_max = max(peric_max, peric)
                break
    return {'saltos': len(caminho) - 1,
            'distancia_m': round(dist_total, 1),
            'periculosidade_total': round(peric_total, 1),
            'periculosidade_max': round(peric_max, 1)}


# --------------------------------------------------------------------- #
#  4. (Opcional) validacao contra o Dijkstra do NetworkX
# --------------------------------------------------------------------- #
def validar_networkx(adj, origem, destino, criterio, alpha):
    try:
        import networkx as nx
    except ImportError:
        return None
    G = nx.DiGraph()
    for u in adj:
        for (v, dist, peric) in adj[u]:
            G.add_edge(u, v, w=peso_aresta(dist, peric, criterio, alpha))
    if origem not in G or destino not in G:
        return None
    try:
        p = nx.shortest_path(G, origem, destino, weight='w')
        c = nx.shortest_path_length(G, origem, destino, weight='w')
        return p, c
    except nx.NetworkXNoPath:
        return None


# --------------------------------------------------------------------- #
#  5. Demonstracao
# --------------------------------------------------------------------- #
def main():
    ap = argparse.ArgumentParser(
        description='Roteamento de menor periculosidade respeitando o sentido das vias.')
    ap.add_argument('csv', nargs='?', default=caminho_csv)
    ap.add_argument('--origem', type=int, default=None)
    ap.add_argument('--destino', type=int, default=None)
    ap.add_argument('--criterio', choices=['dist', 'peric', 'combo'], default='combo')
    ap.add_argument('--alpha', type=float, default=1.0)
    ap.add_argument('--politica', choices=['conservadora', 'permissiva'],
                    default='conservadora')
    ap.add_argument('--validar', action='store_true',
                    help='compara o resultado com o Dijkstra do networkx')
    args = ap.parse_args()

    adj, info = construir_grafo(args.csv, alpha=args.alpha, politica=args.politica)
    nos = sorted(info)
    print(f'Grafo: {len(info)} nos | arestas dirigidas: {sum(len(v) for v in adj.values())}')
    print(f'Politica p/ ligacoes nao confirmadas: {args.politica}\n')

    origem = args.origem if args.origem is not None else nos[0]
    destino = args.destino if args.destino is not None else nos[5000]
    print(f'Origem  {origem}: {info[origem]["rua"]}')
    print(f'Destino {destino}: {info[destino]["rua"]}\n')

    if args.origem is not None or args.destino is not None:
        criterios = [(args.criterio,
                      {'dist': 'Menor distancia',
                       'peric': 'Menor periculosidade',
                       'combo': f'Combinado (alpha={args.alpha})'}[args.criterio])]
    else:
        criterios = [('dist', 'Menor distancia'),
                     ('peric', 'Menor periculosidade'),
                     ('combo', f'Combinado (alpha={args.alpha})')]

    for crit, nome in criterios:
        cam, custo = dijkstra(adj, origem, destino, crit, args.alpha)
        if cam is None:
            print(f'{nome:24s} | SEM ROTA (bloqueio por sentido)')
            continue
        r = resumo(adj, info, cam)
        print(f'{nome:24s} | saltos={r["saltos"]:3d} | '
              f'dist={r["distancia_m"]:9.1f} m | '
              f'peric_total={r["periculosidade_total"]:7.1f} | '
              f'peric_max={r["periculosidade_max"]:5.1f}')

        if args.validar:
            ref = validar_networkx(adj, origem, destino, crit, args.alpha)
            if ref is not None:
                _, custo_nx = ref
                ok = abs(custo - custo_nx) < 1e-6
                print(f'{"":24s}   validacao networkx: custo proprio={custo:.4f} '
                      f'| networkx={custo_nx:.4f} | {"IGUAL" if ok else "DIFERE"}')


if __name__ == '__main__':
    main()
