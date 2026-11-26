#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Mapa de periculosidade com zoom na regiao do itinerario
=======================================================
Versao aproximada do mapa_periculosidade_magma.png do poster, mostrando so
a regiao do estudo de caso (o mesmo enquadramento das figuras das rotas,
comparacao_rotas_setas_crop.png e rota_segura_setas_crop.png), com os 3
pontos de interesse: Casa (Praca Frei Egidio), UFU (Santa Monica) e
Hospital Madrecor.

Mesmo estilo do mapa original:
  - escala magma invertida, do salmao (#fa7d5e, sem risco) ao preto
    (#000004, risco maximo), a mesma da barra "Baixo risco / Alto risco"
    do poster
  - ruas mais perigosas tambem mais grossas
  - sem eixos, fundo branco, sem barra de cores (o poster ja tem a escala)
  - sem as ligacoes com "final bugado" (ver rota_segura_setas.py)

Os rotulos dos pontos ficam onde cobrem menos ruas de risco.

Gera na pasta "Resultados" (ao lado do CSV):
  - mapa_periculosidade_zoom.png

NAO altera nenhum dos outros scripts. Depende de rotas_com_sentido.py,
rota_segura_setas.py e do CSV, todos na mesma pasta.
"""

import os
import argparse
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
import matplotlib.colors as mcolors

from rotas_com_sentido import encontrar_csv, construir_grafo
import rota_segura_setas as base     # correcao do bug, pontos, rotulos, enquadramento

# --------------------------------------------------------------------- #
#  Estilo (o mesmo de mapa_periculosidade_magma.png)
# --------------------------------------------------------------------- #
MAGMA_INICIO = 0.727       # posicao da escala magma para risco zero (salmao #fa7d5e)
MAGMA_FIM = 0.0            # posicao para o risco maximo (preto #000004)
GAMA = 0.4                 # PowerNorm: realca as diferencas entre riscos baixos
LARG_MIN = 0.4             # espessura das ruas sem risco (pt, no mapa original)
LARG_EXTRA = 2.5           # espessura adicional no risco maximo (pt, no mapa original)
# Multiplica as espessuras. 1.2 = mesma "grossura" visual do mapa original quando
# as duas imagens aparecem com a mesma largura no poster (esta figura tem 8,3 pol
# de largura e a original 7,1 pol). Valores maiores imitam um zoom literal (1.67).
ESCALA_LARGURA = 1.2
RISCO_OBSTACULO = 1.0      # ruas com risco >= isso sao evitadas pelos rotulos


def escala_magma():
    return mcolors.LinearSegmentedColormap.from_list(
        'magma_poster', plt.cm.magma(np.linspace(MAGMA_INICIO, MAGMA_FIM, 256)))


def desenhar_malha(ax, adj, info):
    """Malha viaria colorida e engrossada pela periculosidade."""
    segs, cols = [], []
    for u in adj:
        for (v, dist, peric) in adj[u]:
            segs.append([(info[u]['lon'], info[u]['lat']),
                         (info[v]['lon'], info[v]['lat'])])
            cols.append(peric)
    cols = np.array(cols)
    ordem = np.argsort(cols)                 # as mais perigosas por cima
    segs = [segs[i] for i in ordem]
    cols = cols[ordem]
    vmax = max(cols.max(), 1)
    ax.add_collection(LineCollection(
        segs, array=cols, cmap=escala_magma(),
        norm=mcolors.PowerNorm(GAMA, vmin=0, vmax=vmax),
        linewidths=ESCALA_LARGURA * (LARG_MIN + LARG_EXTRA * cols / vmax),
        capstyle='round', zorder=1))
    # ruas de risco viram obstaculos para os rotulos
    for s, c in zip(segs, cols):
        if c >= RISCO_OBSTACULO:
            (x0, y0), (x1, y1) = s
            base.registrar_obstaculo(ax, [x0, x1], [y0, y1])


def figura_zoom(adj, info, saida, escala=3):
    larg_pol = base.RECORTE_PX[0] / base.RECORTE_DPI_BASE
    alt_pol = base.RECORTE_PX[1] / base.RECORTE_DPI_BASE
    fig = plt.figure(figsize=(larg_pol, alt_pol), facecolor='white')
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(*base.RECORTE_LON); ax.set_ylim(*base.RECORTE_LAT)
    ax.set_aspect('equal', adjustable='datalim')
    ax.set_axis_off()
    desenhar_malha(ax, adj, info)
    # UFU com o rotulo colado ao ponto, abaixo e a direita (como nas outras figuras)
    base._marcar_pontos(ax, info, fixos={base.UFU: (9, -9, 'left', 'top')})
    fig.savefig(saida, dpi=base.RECORTE_DPI_BASE * escala, facecolor='white')
    plt.close(fig)
    print(f'Mapa salvo em {os.path.abspath(saida)}')


def main():
    ap = argparse.ArgumentParser(
        description='Mapa de periculosidade com zoom na regiao do itinerario.')
    ap.add_argument('csv', nargs='?', default=None)
    ap.add_argument('--escala', type=int, default=3,
                    help='multiplicador de resolucao (padrao: 3 = 2868x2040 px)')
    args = ap.parse_args()

    csv_path = args.csv if args.csv else encontrar_csv()
    if not os.path.isfile(csv_path):
        print(f'ERRO: nao encontrei o CSV em {csv_path}')
        return
    pasta = os.path.join(os.path.dirname(os.path.abspath(csv_path)), 'Resultados')
    os.makedirs(pasta, exist_ok=True)

    adj, info = construir_grafo(base.csv_compativel(csv_path), politica=base.POLITICA)
    adj, n_bug = base.remover_ligacoes_bugadas(adj, info)
    print(f'Ligacoes com final bugado removidas: {n_bug}')
    figura_zoom(adj, info, os.path.join(pasta, 'mapa_periculosidade_zoom.png'), escala=args.escala)


if __name__ == '__main__':
    main()
