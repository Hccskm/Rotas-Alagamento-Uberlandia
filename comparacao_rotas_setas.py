#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Comparacao das 3 rotas com setas nos pontos de interesse
========================================================
Versao de comparar_rota_alpha.py no mesmo estilo de rota_segura_setas.py.
Itinerario Casa -> UFU -> Hospital -> Casa (3 pernas), politica permissiva,
uma rota completa para cada alpha:

    alpha = 0     -> menor distancia     (VERMELHO)
    alpha = 0.1   -> combinado           (AZUL)
    alpha = 1     -> caminho seguro      (VERDE)

Cada rota tem UMA cor so (ida e volta iguais, para nao poluir o mapa).
O sentido aparece em setas em chevron ( > ) junto de cada ponto de
interesse: uma seta SAINDO do ponto no inicio de cada perna e uma ENTRANDO
no fim. Se duas setas fossem cair uma sobre a outra, a segunda e empurrada
um pouco mais para longe do ponto, ao longo do proprio caminho.

Tambem traz as mudancas feitas em rota_segura_setas.py:
  - correcao das ligacoes com "final bugado" (roteamento e desenho)
  - fundo com as ruas sem risco visiveis em rosado claro
  - Casa como triangulo e rotulos com o nome dos lugares

Gera na pasta "Resultados" (ao lado do CSV):
  - comparacao_rotas_setas.png       mapa completo, com titulo, eixos e legenda
  - comparacao_rotas_setas_crop.png  mesmo enquadramento de comparacao_rotas_crop.png
                                     (sem eixos/titulo), em alta resolucao para o poster

NAO altera nenhum dos outros scripts. Depende de rotas_com_sentido.py,
rota_segura_setas.py e do CSV, todos na mesma pasta.
"""

import os
import argparse
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection
from matplotlib.lines import Line2D
from matplotlib.path import Path
import matplotlib.patheffects as pe

from rotas_com_sentido import encontrar_csv, construir_grafo, dijkstra, resumo
import rota_segura_setas as base     # fundo, correcao do bug, setas, pontos, recorte

# --------------------------------------------------------------------- #
#  Rotas comparadas: (alpha, nome, cor)  - mesmas cores do poster
# --------------------------------------------------------------------- #
CASOS = [(0.0, 'Menor distância', '#d62728'),
         (0.1, 'Combinado', '#1f4fd8'),
         (1.0, 'Caminho seguro', '#1a9850')]

ITINERARIO = [("Casa -> UFU", base.CASA, base.UFU),
              ("UFU -> Hospital", base.UFU, base.HOSP),
              ("Hospital -> Casa", base.HOSP, base.CASA)]

LINHA_ALPHA = 0.9          # leve transparencia das linhas (igual ao original)
DIST_MIN_SETAS = 16.0      # centros de setas mais proximos que isso = sobrepostas (pt)
SETA_DIST_MAX = 4.0        # ate quantas vezes SETA_DIST_PONTO a seta pode ser empurrada


# --------------------------------------------------------------------- #
#  Rotas
# --------------------------------------------------------------------- #
def calcular_rotas(adj, info):
    """Lista de (alpha, nome, cor, pernas, dist_total, risco_total);
       pernas = lista de caminhos (um por perna do itinerario)."""
    rotas = []
    for alpha, nome, cor in CASOS:
        pernas = []
        dist = risco = 0.0
        for _, ori, dst in ITINERARIO:
            cam, _ = dijkstra(adj, ori, dst, 'combo', alpha)
            if cam is None:
                raise RuntimeError(f'Sem rota {ori}->{dst} para alpha={alpha}')
            r = resumo(adj, info, cam)
            pernas.append(cam)
            dist += r['distancia_m']
            risco += r['periculosidade_total']
        rotas.append((alpha, nome, cor, pernas, dist, risco))
    return rotas


# --------------------------------------------------------------------- #
#  Desenho
# --------------------------------------------------------------------- #
def _posicao_livre(P, d_ponto, total, ocupadas, w=6.0):
    """Posicao s da seta perto de SETA_DIST_PONTO do ponto de interesse
       (d_ponto > 0: a partir do inicio; < 0: a partir do fim). Prefere um
       trecho reto, perto da distancia padrao e longe das setas ja colocadas."""
    D = abs(d_ponto)
    melhor = None
    for dist in np.arange(0.75, SETA_DIST_MAX + 1e-9, 0.05) * D:
        s = dist if d_ponto > 0 else total - dist
        a, _ = base._ao_longo(P, s - w)
        c, _ = base._ao_longo(P, s)
        b, _ = base._ao_longo(P, s + w)
        u, v = c - a, b - c
        nu, nv = np.hypot(*u), np.hypot(*v)
        curva = 0.0 if nu < 1e-9 or nv < 1e-9 else np.arccos(np.clip(u @ v / (nu * nv), -1, 1))
        colide = any(np.hypot(*(c - o)) < DIST_MIN_SETAS for o in ocupadas)
        # prioridade: nao colidir > trecho reto (ate ~20 graus) > perto do ponto
        nota = (colide, curva > 0.35, abs(dist - D) + 5.0 * curva)
        if melhor is None or nota < melhor[0]:
            melhor = (nota, s, c)
    return melhor[1], melhor[2]


def desenhar_rotas(ax, info, rotas):
    """Linhas das 3 rotas (cada uma com a sua cor) e as setas de saida e
       chegada de cada perna, na cor da rota."""
    k = base._pontos_por_grau(ax)
    lon0, lat0 = info[base.CASA]['lon'], info[base.CASA]['lat']
    forma = base._forma_seta()

    def em_pontos(cam):
        return np.array([((info[n]['lon'] - lon0) * k, (info[n]['lat'] - lat0) * k)
                         for n in cam])

    def para_dados(Q):
        return lon0 + Q[:, 0] / k, lat0 + Q[:, 1] / k

    # linhas: do mais seguro (mais longo) para o mais curto, que fica por cima
    for z, (alpha, nome, cor, pernas, _, _) in enumerate(sorted(rotas, key=lambda t: -t[0])):
        for cam in pernas:
            xs, ys = para_dados(em_pontos(cam))
            ax.plot(xs, ys, color=cor, lw=base.LINHA_LARG, alpha=LINHA_ALPHA,
                    zorder=5 + 0.1 * z, solid_capstyle='round', solid_joinstyle='round')
            base.registrar_obstaculo(ax, xs, ys)

    # setas: uma saindo e uma entrando em cada perna de cada rota
    ocupadas = []
    setas = {}
    for alpha, nome, cor, pernas, _, _ in rotas:
        for cam in pernas:
            P = em_pontos(cam)
            _, total = base._ao_longo(P, 0.0)
            for d_ponto in (base.SETA_DIST_PONTO, -base.SETA_DIST_PONTO):
                s, centro = _posicao_livre(P, d_ponto, total, ocupadas)
                ocupadas.append(centro)
                xs, ys = para_dados(base._seta_em(P, s, forma))
                setas.setdefault(cor, []).append(np.column_stack([xs, ys]))
                base.registrar_obstaculo(ax, xs, ys, seta=True)

    for cor, polys in setas.items():
        ax.add_collection(PolyCollection(
            polys, facecolors=cor, edgecolors='none', zorder=7,
            path_effects=[pe.Stroke(linewidth=2 * base.SETA_HALO, foreground='white',
                                    joinstyle='miter'),
                          pe.Normal()]))
    return sum(len(p) for p in setas.values())


def _legenda(ax, rotas, fontsize):
    """Legenda no canto superior esquerdo: linha com a seta no meio, uma por rota."""
    v = base._forma_seta()
    marcador = Path(np.vstack([v, v[:1]]), closed=True)
    alcas, textos = [], []
    for alpha, nome, cor, _, dist, risco in rotas:
        alcas.append(Line2D([], [], color=cor, lw=base.LINHA_LARG, marker=marcador,
                            markersize=13, markerfacecolor=cor,
                            markeredgecolor='white', markeredgewidth=0.8))
        textos.append(f'{nome}, alpha = {alpha:g}:  {dist/1000:.1f} km  |  risco {risco:.0f}')
    leg = ax.legend(alcas, textos, loc='upper left', numpoints=1, handlelength=3.2,
                    fontsize=fontsize, framealpha=0.95, borderpad=0.6)
    leg.set_zorder(30)
    return leg


# --------------------------------------------------------------------- #
#  Figura 1: mapa completo
# --------------------------------------------------------------------- #
def figura_completa(adj, info, rotas, saida, dpi=300):
    fig, ax = plt.subplots(figsize=(13, 13))
    base._fundo(ax, adj, info)
    ax.autoscale(); ax.set_aspect('equal')
    ax.set_title('Rota completa Casa -> UFU -> Hospital -> Casa para tres valores de alpha\n'
                 f'politica {base.POLITICA}, as setas indicam o sentido de saida e de chegada',
                 fontsize=13, fontweight='bold')
    ax.set_xlabel('Longitude'); ax.set_ylabel('Latitude')
    fig.tight_layout()                       # fixa a escala antes de medir em pontos
    n = desenhar_rotas(ax, info, rotas)
    base._marcar_pontos(ax, info)
    _legenda(ax, rotas, fontsize=10)
    fig.savefig(saida, dpi=dpi, bbox_inches='tight')
    plt.close(fig)
    print(f'Mapa salvo em {os.path.abspath(saida)}  ({n} setas)')


# --------------------------------------------------------------------- #
#  Figura 2: recorte do poster (mesmo enquadramento de comparacao_rotas_crop.png).
#  Sem legenda, como o original: no poster as cores sao explicadas pelos quadros.
# --------------------------------------------------------------------- #
def figura_recorte(adj, info, rotas, saida, escala=3):
    larg_pol = base.RECORTE_PX[0] / base.RECORTE_DPI_BASE
    alt_pol = base.RECORTE_PX[1] / base.RECORTE_DPI_BASE
    fig = plt.figure(figsize=(larg_pol, alt_pol), facecolor='white')
    ax = fig.add_axes([0, 0, 1, 1])
    base._fundo(ax, adj, info)
    ax.set_xlim(*base.RECORTE_LON); ax.set_ylim(*base.RECORTE_LAT)
    ax.set_aspect('equal', adjustable='datalim')
    ax.set_axis_off()
    n = desenhar_rotas(ax, info, rotas)
    base._marcar_pontos(ax, info)
    fig.savefig(saida, dpi=base.RECORTE_DPI_BASE * escala, facecolor='white')
    plt.close(fig)
    print(f'Recorte salvo em {os.path.abspath(saida)}  ({n} setas)')


# --------------------------------------------------------------------- #
def main():
    ap = argparse.ArgumentParser(
        description='Compara as rotas de 3 alphas, com setas nos pontos de interesse.')
    ap.add_argument('csv', nargs='?', default=None)
    ap.add_argument('--escala', type=int, default=3,
                    help='multiplicador de resolucao do recorte (padrao: 3 = 2868x2040 px)')
    args = ap.parse_args()

    csv_path = args.csv if args.csv else encontrar_csv()
    if not os.path.isfile(csv_path):
        print(f'ERRO: nao encontrei o CSV em {csv_path}')
        return

    pasta = os.path.join(os.path.dirname(os.path.abspath(csv_path)), 'Resultados')
    os.makedirs(pasta, exist_ok=True)

    adj, info = construir_grafo(base.csv_compativel(csv_path), politica=base.POLITICA)
    adj, n_bug = base.remover_ligacoes_bugadas(adj, info)
    print(f'Ligacoes com final bugado removidas (roteamento e desenho): {n_bug}\n')
    rotas = calcular_rotas(adj, info)

    print(f'Rota completa por alpha (politica {base.POLITICA}):')
    for alpha, nome, _, _, dist, risco in rotas:
        print(f'  alpha={alpha:<4g} {nome:16s} | dist total={dist/1000:6.1f} km | risco total={risco:7.0f}')
    print()

    figura_completa(adj, info, rotas, os.path.join(pasta, 'comparacao_rotas_setas.png'))
    figura_recorte(adj, info, rotas, os.path.join(pasta, 'comparacao_rotas_setas_crop.png'),
                   escala=args.escala)


if __name__ == '__main__':
    main()
