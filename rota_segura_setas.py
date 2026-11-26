#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Caminho mais seguro: linha de ida/volta + setas nos pontos de interesse
=======================================================================
Itinerario Casa -> UFU -> Hospital -> Casa, politica permissiva,
criterio combinado com alpha = 1 (o "caminho seguro" do poster).

Diferenca para comparar_rota_alpha.py: aqui so aparece o caminho mais
seguro, com dois tons de verde:
    IDA   (Casa -> UFU -> Hospital) -> verde claro
    VOLTA (Hospital -> Casa)        -> verde escuro
O caminho e uma linha continua (como antes). O sentido aparece em setas
em chevron ( > ) colocadas junto de cada ponto de interesse: uma seta
SAINDO do ponto no inicio de cada perna e uma ENTRANDO no fim.

Cada linha e deslocada meia espessura para a DIREITA de quem trafega
(mao de direcao brasileira): onde a ida e a volta passam pela mesma rua,
as duas cores ficam lado a lado em vez de uma cobrir a outra.

Correcao das ruas com "final bugado": antes de rotear e de desenhar,
remove as ligacoes cuja linha reta entre as esquinas e muito maior que a
Distancia_Metros do CSV (ver remover_ligacoes_bugadas). E a mesma correcao
usada no mapa_periculosidade_magma.png e na figura comparacao_rotas_crop.png.

Gera na pasta "Resultados" (ao lado do CSV):
  - rota_segura_setas.png       mapa completo, com titulo, eixos e legenda
  - rota_segura_setas_crop.png  mesmo enquadramento de comparacao_rotas_crop.png
                                (sem eixos/titulo), em alta resolucao para o poster

Este arquivo NAO altera nenhum dos outros scripts. Depende apenas de
rotas_com_sentido.py e do CSV, na mesma pasta. Aceita o CSV separado por
virgula ou por ponto e virgula (como o Excel salva no Brasil).
"""

import os
import csv
import argparse
import tempfile
from collections import defaultdict
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection, PolyCollection
from matplotlib.lines import Line2D
from matplotlib.path import Path
import matplotlib.colors as mcolors
import matplotlib.patheffects as pe

from rotas_com_sentido import encontrar_csv, construir_grafo, dijkstra, resumo

# Mesma fonte padrao das outras figuras (mantem o visual do poster)
plt.rcParams['font.family'] = 'DejaVu Sans'

# --------------------------------------------------------------------- #
#  Itinerario (igual ao de comparar_rota_alpha.py) + sentido de cada perna
# --------------------------------------------------------------------- #
CASA = 1723
UFU = 1810
HOSP = 1350
# (rotulo, no_origem, no_destino, 'ida' ou 'volta')
ITINERARIO = [("Casa -> UFU", CASA, UFU, 'ida'),
              ("UFU -> Hospital", UFU, HOSP, 'ida'),
              ("Hospital -> Casa", HOSP, CASA, 'volta')]

# Rotulos e marcadores dos pontos (Casa = triangulo)
PONTOS = {CASA: ('Casa (Praça Frei Egídio)', '^'),
          UFU: ('UFU (Santa Mônica)', 'o'),
          HOSP: ('Hospital Madrecor', 's')}
ROTULO_OFFSET = (9, -9)     # rotulo abaixo e a direita do marcador (pontos)
# Posicao de cada rotulo: (dx, dy em pontos, alinhamento horizontal, vertical)
ROTULO_POS = {CASA: (9, -9, 'left', 'top'),
              UFU: (9, -9, 'left', 'top'),
              HOSP: (9, -9, 'left', 'top')}

ALPHA_SEGURO = 1.0
POLITICA = 'permissiva'

# Dois tons do verde do "Caminho seguro" (#1a9850): ida mais claro, volta mais escuro
CORES = {'ida': '#66bd63', 'volta': '#006837'}
LEGENDA = {'ida': 'Ida: Casa → UFU → Hospital',
           'volta': 'Volta: Hospital → Casa'}

# --------------------------------------------------------------------- #
#  Linha do caminho e setas (medidas em pontos: 1 pt = 1/72 de polegada,
#  entao nada muda de tamanho com a resolucao da imagem)
#
#  Seta em chevron:   ____
#                     \   \          ALTURA    = altura total
#                      \   \         ESPESSURA = largura do "braco" (na horizontal)
#                      /   /         PROFUND.  = quanto o "V" avanca
#                     /___/
# --------------------------------------------------------------------- #
LINHA_LARG = 3.0           # espessura da linha (a mesma de comparar_rota_alpha.py)
DESVIO_MAO = 1.5           # deslocamento da linha para a direita de quem trafega
SETA_ALTURA = 12.0
SETA_ESPESSURA = 4.4
SETA_PROFUNDIDADE = 3.6
SETA_HALO = 0.9            # halo branco em volta da seta
SETA_DIST_PONTO = 24.0     # distancia, ao longo do caminho, do ponto ate o centro da seta
JANELA_DIRECAO = 4.0       # trecho (para cada lado) usado para orientar a seta

# --------------------------------------------------------------------- #
#  Fundo (malha da cidade pela periculosidade)
#  A escala 'Reds' comeca em quase branco; aqui ela comeca num rosado
#  claro, para que as ruas SEM risco tambem aparecam, em tom leve.
# --------------------------------------------------------------------- #
FUNDO_COR_INICIO = 0.22    # ponto da escala Reds usado para risco zero (0 = branco)
FUNDO_ALPHA = 0.45         # transparencia da malha
FUNDO_LARG_MIN = 0.4       # espessura das ruas sem risco (pt)
FUNDO_LARG_EXTRA = 1.2     # espessura adicional nas ruas de risco maximo (pt)

# --------------------------------------------------------------------- #
#  Enquadramento do recorte do poster (o mesmo de comparacao_rotas_crop.png,
#  medido sobre a figura original de comparar_rota_alpha.py)
# --------------------------------------------------------------------- #
RECORTE_LON = (-48.30187, -48.21989)
RECORTE_LAT = (-18.93988, -18.88157)
RECORTE_PX = (956, 680)    # tamanho do recorte original (pixels a 115 dpi)
RECORTE_DPI_BASE = 115


# --------------------------------------------------------------------- #
#  CSV: aceita ',' ou ';' sem mexer no arquivo original
# --------------------------------------------------------------------- #
def csv_compativel(caminho):
    """rotas_com_sentido.py le o CSV separado por virgula. Se o arquivo
       estiver separado por ';', grava uma copia temporaria com ',' e
       devolve o caminho dela (o original nao e alterado)."""
    with open(caminho, newline='', encoding='utf-8') as f:
        cabecalho = f.readline()
    if ';' not in cabecalho or ',' in cabecalho:
        return caminho
    destino = os.path.join(tempfile.mkdtemp(prefix='rota_setas_'), os.path.basename(caminho))
    with open(caminho, newline='', encoding='utf-8') as f, \
         open(destino, 'w', newline='', encoding='utf-8') as g:
        w = csv.writer(g)
        for linha in csv.reader(f, delimiter=';'):
            w.writerow(linha)
    print('CSV separado por ";" -> usando uma copia temporaria separada por ","')
    return destino


# --------------------------------------------------------------------- #
#  Correcao das ruas com "final bugado"
# --------------------------------------------------------------------- #
FATOR_BUG = 1.5            # linha reta > 1.5 x Distancia_Metros + folga => ligacao invalida
FOLGA_BUG_M = 50.0


def _dist_reta_m(info, u, v):
    """Distancia em linha reta (haversine) entre duas esquinas, em metros."""
    la1, lo1 = np.radians(info[u]['lat']), np.radians(info[u]['lon'])
    la2, lo2 = np.radians(info[v]['lat']), np.radians(info[v]['lon'])
    x = (np.sin((la2 - la1) / 2) ** 2
         + np.cos(la1) * np.cos(la2) * np.sin((lo2 - lo1) / 2) ** 2)
    return 2 * 6371000.0 * np.arcsin(np.sqrt(x))


def remover_ligacoes_bugadas(adj, info):
    """Remove as ligacoes cujo final aponta para uma esquina errada.
       Uma rua nunca e mais curta que a linha reta entre suas pontas; se a
       linha reta for muito maior que Distancia_Metros do CSV, a ligacao
       esta corrompida. No CSV atual sao as ligacoes que chegam ou saem dos
       nos 0 a 7 (Rua Ivaldo Alves do Nascimento): elas desenhavam retas de
       quilometros pela cidade e ainda criavam 'atalhos' falsos para o
       Dijkstra. Devolve (adj_corrigido, n_removidas)."""
    limpo = defaultdict(list)
    removidas = 0
    for u in adj:
        for (v, dist, peric) in adj[u]:
            if _dist_reta_m(info, u, v) > FATOR_BUG * dist + FOLGA_BUG_M:
                removidas += 1
                continue
            limpo[u].append((v, dist, peric))
    return limpo, removidas


# --------------------------------------------------------------------- #
#  Rota segura (perna a perna)
# --------------------------------------------------------------------- #
def rota_segura(adj, info, alpha):
    """Devolve lista de (rotulo, caminho, resumo, sentido) e os totais."""
    pernas = []
    dist_total = risco_total = 0.0
    for nome, ori, dst, sentido in ITINERARIO:
        cam, _ = dijkstra(adj, ori, dst, 'combo', alpha)
        if cam is None:
            raise RuntimeError(f'Sem rota para a perna {nome}')
        r = resumo(adj, info, cam)
        pernas.append((nome, cam, r, sentido))
        dist_total += r['distancia_m']
        risco_total += r['periculosidade_total']
    return pernas, dist_total, risco_total


def totais_por_sentido(pernas):
    """{'ida': (dist_m, risco), 'volta': (dist_m, risco)}"""
    tot = {}
    for _, _, r, sentido in pernas:
        d, k = tot.get(sentido, (0.0, 0.0))
        tot[sentido] = (d + r['distancia_m'], k + r['periculosidade_total'])
    return tot


# --------------------------------------------------------------------- #
#  Desenho: fundo
# --------------------------------------------------------------------- #
def _fundo(ax, adj, info):
    """Malha da cidade colorida pela periculosidade (ruas sem risco em rosado claro)."""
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
    escala = mcolors.LinearSegmentedColormap.from_list(
        'Reds_visivel', plt.cm.Reds(np.linspace(FUNDO_COR_INICIO, 1.0, 256)))
    ax.add_collection(LineCollection(
        segs, array=cols, cmap=escala,
        linewidths=FUNDO_LARG_MIN + FUNDO_LARG_EXTRA * (cols / max(cols.max(), 1)),
        norm=mcolors.PowerNorm(0.4, vmin=0, vmax=cols.max()),
        alpha=FUNDO_ALPHA, zorder=1))


# --------------------------------------------------------------------- #
#  Desenho: caminho (linha) + setas nos pontos de interesse
# --------------------------------------------------------------------- #
def _pontos_por_grau(ax):
    """Quantos pontos tipograficos vale 1 grau no mapa (eixos com aspecto igual)."""
    ax.figure.canvas.draw()
    p0, p1 = ax.transData.transform([(0.0, 0.0), (1.0, 0.0)])
    return (p1[0] - p0[0]) * 72.0 / ax.figure.dpi


def _forma_seta():
    """Vertices do chevron apontando para +x, centrado na origem (em pontos)."""
    H = SETA_ALTURA / 2.0
    T, D = SETA_ESPESSURA, SETA_PROFUNDIDADE
    L = T + D
    x0 = -L / 2.0
    return np.array([(x0, H), (x0 + T, H), (x0 + L, 0.0),
                     (x0 + T, -H), (x0, -H), (x0 + D, 0.0)])


def _deslocar_direita(P, d):
    """Desloca a polilinha P (em pontos) 'd' pontos para a direita do sentido
       de percurso, com juncao em esquadro limitada (para nao 'espetar')."""
    seg = np.diff(P, axis=0)
    comp = np.hypot(*seg.T)
    ok = comp > 1e-9
    nrm = np.zeros_like(seg)
    nrm[ok] = np.column_stack([seg[ok, 1], -seg[ok, 0]]) / comp[ok, None]
    # preenche segmentos de comprimento zero com a normal vizinha
    for i in range(len(nrm)):
        if not ok[i]:
            nrm[i] = nrm[i - 1] if i > 0 else nrm[i]
    Q = P.copy()
    for i in range(len(P)):
        if i == 0:
            n = nrm[0]
        elif i == len(P) - 1:
            n = nrm[-1]
        else:
            b = nrm[i - 1] + nrm[i]
            nb = np.hypot(*b)
            if nb < 1e-9:                       # meia-volta: usa a normal anterior
                n = nrm[i - 1]
            else:
                b = b / nb
                cos_meio = max(b @ nrm[i], 0.5)  # limita o esquadro a 2x o desvio
                n = b / cos_meio
        Q[i] = P[i] + d * n
    return Q


def _ao_longo(P, s):
    """Ponto a 's' pontos do inicio da polilinha P."""
    comp = np.hypot(*np.diff(P, axis=0).T)
    s_acum = np.concatenate([[0.0], np.cumsum(comp)])
    s = min(max(s, 0.0), s_acum[-1])
    i = min(max(np.searchsorted(s_acum, s, side='right') - 1, 0), len(comp) - 1)
    t = 0.0 if comp[i] == 0 else (s - s_acum[i]) / comp[i]
    return P[i] + t * (P[i + 1] - P[i]), s_acum[-1]


def _posicao_reta(P, d_ponto, total, w=6.0):
    """Posicao s da seta perto de SETA_DIST_PONTO do ponto de interesse
       (d_ponto > 0: a partir do inicio; < 0: a partir do fim), escolhendo,
       entre 75% e 140% dessa distancia, o trecho mais reto do caminho,
       para a seta nao cair numa esquina."""
    melhor = None
    for dist in np.arange(0.75, 1.401, 0.05) * abs(d_ponto):
        s = dist if d_ponto > 0 else total - dist
        a, _ = _ao_longo(P, s - w)
        c, _ = _ao_longo(P, s)
        b, _ = _ao_longo(P, s + w)
        u, v = c - a, b - c
        nu, nv = np.hypot(*u), np.hypot(*v)
        curva = 0.0 if nu < 1e-9 or nv < 1e-9 else np.arccos(np.clip(u @ v / (nu * nv), -1, 1))
        nota = (round(curva, 2), abs(dist - abs(d_ponto)))   # mais reto; depois mais perto
        if melhor is None or nota < melhor[0]:
            melhor = (nota, s)
    return melhor[1]


def _seta_em(P, s, forma):
    """Poligono da seta centrada a 's' pontos do inicio, apontando no sentido do caminho."""
    c, _ = _ao_longo(P, s)
    a, _ = _ao_longo(P, s - JANELA_DIRECAO)
    b, _ = _ao_longo(P, s + JANELA_DIRECAO)
    d = b - a
    norma = np.hypot(*d)
    d = np.array([1.0, 0.0]) if norma < 1e-9 else d / norma
    rot = np.array([[d[0], -d[1]], [d[1], d[0]]])
    return forma @ rot.T + c


def desenhar_caminho(ax, info, pernas):
    """Linha de cada perna (cor pelo sentido) e uma seta saindo do ponto de
       origem e outra entrando no ponto de destino de cada perna."""
    k = _pontos_por_grau(ax)
    lon0, lat0 = info[pernas[0][1][0]]['lon'], info[pernas[0][1][0]]['lat']
    forma = _forma_seta()
    setas = {'ida': [], 'volta': []}

    def para_dados(Q):
        return lon0 + Q[:, 0] / k, lat0 + Q[:, 1] / k

    for nome, cam, _, sentido in pernas:
        P = np.array([((info[n]['lon'] - lon0) * k, (info[n]['lat'] - lat0) * k)
                      for n in cam])
        Q = _deslocar_direita(P, DESVIO_MAO)
        xs, ys = para_dados(Q)
        ax.plot(xs, ys, color=CORES[sentido], lw=LINHA_LARG, zorder=5,
                solid_capstyle='round', solid_joinstyle='round')
        registrar_obstaculo(ax, xs, ys)
        _, total = _ao_longo(Q, 0.0)
        for d_ponto in (SETA_DIST_PONTO, -SETA_DIST_PONTO):    # saindo / entrando
            s = _posicao_reta(Q, d_ponto, total)
            poly = _seta_em(Q, s, forma)
            xs, ys = para_dados(poly)
            setas[sentido].append(np.column_stack([xs, ys]))
            registrar_obstaculo(ax, xs, ys, seta=True)

    for sentido, polys in setas.items():
        if polys:
            ax.add_collection(PolyCollection(
                polys, facecolors=CORES[sentido], edgecolors='none', zorder=7,
                path_effects=[pe.Stroke(linewidth=2 * SETA_HALO, foreground='white',
                                        joinstyle='miter'),
                              pe.Normal()]))
    return sum(len(p) for p in setas.values())


def registrar_obstaculo(ax, xs, ys, seta=False):
    """Guarda uma linha (ou o contorno de uma seta) que os rotulos devem evitar."""
    ax.__dict__.setdefault('_obstaculos', []).append(
        (np.column_stack([np.asarray(xs), np.asarray(ys)]), seta))


# Posicoes candidatas do rotulo (dx, dy em pontos, alinhamento h, v), em ordem
# de preferencia. O rotulo vai para a primeira que nao cobre linhas nem setas.
CANDIDATOS_ROTULO = [(9, -9, 'left', 'top'), (9, 9, 'left', 'bottom'),
                     (-9, 9, 'right', 'bottom'), (-9, -9, 'right', 'top'),
                     (0, -14, 'center', 'top'), (0, 14, 'center', 'bottom'),
                     (14, 0, 'left', 'center'), (-14, 0, 'right', 'center'),
                     (24, -24, 'left', 'top'), (24, 24, 'left', 'bottom'),
                     (-24, 24, 'right', 'bottom'), (-24, -24, 'right', 'top'),
                     (0, -30, 'center', 'top'), (0, 30, 'center', 'bottom')]


def _quantos_dentro(p, caixa):
    """Quantos pontos de p (N x 2, pixels) caem dentro da caixa (x0, y0, x1, y1)."""
    if len(p) == 0:
        return 0
    x0, y0, x1, y1 = caixa
    return int(((p[:, 0] > x0) & (p[:, 0] < x1) & (p[:, 1] > y0) & (p[:, 1] < y1)).sum())


def _nota_rotulo(caixa, area, pts_linha, pts_seta, folga_seta, caixas, marcadores, idx):
    """Quanto pior a posicao do rotulo, maior a nota: sair da figura, cobrir
       outro rotulo ou marcador, cobrir setas e cobrir trechos de linha."""
    x0, y0, x1, y1 = caixa
    fora = not (x0 >= area.x0 and x1 <= area.x1 and y0 >= area.y0 and y1 <= area.y1)
    sobre_rotulo = any(not (x1 < c[0] or x0 > c[2] or y1 < c[1] or y0 > c[3]) for c in caixas)
    caixa_seta = (x0 - folga_seta, y0 - folga_seta, x1 + folga_seta, y1 + folga_seta)
    return (1000 * fora + 500 * sobre_rotulo
            + 50 * _quantos_dentro(marcadores, caixa)
            + 30 * _quantos_dentro(pts_seta, caixa_seta)
            + _quantos_dentro(pts_linha, caixa)
            + 0.5 * idx)


def _marcar_pontos(ax, info, posicoes=None, fixos=None):
    """Marcadores e rotulos dos pontos de interesse.
       Se as linhas/setas foram registradas (registrar_obstaculo), cada rotulo
       vai para a posicao candidata que menos cobre o caminho. Senao, usa
       'posicoes' ({no: (dx, dy, ha, va)}) ou ROTULO_POS.
       fixos: {no: (dx, dy, ha, va)} para travar a posicao de algum rotulo
       mesmo com a escolha automatica ligada."""
    fixos = fixos or {}
    fig = ax.figure
    for nid, (rot, mk) in PONTOS.items():
        ax.scatter([info[nid]['lon']], [info[nid]['lat']], s=200, marker=mk,
                   c='black', ec='white', lw=1.6, zorder=20)

    estilo = dict(textcoords="offset points", fontsize=11, fontweight='bold', zorder=21,
                  bbox=dict(boxstyle='round,pad=0.25', fc='white', ec='gray', alpha=0.85))
    obst = ax.__dict__.get('_obstaculos')
    if not obst:
        posicoes = posicoes or ROTULO_POS
        for nid, (rot, mk) in PONTOS.items():
            dx, dy, ha, va = posicoes.get(nid, (ROTULO_OFFSET[0], ROTULO_OFFSET[1], 'left', 'top'))
            ax.annotate(rot, (info[nid]['lon'], info[nid]['lat']),
                        xytext=(dx, dy), ha=ha, va=va, **estilo)
        return

    # obstaculos em pixels, amostrados a cada ~2 pt ao longo das linhas
    fig.canvas.draw()
    rend = fig.canvas.get_renderer()
    px_pt = fig.dpi / 72.0
    pts_linha, pts_seta = [], []
    for xy, seta in obst:
        p = ax.transData.transform(xy)
        if seta:
            pts_seta.append(p.mean(axis=0, keepdims=True))
            continue
        for a, b in zip(p[:-1], p[1:]):
            n = max(int(np.hypot(*(b - a)) / (2 * px_pt)), 1)
            t = np.linspace(0, 1, n + 1)[:, None]
            pts_linha.append(a + t * (b - a))
    pts_linha = np.vstack(pts_linha) if pts_linha else np.empty((0, 2))
    pts_seta = np.vstack(pts_seta) if pts_seta else np.empty((0, 2))
    marcadores = ax.transData.transform([(info[n]['lon'], info[n]['lat']) for n in PONTOS])
    area = ax.get_window_extent(rend)
    folga = 4 * px_pt                          # margem do quadro do rotulo
    folga_seta = 6 * px_pt                     # "raio" de uma seta

    caixas = []
    for nid, (rot, mk) in PONTOS.items():
        melhor = None
        candidatos = [fixos[nid]] if nid in fixos else CANDIDATOS_ROTULO
        for idx, (dx, dy, ha, va) in enumerate(candidatos):
            ann = ax.annotate(rot, (info[nid]['lon'], info[nid]['lat']),
                              xytext=(dx, dy), ha=ha, va=va, **estilo)
            bb = ann.get_window_extent(rend)
            caixa = (bb.x0 - folga, bb.y0 - folga, bb.x1 + folga, bb.y1 + folga)
            outros = np.array([m for m, n in zip(marcadores, PONTOS) if n != nid])
            nota = _nota_rotulo(caixa, area, pts_linha, pts_seta, folga_seta,
                                caixas, outros, idx)
            if melhor is None or nota < melhor[0]:
                if melhor is not None:
                    melhor[1].remove()
                melhor = (nota, ann, caixa)
            else:
                ann.remove()
        caixas.append(melhor[2])


def _legenda(ax, textos, fontsize):
    """Legenda Ida/Volta no canto superior esquerdo: linha com a seta no meio."""
    v = _forma_seta()
    marcador = Path(np.vstack([v, v[:1]]), closed=True)   # ultimo vertice = fechamento
    alcas = [Line2D([], [], color=CORES[s], lw=LINHA_LARG, marker=marcador,
                    markersize=13, markerfacecolor=CORES[s],
                    markeredgecolor='white', markeredgewidth=0.8)
             for s in ('ida', 'volta')]
    leg = ax.legend(alcas, [textos['ida'], textos['volta']],
                    loc='upper left', numpoints=1, handlelength=3.2,
                    fontsize=fontsize, framealpha=0.95, borderpad=0.6)
    leg.set_zorder(30)
    return leg


# --------------------------------------------------------------------- #
#  Figura 1: mapa completo (titulo, eixos, legenda com distancias)
# --------------------------------------------------------------------- #
def figura_completa(adj, info, pernas, alpha, saida, dpi=300):
    fig, ax = plt.subplots(figsize=(13, 13))
    _fundo(ax, adj, info)
    ax.autoscale(); ax.set_aspect('equal')
    ax.set_title(f'Caminho mais seguro, alpha = {alpha:g}: Casa -> UFU -> Hospital -> Casa\n'
                 f'politica {POLITICA}, as setas indicam o sentido de saida e de chegada',
                 fontsize=13, fontweight='bold')
    ax.set_xlabel('Longitude'); ax.set_ylabel('Latitude')
    fig.tight_layout()                       # fixa a escala antes de medir em pontos
    n = desenhar_caminho(ax, info, pernas)
    _marcar_pontos(ax, info)
    tot = totais_por_sentido(pernas)
    _legenda(ax, {s: f'{LEGENDA[s]}  |  {tot[s][0]/1000:.1f} km  |  risco {tot[s][1]:.0f}'
                  for s in ('ida', 'volta')}, fontsize=10)
    fig.savefig(saida, dpi=dpi, bbox_inches='tight')
    plt.close(fig)
    print(f'Mapa salvo em {os.path.abspath(saida)}  ({n} setas)')


# --------------------------------------------------------------------- #
#  Figura 2: recorte do poster (mesmo enquadramento de comparacao_rotas_crop.png)
# --------------------------------------------------------------------- #
def figura_recorte(adj, info, pernas, saida, escala=3):
    larg_pol = RECORTE_PX[0] / RECORTE_DPI_BASE
    alt_pol = RECORTE_PX[1] / RECORTE_DPI_BASE
    fig = plt.figure(figsize=(larg_pol, alt_pol), facecolor='white')
    ax = fig.add_axes([0, 0, 1, 1])
    _fundo(ax, adj, info)
    ax.set_xlim(*RECORTE_LON); ax.set_ylim(*RECORTE_LAT)
    ax.set_aspect('equal', adjustable='datalim')
    ax.set_axis_off()
    n = desenhar_caminho(ax, info, pernas)
    _marcar_pontos(ax, info)
    _legenda(ax, LEGENDA, fontsize=11)
    # mesma proporcao do recorte original, com 'escala' vezes mais pixels
    fig.savefig(saida, dpi=RECORTE_DPI_BASE * escala, facecolor='white')
    plt.close(fig)
    print(f'Recorte salvo em {os.path.abspath(saida)}  ({n} setas)')


# --------------------------------------------------------------------- #
def main():
    ap = argparse.ArgumentParser(
        description='Caminho mais seguro (ida/volta) com setas nos pontos de interesse.')
    ap.add_argument('csv', nargs='?', default=None)
    ap.add_argument('--alpha', type=float, default=ALPHA_SEGURO,
                    help='peso do perigo no criterio combinado (padrao: 1)')
    ap.add_argument('--escala', type=int, default=3,
                    help='multiplicador de resolucao do recorte (padrao: 3 = 2868x2040 px)')
    args = ap.parse_args()

    csv_path = args.csv if args.csv else encontrar_csv()
    if not os.path.isfile(csv_path):
        print(f'ERRO: nao encontrei o CSV em {csv_path}')
        return

    base = os.path.dirname(os.path.abspath(csv_path))
    pasta = os.path.join(base, 'Resultados')
    os.makedirs(pasta, exist_ok=True)

    adj, info = construir_grafo(csv_compativel(csv_path), politica=POLITICA)
    adj, n_bug = remover_ligacoes_bugadas(adj, info)
    print(f'Ligacoes com final bugado removidas (roteamento e desenho): {n_bug}\n')
    pernas, dist_total, risco_total = rota_segura(adj, info, args.alpha)

    print(f'Caminho seguro (alpha={args.alpha:g}, politica {POLITICA}):')
    for nome, _, r, sentido in pernas:
        print(f'  {nome:18s} [{sentido:5s}] | dist={r["distancia_m"]:9.1f} m | '
              f'risco={r["periculosidade_total"]:5.0f} | saltos={r["saltos"]}')
    print(f'  {"TOTAL":26s} | dist={dist_total:9.1f} m | risco={risco_total:5.0f}\n')

    figura_completa(adj, info, pernas, args.alpha,
                    os.path.join(pasta, 'rota_segura_setas.png'))
    figura_recorte(adj, info, pernas,
                   os.path.join(pasta, 'rota_segura_setas_crop.png'), escala=args.escala)


if __name__ == '__main__':
    main()
