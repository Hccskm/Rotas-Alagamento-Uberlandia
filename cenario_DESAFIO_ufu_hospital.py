"""
Itinerario: Casa -> UFU -> Hospital Madrecor -> Casa
===================================================================
Instancia: instancia_rotas_OFICINA.csv

Pontos do itinerario:
    Casa      -> no 1723 (Av. Paes Leme, junto a Praca Frei Egidio)
    UFU       -> no 1810
    Hospital  -> no 1350 (Hospital Madrecor)

Rota (4 pontos, 3 pernas), respeitando o SENTIDO das vias:
    Perna 1: Casa (1723)    -> UFU (1810)
    Perna 2: UFU (1810)     -> Hospital (1350)
    Perna 3: Hospital (1350)-> Casa (1723)

Para trocar o itinerario, basta editar a lista ITINERARIO logo abaixo:
cada item e (rotulo, no_origem, no_destino). O resto do codigo se adapta
sozinho a qualquer numero de pernas.

Objetivo: conciliar minimizacao da EXPOSICAO AO RISCO (Indice de
Periculosidade, pontos de enchente/inundacao) e da DISTANCIA percorrida.
Criterio combinado  w = dist * (1 + alpha*peric), resolvido com Dijkstra
(respeita o sentido por percorrer so arestas de saida). Para cada perna
informa-se risco total acumulado e distancia.

O QUE ESTE ARQUIVO GERA (rode este; ele usa os outros dois)
-----------------------------------------------------------
Cria uma pasta "Resultados" ao lado do CSV e salva:
  - mapa_cidade_periculosidade.png  (malha completa + indice)
  - mapa_sentido_conservadora.png   (sentido das vias, politica conservadora)
  - mapa_sentido_permissiva.png     (sentido das vias, politica permissiva)
  - resultado_conservadora.png      (itinerario, conservadora)
  - resultado_permissiva.png        (itinerario, permissiva)
  - comparacao_conservadora.png     (3 criterios por perna, conservadora)
  - comparacao_permissiva.png       (3 criterios por perna, permissiva)
  - grafo_nos.csv, grafo_arestas.csv

Depende apenas de: rotas_com_sentido.py, grafo_rotas.py e o CSV, todos
na mesma pasta. Bibliotecas: numpy, matplotlib e networkx.
"""

import argparse
import os
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.lines import Line2D
import matplotlib.colors as mcolors

import grafo_rotas
from rotas_com_sentido import (encontrar_csv, construir_grafo, dijkstra,
                               resumo, classificar_sentido)

# --------------------------------------------------------------------- #
#  Pontos e itinerario. Para mudar a rota, edite APENAS isto.
# --------------------------------------------------------------------- #
CASA = 1723         # residencia (Av. Paes Leme, junto a Praca Frei Egidio)
UFU = 1810          # ponto em frente a UFU
HOSP = 1350         # ponto em frente ao Hospital Madrecor

# Cada item: (rotulo, no_origem, no_destino). Ordem = ordem das pernas.
ITINERARIO = [
    ("Casa -> UFU", CASA, UFU),
    ("UFU -> Hospital", UFU, HOSP),
    ("Hospital -> Casa", HOSP, CASA),
]

# Nos de referencia que aparecem marcados nos mapas (rotulo curto, marcador).
PONTOS = {
    CASA: ("Casa (1723)", '*'),
    UFU:  ("UFU (1810)", 'o'),
    HOSP: ("Hospital Madrecor (1350)", 's'),
}

# Uma cor por perna (repete em ciclo se houver mais pernas que cores).
CORES_PERNA = ['#1a9850', '#313695', '#d73027', '#8856a7', '#e08214', '#01665e']


# --------------------------------------------------------------------- #
#  Auxiliares de desenho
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
    lc = LineCollection(segs, array=cols, cmap='Reds',
                        linewidths=0.3 + 1.3 * (cols / max(cols.max(), 1)),
                        norm=mcolors.PowerNorm(0.4, vmin=0, vmax=cols.max()),
                        alpha=0.5, zorder=1)
    ax.add_collection(lc)
    return lc


def _traca(ax, info, caminho, cor, rotulo):
    xs = [info[n]['lon'] for n in caminho]
    ys = [info[n]['lat'] for n in caminho]
    ax.plot(xs, ys, color=cor, lw=3.3, label=rotulo, zorder=5, solid_capstyle='round')


def _marca(ax, info, nid, texto, marcador):
    ax.scatter([info[nid]['lon']], [info[nid]['lat']], s=190, marker=marcador,
               c='black', ec='white', lw=1.6, zorder=10)
    if texto:
        ax.annotate(texto, (info[nid]['lon'], info[nid]['lat']),
                    textcoords="offset points", xytext=(9, 9),
                    fontsize=11, fontweight='bold',
                    bbox=dict(boxstyle='round,pad=0.25', fc='white', ec='gray', alpha=0.85))


def _marcar_pontos(ax, info, com_texto=True):
    for nid, (rotulo, marcador) in PONTOS.items():
        _marca(ax, info, nid, rotulo if com_texto else '', marcador)


# --------------------------------------------------------------------- #
#  Mapa do resultado (itinerario completo) para uma politica
# --------------------------------------------------------------------- #
def mapa_resultado(adj, info, pernas_calc, saida, politica):
    """pernas_calc: lista de (rotulo, caminho, resumo) ja calculados."""
    fig, ax = plt.subplots(figsize=(13, 13))
    lc = _fundo(ax, adj, info)
    for i, (rotulo, cam, r) in enumerate(pernas_calc):
        cor = CORES_PERNA[i % len(CORES_PERNA)]
        _traca(ax, info, cam, cor,
               f"{rotulo}: {r['distancia_m']/1000:.1f} km | risco {r['periculosidade_total']:.0f}")
    _marcar_pontos(ax, info, com_texto=True)
    ax.autoscale(); ax.set_aspect('equal')
    ax.set_title(f'Itinerario Casa -> UFU -> Hospital -> Casa (politica {politica})\n'
                 f'menor periculosidade + distancia, respeitando o sentido das vias',
                 fontsize=13, fontweight='bold')
    ax.set_xlabel('Longitude'); ax.set_ylabel('Latitude')
    ax.legend(loc='lower left', fontsize=10, framealpha=0.95)
    cb = plt.colorbar(lc, ax=ax, shrink=0.55)
    cb.set_label('Indice de Periculosidade das vias (fundo)')
    fig.tight_layout()
    fig.savefig(saida, dpi=115, bbox_inches='tight')
    plt.close(fig)
    print(f'Mapa salvo em {os.path.abspath(saida)}')


# --------------------------------------------------------------------- #
#  Mapa de comparacao dos 3 criterios (dist x peric x combinado)
# --------------------------------------------------------------------- #
def mapa_comparacao(adj, info, alpha, saida, politica):
    """Compara, em cada perna do itinerario, os 3 criterios:
       menor distancia, menor perigo e o combinado (media ponderada por alpha)."""
    crits = [('dist', 'Menor distancia', '#d73027'),
             ('peric', 'Menor perigo', '#1a9850'),
             ('combo', f'Combinado (alpha={alpha})', '#313695')]

    n = len(ITINERARIO)
    fig, axes = plt.subplots(1, n, figsize=(10 * n, 10))
    if n == 1:
        axes = [axes]
    for ax, (nome, ori, dst) in zip(axes, ITINERARIO):
        _fundo(ax, adj, info)
        for crit, lbl, cor in crits:
            cam, _ = dijkstra(adj, ori, dst, crit, alpha)
            if cam is None:
                continue
            r = resumo(adj, info, cam)
            _traca(ax, info, cam, cor,
                   f"{lbl}: {r['distancia_m']/1000:.1f} km | risco {r['periculosidade_total']:.0f} | pico {r['periculosidade_max']:.0f}")
        _marca(ax, info, ori, '', PONTOS.get(ori, ('', 'o'))[1])
        _marca(ax, info, dst, '', PONTOS.get(dst, ('', 's'))[1])
        ax.autoscale(); ax.set_aspect('equal')
        ax.set_title(nome, fontsize=13, fontweight='bold')
        ax.set_xlabel('Longitude'); ax.set_ylabel('Latitude')
        ax.legend(loc='lower left', fontsize=9, framealpha=0.95)
    fig.suptitle(f'Comparacao dos 3 criterios por perna - politica {politica} '
                 f'(respeitando o sentido das vias)',
                 fontsize=15, fontweight='bold')
    fig.tight_layout()
    fig.savefig(saida, dpi=110, bbox_inches='tight')
    plt.close(fig)
    print(f'Mapa salvo em {os.path.abspath(saida)}')


# --------------------------------------------------------------------- #
#  Mapa do sentido das vias para uma politica
# --------------------------------------------------------------------- #
def mapa_sentido(segmentos, saida, politica):
    cores = {'dupla': '#9ecae1', 'aparenta_unica': '#ff7f0e', 'provavel_lacuna': '#d62728'}
    larg = {'dupla': 0.5, 'aparenta_unica': 1.0, 'provavel_lacuna': 1.2}
    grupos = {k: [] for k in cores}
    for (x1, y1, x2, y2, classe) in segmentos:
        grupos[classe].append([(x1, y1), (x2, y2)])

    fig, ax = plt.subplots(figsize=(13, 13))
    for classe in ('dupla', 'aparenta_unica', 'provavel_lacuna'):
        ax.add_collection(LineCollection(grupos[classe], colors=cores[classe],
                                         linewidths=larg[classe], zorder=1))
    ax.autoscale(); ax.set_aspect('equal')
    ax.set_title(f'Sentido das vias - politica {politica}\n'
                 f'so a mao dupla e confirmavel pela topologia',
                 fontsize=13, fontweight='bold')
    ax.set_xlabel('Longitude'); ax.set_ylabel('Latitude')
    ax.legend(handles=[
        Line2D([0], [0], color=cores['dupla'], lw=2, label='mao dupla (confirmada)'),
        Line2D([0], [0], color=cores['aparenta_unica'], lw=2,
               label='nao confirmada - aparenta mao unica'),
        Line2D([0], [0], color=cores['provavel_lacuna'], lw=2,
               label='nao confirmada - provavel lacuna'),
    ], loc='lower left', fontsize=10, framealpha=0.95)
    fig.tight_layout()
    fig.savefig(saida, dpi=110, bbox_inches='tight')
    plt.close(fig)
    print(f'Mapa salvo em {os.path.abspath(saida)}')


# --------------------------------------------------------------------- #
#  Relatorio numerico do itinerario para uma politica
# --------------------------------------------------------------------- #
def relatorio(adj, info, alpha, politica):
    print('=' * 68)
    print(f'ITINERARIO CASA -> UFU -> HOSPITAL -> CASA  (politica {politica})')
    print('=' * 68)
    for nid, (rotulo, _) in PONTOS.items():
        print(f'{rotulo:28s} no {nid}  ({info[nid]["rua"]})')

    crits = [('combo', f'combinado (alpha={alpha})'),
             ('peric', 'so periculosidade'),
             ('dist', 'so distancia')]

    combo_tot_dist = combo_tot_risco = 0.0
    for nome, ori, dst in ITINERARIO:
        print(f'\n{nome}')
        for crit, lbl in crits:
            cam, _ = dijkstra(adj, ori, dst, crit, alpha)
            if cam is None:
                print(f'  {lbl:22s} SEM ROTA')
                continue
            r = resumo(adj, info, cam)
            print(f'  {lbl:22s} | dist={r["distancia_m"]:9.1f} m | '
                  f'risco total={r["periculosidade_total"]:7.1f} | '
                  f'pico={r["periculosidade_max"]:5.1f} | saltos={r["saltos"]}')
            if crit == 'combo':
                combo_tot_dist += r['distancia_m']
                combo_tot_risco += r['periculosidade_total']

    print('\n' + '-' * 68)
    print(f'ITINERARIO COMPLETO (criterio combinado): '
          f'dist total = {combo_tot_dist:.1f} m | risco total = {combo_tot_risco:.1f}')
    print('-' * 68 + '\n')


# --------------------------------------------------------------------- #
def main():
    ap = argparse.ArgumentParser(
        description='Resolve o itinerario e gera todos os resultados na pasta Resultados.')
    ap.add_argument('csv', nargs='?', default=None,
                    help='caminho do CSV (padrao: localizacao automatica ao lado dos scripts)')
    ap.add_argument('--alpha', type=float, default=1.0,
                    help='penalizacao de periculosidade no criterio combinado')
    args = ap.parse_args()

    csv_path = args.csv if args.csv else encontrar_csv()
    if not os.path.isfile(csv_path):
        print(f'ERRO: nao encontrei o arquivo do CSV.')
        print(f'Procurei em: {csv_path}')
        print('Coloque instancia_rotas_OFICINA.csv na mesma pasta dos scripts.')
        return

    base = os.path.dirname(os.path.abspath(csv_path))
    pasta = os.path.join(base, 'Resultados')
    os.makedirs(pasta, exist_ok=True)
    print(f'CSV: {csv_path}')
    print(f'Salvando resultados em: {pasta}\n')

    # 1) Grafo (NetworkX): CSVs do grafo + mapa geral da cidade
    G = grafo_rotas.construir_grafo(csv_path, alpha=args.alpha)
    grafo_rotas.exportar_csvs(G, pasta)
    grafo_rotas.mapa_cidade(G, os.path.join(pasta, 'mapa_cidade_periculosidade.png'))

    # 2) Para cada politica: mapa de sentido + resultado do itinerario + relatorio
    for politica in ['conservadora', 'permissiva']:
        segs = classificar_sentido(csv_path, politica=politica)
        mapa_sentido(segs, os.path.join(pasta, f'mapa_sentido_{politica}.png'), politica)

        adj, info = construir_grafo(csv_path, alpha=args.alpha, politica=politica)

        # calcula cada perna do itinerario (criterio combinado)
        pernas_calc = []
        for nome, ori, dst in ITINERARIO:
            cam, _ = dijkstra(adj, ori, dst, 'combo', args.alpha)
            r = resumo(adj, info, cam) if cam else None
            pernas_calc.append((nome, cam, r))

        mapa_resultado(adj, info, pernas_calc,
                       os.path.join(pasta, f'resultado_{politica}.png'), politica)
        mapa_comparacao(adj, info, args.alpha,
                        os.path.join(pasta, f'comparacao_{politica}.png'), politica)
        relatorio(adj, info, args.alpha, politica)

    print(f'Pronto. Todos os arquivos estao em: {pasta}')


if __name__ == '__main__':
    main()