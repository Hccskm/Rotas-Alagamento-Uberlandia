#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Comparacao da ROTA COMPLETA por alpha
=====================================
Itinerario Casa -> UFU -> Hospital -> Casa (3 pernas), politica permissiva.
Desenha, num unico mapa, a rota completa para tres valores de alpha:

    alpha = 0     -> menor distancia possivel      (VERMELHO)
    alpha = 0.1   -> combinado                      (AZUL)
    alpha = 1     -> caminho seguro                 (VERDE)

Salva em "Resultados/comparacao_rota_alpha.png".
Depende de: rotas_com_sentido.py e o CSV, na mesma pasta.
"""

import os
import argparse
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
import matplotlib.colors as mcolors

from rotas_com_sentido import encontrar_csv, construir_grafo, dijkstra, resumo

CASA = 1723
UFU = 1810
HOSP = 1350
ITINERARIO = [("Casa -> UFU", CASA, UFU),
              ("UFU -> Hospital", UFU, HOSP),
              ("Hospital -> Casa", HOSP, CASA)]
PONTOS = {CASA: ('Casa (1723)', '*'), UFU: ('UFU (1810)', 'o'), HOSP: ('Hospital (1350)', 's')}

# (alpha, rotulo, cor)
CASOS = [(0.0, 'Menor distancia (alpha=0)', '#d62728'),
         (0.1, 'Combinado (alpha=0.1)', '#1f4fd8'),
         (1.0, 'Caminho seguro (alpha=1)', '#1a9850')]

POLITICA = 'permissiva'


def _fundo(ax, adj, info):
    segs, cols = [], []
    for u in adj:
        for (v, dist, peric) in adj[u]:
            if u in info and v in info:
                segs.append([(info[u]['lon'], info[u]['lat']),
                             (info[v]['lon'], info[v]['lat'])])
                cols.append(peric)
    cols = np.array(cols)
    order = np.argsort(cols)
    segs = [segs[i] for i in order]
    cols = cols[order]
    ax.add_collection(LineCollection(
        segs, array=cols, cmap='Reds',
        linewidths=0.3 + 1.2 * (cols / max(cols.max(), 1)),
        norm=mcolors.PowerNorm(0.4, vmin=0, vmax=cols.max()),
        alpha=0.35, zorder=1))


def rota_completa(adj, info, alpha):
    """Concatena as 3 pernas e soma distancia e risco."""
    caminho_total = []
    dist_total = risco_total = 0.0
    for _, ori, dst in ITINERARIO:
        cam, _ = dijkstra(adj, ori, dst, 'combo', alpha)
        if cam is None:
            return None, 0, 0
        if caminho_total and caminho_total[-1] == cam[0]:
            caminho_total.extend(cam[1:])
        else:
            caminho_total.extend(cam)
        r = resumo(adj, info, cam)
        dist_total += r['distancia_m']
        risco_total += r['periculosidade_total']
    return caminho_total, dist_total, risco_total


def main():
    ap = argparse.ArgumentParser(description='Compara a rota completa para 3 alphas.')
    ap.add_argument('csv', nargs='?', default=None)
    args = ap.parse_args()

    csv_path = args.csv if args.csv else encontrar_csv()
    if not os.path.isfile(csv_path):
        print(f'ERRO: nao encontrei o CSV em {csv_path}')
        return

    base = os.path.dirname(os.path.abspath(csv_path))
    pasta = os.path.join(base, 'Resultados')
    os.makedirs(pasta, exist_ok=True)

    adj, info = construir_grafo(csv_path, politica=POLITICA)

    fig, ax = plt.subplots(figsize=(13, 13))
    _fundo(ax, adj, info)

    # desenha do mais seguro (mais longo) para o mais curto, para o curto ficar por cima
    for alpha, rotulo, cor in sorted(CASOS, key=lambda t: -t[0]):
        cam, dist_total, risco_total = rota_completa(adj, info, alpha)
        if cam is None:
            continue
        xs = [info[n]['lon'] for n in cam]
        ys = [info[n]['lat'] for n in cam]
        ax.plot(xs, ys, color=cor, lw=3.0, alpha=0.9, zorder=5,
                label=f"{rotulo}: {dist_total/1000:.1f} km | risco {risco_total:.0f}")

    for nid, (rot, mk) in PONTOS.items():
        ax.scatter([info[nid]['lon']], [info[nid]['lat']], s=200, marker=mk,
                   c='black', ec='white', lw=1.6, zorder=20)
        ax.annotate(rot, (info[nid]['lon'], info[nid]['lat']),
                    textcoords="offset points", xytext=(9, 9),
                    fontsize=11, fontweight='bold',
                    bbox=dict(boxstyle='round,pad=0.25', fc='white', ec='gray', alpha=0.85))

    ax.autoscale(); ax.set_aspect('equal')
    ax.set_title('Rota completa Casa -> UFU -> Hospital -> Casa por alpha\n'
                 '(politica permissiva, respeitando o sentido das vias)',
                 fontsize=13, fontweight='bold')
    ax.set_xlabel('Longitude'); ax.set_ylabel('Latitude')
    # legenda ordenada por alpha crescente
    h, l = ax.get_legend_handles_labels()
    ordem = sorted(range(len(l)), key=lambda i: float(l[i].split('alpha=')[1].split(')')[0]))
    ax.legend([h[i] for i in ordem], [l[i] for i in ordem],
              loc='lower left', fontsize=10, framealpha=0.95)

    saida = os.path.join(pasta, 'comparacao_rota_alpha.png')
    fig.tight_layout()
    fig.savefig(saida, dpi=115, bbox_inches='tight')
    plt.close(fig)
    print(f'Mapa salvo em {os.path.abspath(saida)}')

    # resumo no terminal
    print('\nRota completa por alpha (permissiva):')
    for alpha, rotulo, _ in CASOS:
        _, d, r = rota_completa(adj, info, alpha)
        print(f'  alpha={alpha:<4} | dist total={d/1000:6.1f} km | risco total={r:7.0f}')


if __name__ == '__main__':
    main()
