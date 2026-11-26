#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Comparacao de diferentes valores de alpha
=========================================
Instancia: instancia_rotas_OFICINA.csv

Roda o itinerario  Casa -> UFU -> Hospital Madrecor -> Casa  com varios
valores de alpha, usando SEMPRE a politica permissiva e o criterio
combinado. Serve para enxergar como o peso do perigo (alpha) muda a rota.

Pontos (4, com 3 pernas):
    Casa      -> no 1723 (Av. Paes Leme, junto a Praca Frei Egidio)
    UFU       -> no 1810
    Hospital  -> no 1350 (Hospital Madrecor)

Lembrete da formula do custo de cada trecho:
    peso = distancia * (1 + alpha * periculosidade)

  alpha = 0    -> ignora o perigo (caminho mais curto puro)
  alpha baixo  -> aceita algum risco para encurtar
  alpha alto   -> foge do perigo quase a qualquer custo de distancia

Gera, na pasta "Resultados":
  - alpha_tabela.csv          (numeros de cada alpha, por perna e total)
  - alpha_tradeoff.png        (distancia total x risco total por alpha)
  - alpha_mapa_<perna>.png    (as rotas de cada alpha, uma imagem por perna)

Depende de: rotas_com_sentido.py e o CSV, na mesma pasta.
"""

import os
import csv
import re
import argparse
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
import matplotlib.colors as mcolors

from rotas_com_sentido import (encontrar_csv, construir_grafo, dijkstra, resumo)

# Pontos do itinerario -------------------------------------------------- #
CASA = 1723
UFU = 1810
HOSP = 1350

# Cada item: (rotulo, no_origem, no_destino). Ordem = ordem das pernas.
ITINERARIO = [
    ("Casa -> UFU", CASA, UFU),
    ("UFU -> Hospital", UFU, HOSP),
    ("Hospital -> Casa", HOSP, CASA),
]

# Marcadores dos pontos nos mapas
PONTOS = {CASA: '*', UFU: 'o', HOSP: 's'}

# Valores de alpha a comparar (inclui um decimal, 0.1, 5, 10 e outros) --- #
ALPHAS = [0, 0.1, 0.5, 1, 2, 5, 10, 50]

POLITICA = 'permissiva'


# --------------------------------------------------------------------- #
#  Fundo do mapa: malha colorida pela periculosidade das arestas
# --------------------------------------------------------------------- #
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
        alpha=0.4, zorder=1))


def _marca(ax, info, nid, marcador):
    ax.scatter([info[nid]['lon']], [info[nid]['lat']], s=170, marker=marcador,
               c='black', ec='white', lw=1.5, zorder=20)


# --------------------------------------------------------------------- #
#  Mapa de uma perna: uma cor por alpha
# --------------------------------------------------------------------- #
def mapa_perna(adj, info, ori, dst, alphas, titulo, saida):
    cores = plt.cm.viridis(np.linspace(0, 0.92, len(alphas)))
    fig, ax = plt.subplots(figsize=(13, 13))
    _fundo(ax, adj, info)
    # desenha do maior alpha para o menor, para o curto (mais comum) ficar por cima
    for a, cor in sorted(zip(alphas, cores), key=lambda t: -t[0]):
        cam, _ = dijkstra(adj, ori, dst, 'combo', a)
        if cam is None:
            continue
        r = resumo(adj, info, cam)
        xs = [info[n]['lon'] for n in cam]
        ys = [info[n]['lat'] for n in cam]
        ax.plot(xs, ys, color=cor, lw=2.8, alpha=0.85, zorder=5,
                label=f"alpha={a}: {r['distancia_m']/1000:.1f} km | risco {r['periculosidade_total']:.0f}")
    _marca(ax, info, ori, PONTOS.get(ori, 'o'))
    _marca(ax, info, dst, PONTOS.get(dst, 's'))
    ax.autoscale(); ax.set_aspect('equal')
    ax.set_title(titulo, fontsize=13, fontweight='bold')
    ax.set_xlabel('Longitude'); ax.set_ylabel('Latitude')
    # ordena a legenda por alpha crescente
    h, l = ax.get_legend_handles_labels()
    ordem = sorted(range(len(l)), key=lambda i: float(l[i].split('=')[1].split(':')[0]))
    ax.legend([h[i] for i in ordem], [l[i] for i in ordem],
              loc='lower left', fontsize=9, framealpha=0.95)
    fig.tight_layout()
    fig.savefig(saida, dpi=115, bbox_inches='tight')
    plt.close(fig)
    print(f'Mapa salvo em {os.path.abspath(saida)}')


# --------------------------------------------------------------------- #
#  Grafico de trade-off: distancia total x risco total por alpha
# --------------------------------------------------------------------- #
def grafico_tradeoff(linhas, saida):
    alphas = [x['alpha'] for x in linhas]
    dist = [x['dist_total'] / 1000 for x in linhas]
    risco = [x['risco_total'] for x in linhas]

    fig, ax1 = plt.subplots(figsize=(11, 7))
    cor_d, cor_r = '#313695', '#d73027'

    ax1.set_xlabel('alpha (peso do perigo)')
    ax1.set_ylabel('Distancia total do itinerario (km)', color=cor_d)
    ax1.plot(alphas, dist, 'o-', color=cor_d, lw=2, label='distancia')
    ax1.tick_params(axis='y', labelcolor=cor_d)
    ax1.set_xscale('symlog', linthresh=0.1)
    ax1.set_xticks(alphas)
    ax1.set_xticklabels([str(a) for a in alphas])

    ax2 = ax1.twinx()
    ax2.set_ylabel('Risco total acumulado', color=cor_r)
    ax2.plot(alphas, risco, 's--', color=cor_r, lw=2, label='risco')
    ax2.tick_params(axis='y', labelcolor=cor_r)

    ax1.set_title('Efeito do alpha no itinerario Casa -> UFU -> Hospital -> Casa\n'
                  '(politica permissiva) - distancia sobe, risco cai',
                  fontsize=13, fontweight='bold')
    for a, d in zip(alphas, dist):
        ax1.annotate(f'{d:.1f}', (a, d), textcoords='offset points',
                     xytext=(0, 8), fontsize=8, color=cor_d, ha='center')
    fig.tight_layout()
    fig.savefig(saida, dpi=120, bbox_inches='tight')
    plt.close(fig)
    print(f'Grafico salvo em {os.path.abspath(saida)}')


# --------------------------------------------------------------------- #
#  Tabela numerica em CSV (uma coluna de dist/risco/pico por perna)
# --------------------------------------------------------------------- #
def salvar_tabela(linhas, saida):
    cab = ['alpha']
    for (nome, _, _) in ITINERARIO:
        slug = re.sub(r'[^0-9a-zA-Z]+', '_', nome).strip('_')
        cab += [f'{slug}_dist_m', f'{slug}_risco', f'{slug}_pico']
    cab += ['dist_total_m', 'risco_total']

    with open(saida, 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(cab)
        for x in linhas:
            linha = [x['alpha']]
            for r in x['pernas']:
                if r is None:
                    linha += ['', '', '']
                else:
                    linha += [r['distancia_m'], r['periculosidade_total'], r['periculosidade_max']]
            linha += [round(x['dist_total'], 1), round(x['risco_total'], 1)]
            w.writerow(linha)
    print(f'Tabela salva em {os.path.abspath(saida)}')


# --------------------------------------------------------------------- #
def main():
    ap = argparse.ArgumentParser(
        description='Compara varios valores de alpha no itinerario de 4 pontos (politica permissiva).')
    ap.add_argument('csv', nargs='?', default=None)
    ap.add_argument('--alphas', type=float, nargs='+', default=None,
                    help='lista de valores de alpha (padrao: 0 0.1 0.5 1 2 5 10 50)')
    args = ap.parse_args()

    csv_path = args.csv if args.csv else encontrar_csv()
    if not os.path.isfile(csv_path):
        print(f'ERRO: nao encontrei o CSV em {csv_path}')
        print('Coloque instancia_rotas_OFICINA.csv na mesma pasta dos scripts.')
        return

    alphas = args.alphas if args.alphas else ALPHAS

    base = os.path.dirname(os.path.abspath(csv_path))
    pasta = os.path.join(base, 'Resultados')
    os.makedirs(pasta, exist_ok=True)
    print(f'CSV: {csv_path}')
    print(f'Politica: {POLITICA} | alphas: {alphas}')
    print(f'Salvando em: {pasta}\n')

    # O grafo (adjacencia) nao depende de alpha; alpha entra so no peso do Dijkstra.
    adj, info = construir_grafo(csv_path, politica=POLITICA)

    # Relatorio + coleta dos numeros
    print('=' * 72)
    print('EFEITO DO ALPHA - itinerario Casa -> UFU -> Hospital -> Casa (permissiva)')
    print('=' * 72)

    linhas = []
    for a in alphas:
        pernas_r = []
        dist_total = risco_total = 0.0
        print(f'\nalpha = {a}')
        for nome, ori, dst in ITINERARIO:
            cam, _ = dijkstra(adj, ori, dst, 'combo', a)
            r = resumo(adj, info, cam) if cam else None
            pernas_r.append(r)
            if r:
                dist_total += r['distancia_m']
                risco_total += r['periculosidade_total']
                print(f'  {nome:20s} | dist={r["distancia_m"]:9.1f} m | '
                      f'risco={r["periculosidade_total"]:7.1f} | pico={r["periculosidade_max"]:5.1f}')
            else:
                print(f'  {nome:20s} | SEM ROTA')
        print(f'  {"TOTAL":20s} | dist={dist_total:9.1f} m | risco={risco_total:7.1f}')
        linhas.append({'alpha': a, 'pernas': pernas_r,
                       'dist_total': dist_total, 'risco_total': risco_total})
    print('\n' + '-' * 72 + '\n')

    # Saidas
    salvar_tabela(linhas, os.path.join(pasta, 'alpha_tabela.csv'))
    grafico_tradeoff(linhas, os.path.join(pasta, 'alpha_tradeoff.png'))
    for nome, ori, dst in ITINERARIO:
        slug = re.sub(r'[^0-9a-zA-Z]+', '_', nome).strip('_')
        mapa_perna(adj, info, ori, dst, alphas,
                   f'Efeito do alpha - {nome} (permissiva)',
                   os.path.join(pasta, f'alpha_mapa_{slug}.png'))

    print(f'\nPronto. Arquivos em: {pasta}')


if __name__ == '__main__':
    main()
