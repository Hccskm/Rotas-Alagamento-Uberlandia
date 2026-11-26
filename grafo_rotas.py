#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Construcao do grafo e roteamento de menor periculosidade (versao NetworkX).
==========================================================================
Dados Base: instancia_rotas_OFICINA.csv

Modelo
------
  Cada linha do CSV e uma aresta dirigida ID_Origem -> ID_Destino,
  com atributo Distancia_Metros.
  O campo Indice_Periculosidade e um PESO DO NO (a esquina): o mesmo
  valor se repete em todas as arestas que saem de um no.
  A metrica Frequencia_Acidentes (arquivo de localizacao) e IGNORADA.

Peso de periculosidade de uma ligacao A -> B
--------------------------------------------
  Usa-se a periculosidade do no de DESTINO B (a esquina alcancada ao
  percorrer a ligacao). Convencao usual: o custo de "entrar" numa
  esquina perigosa recai sobre quem chega nela.

Tres funcoes de custo:
  w_dist   = dist                          -> menor caminho (so distancia)
  w_peric  = peric_dest * dist             -> menor exposicao ao perigo
  w_combo  = dist * (1 + alpha*peric_dest) -> equilibrio distancia x perigo

Este modulo tambem exporta os CSVs do grafo e o mapa geral da cidade.
"""

import os
import csv
import networkx as nx   # cria o grafo e roteia; usa Dijkstra internamente


# --------------------------------------------------------------------- #
#  1. Leitura do CSV e construcao do grafo
# --------------------------------------------------------------------- #
def construir_grafo(caminho_csv, alpha=1.0):
    """Le a instancia de rotas e devolve um networkx.DiGraph.
       alpha: fator de penalizacao de periculosidade no custo combinado
       (alpha=0 ignora perigo; alpha alto evita perigo a quase qualquer custo)."""
    node_lat, node_lon, node_peric, node_street = {}, {}, {}, {}
    arestas = []

    with open(caminho_csv, newline='', encoding='utf-8') as f:
        leitor = csv.reader(f)
        next(leitor)  # cabecalho
        for lin in leitor:
            try:
                oid = int(float(lin[0]))
                did = int(float(lin[6]))
                lat = float(lin[3])
                lon = float(lin[4])
                peric = float(lin[5])
                dist = float(lin[7])
            except (ValueError, IndexError):
                continue

            # Mantem so coordenadas plausiveis de Uberlandia.
            # (descarta as ~44 linhas corrompidas com endereco no lugar da lat.)
            if -20 < lat < -18 and -49 < lon < -48:
                node_lat[oid] = lat
                node_lon[oid] = lon
                node_peric[oid] = peric
                node_street[oid] = lin[2]

            if oid != did:                      # ignora self-loops (dist=0)
                arestas.append((oid, did, dist))

    G = nx.DiGraph()
    for nid in node_lat:
        G.add_node(nid,
                   lat=node_lat[nid], lon=node_lon[nid],
                   peric=node_peric[nid], street=node_street[nid])

    for o, d, dist in arestas:
        if o in node_lat and d in node_lat:
            p = node_peric[d]                   # periculosidade do DESTINO
            G.add_edge(o, d,
                       dist=dist,
                       peric=p,
                       w_dist=dist,
                       w_peric=p * dist,
                       w_combo=dist * (1.0 + alpha * p))
    return G


# --------------------------------------------------------------------- #
#  2. Roteamento
# --------------------------------------------------------------------- #
def melhor_caminho(G, origem, destino, criterio='w_combo'):
    """Dijkstra (via networkx) sobre o criterio escolhido.
       criterio in {'w_dist', 'w_peric', 'w_combo'}."""
    return nx.shortest_path(G, origem, destino, weight=criterio)


def resumo_caminho(G, caminho):
    """Devolve dict com distancia total, periculosidade acumulada e pico."""
    dist = sum(G[caminho[i]][caminho[i + 1]]['dist']
               for i in range(len(caminho) - 1))
    peric = sum(G[caminho[i]][caminho[i + 1]]['peric']
                for i in range(len(caminho) - 1))
    peric_max = max((G[caminho[i]][caminho[i + 1]]['peric']
                     for i in range(len(caminho) - 1)), default=0)
    return {
        'saltos': len(caminho) - 1,
        'distancia_m': round(dist, 1),
        'periculosidade_total': round(peric, 1),
        'periculosidade_max': round(peric_max, 1),
    }


# --------------------------------------------------------------------- #
#  3. Exportar os CSVs do grafo (nos e arestas)
# --------------------------------------------------------------------- #
def exportar_csvs(G, pasta):
    """Salva grafo_nos.csv e grafo_arestas.csv na pasta indicada."""
    nos = os.path.join(pasta, 'grafo_nos.csv')
    ares = os.path.join(pasta, 'grafo_arestas.csv')
    with open(nos, 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['id', 'logradouro', 'latitude', 'longitude', 'indice_periculosidade'])
        for n, d in G.nodes(data=True):
            w.writerow([n, d.get('street', ''), d['lat'], d['lon'], d['peric']])
    with open(ares, 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['origem', 'destino', 'distancia_m', 'periculosidade_ligacao'])
        for u, v, d in G.edges(data=True):
            w.writerow([u, v, d['dist'], d['peric']])
    print(f'CSV salvo em {os.path.abspath(nos)}')
    print(f'CSV salvo em {os.path.abspath(ares)}')
    return nos, ares


# --------------------------------------------------------------------- #
#  4. Mapa geral da cidade (grafo + indice de periculosidade)
# --------------------------------------------------------------------- #
def mapa_cidade(G, saida):
    """Desenha toda a malha viaria colorida pela periculosidade das ligacoes."""
    import numpy as np
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection
    import matplotlib.colors as mcolors

    segs, cols = [], []
    for u, v, d in G.edges(data=True):
        segs.append([(G.nodes[u]['lon'], G.nodes[u]['lat']),
                     (G.nodes[v]['lon'], G.nodes[v]['lat'])])
        cols.append(d['peric'])
    cols = np.array(cols)
    order = np.argsort(cols)
    segs = [segs[i] for i in order]
    cols = cols[order]

    fig, ax = plt.subplots(figsize=(13, 13))
    lc = LineCollection(segs, array=cols, cmap='YlOrRd',
                        linewidths=0.4 + 2.0 * (cols / max(cols.max(), 1)),
                        norm=mcolors.PowerNorm(0.4, vmin=0, vmax=cols.max()))
    ax.add_collection(lc)
    ax.autoscale()
    ax.set_aspect('equal')
    ax.set_title('Malha viaria de Uberlandia - Indice de Periculosidade por ligacao',
                 fontsize=13, fontweight='bold')
    ax.set_xlabel('Longitude')
    ax.set_ylabel('Latitude')
    cb = plt.colorbar(lc, ax=ax, shrink=0.6)
    cb.set_label('Indice de Periculosidade')
    fig.tight_layout()
    fig.savefig(saida, dpi=110, bbox_inches='tight')
    plt.close(fig)
    print(f'Mapa salvo em {os.path.abspath(saida)}')


# --------------------------------------------------------------------- #
#  5. Demonstracao
# --------------------------------------------------------------------- #
if __name__ == '__main__':
    from rotas_com_sentido import caminho_csv   # localizacao automatica do CSV
    G = construir_grafo(caminho_csv, alpha=1.0)
    print(f'Grafo: {G.number_of_nodes()} nos, {G.number_of_edges()} arestas')

    nos = list(G.nodes())
    origem, destino = nos[0], nos[5000]
    print(f'\nOrigem  {origem}: {G.nodes[origem]["street"]}')
    print(f'Destino {destino}: {G.nodes[destino]["street"]}\n')

    for crit, nome in [('w_dist', 'Menor distancia'),
                       ('w_peric', 'Menor periculosidade'),
                       ('w_combo', 'Combinado (alpha=1)')]:
        cam = melhor_caminho(G, origem, destino, crit)
        r = resumo_caminho(G, cam)
        print(f'{nome:22s} | saltos={r["saltos"]:3d} | '
              f'dist={r["distancia_m"]:9.1f} m | '
              f'peric_total={r["periculosidade_total"]:7.1f} | '
              f'peric_max={r["periculosidade_max"]:5.1f}')
