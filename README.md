# Rotas-Alagamento-Uberlandia

Pequeno projeto de graduação que, a partir de dados públicos, monta o grafo da malha viária de Uberlândia (MG) e calcula as melhores rotas usando uma função de custo que pondera a distância e o risco de alagamento/enchente de cada esquina.

Desenvolvido para o Desafio 2 da Oficina REME 2026 (IME/UFU).

## O problema

Num dia de chuva forte, um(a) estudante sai de casa (Av. Paes Leme, perto da Praça Frei Egídio), vai até a UFU, depois até o Hospital Madrecor e volta para casa. O objetivo é achar o trajeto que equilibra a distância percorrida e a exposição ao risco de alagamento. Os pontos do itinerário são os do enunciado do desafio (cenário fictício):

| Ponto    | Nó do grafo |
|----------|-------------|
| Casa     | 1723        |
| UFU      | 1810        |
| Hospital | 1350        |

Cada trecho A -> B recebe o peso

```
peso = distancia * (1 + alpha * periculosidade)
```

- `alpha = 0`: ignora o risco (caminho mais curto puro)
- `alpha` alto: evita ao máximo as esquinas perigosas, mesmo andando mais

O grafo é dirigido, então o roteamento (Dijkstra) respeita o sentido das vias. Como algumas ligações não têm o sentido de volta cadastrado, o código trabalha com duas políticas: **conservadora** (só anda no sentido cadastrado nos dados) e **permissiva** (libera o sentido de volta só nas ligações que parecem lacuna de dados, isto é, ligações isoladas em ruas que no geral são de mão dupla).

## Dados

`instancia_rotas_OFICINA.csv` é a instância fornecida pelo desafio. Cada linha é uma ligação entre duas esquinas:

| Coluna                  | Significado                                                  |
|-------------------------|--------------------------------------------------------------|
| `ID_Origem`             | ID da esquina de origem                                      |
| `OSM_Node_ID`           | ID do nó no OpenStreetMap                                    |
| `Logradouro`            | Nome da rua                                                  |
| `Latitude`, `Longitude` | Coordenadas da esquina                                       |
| `Indice_Periculosidade` | Risco de alagamento da esquina (até 200 = ponto de enchente) |
| `ID_Destino`            | Esquina ligada a esta pela malha viária                      |
| `Distancia_Metros`      | Distância entre as duas esquinas                             |

## Como rodar

Testado com Python 3.13 e 3.14.

```bash
pip install -r requirements.txt
python cenario_DESAFIO_ufu_hospital.py
```

Os scripts procuram o CSV na mesma pasta e salvam tudo em `Resultados/`.

| Script                            | O que gera                                                                                                       |
|-----------------------------------|------------------------------------------------------------------------------------------------------------------|
| `cenario_DESAFIO_ufu_hospital.py` | Mapa de periculosidade da cidade, mapas de sentido das vias, itinerário e comparação dos critérios por política, `grafo_nos.csv` e `grafo_arestas.csv` |
| `comparar_alpha.py`               | `alpha_tabela.csv`, `alpha_tradeoff.png` e um mapa por perna (`alpha_mapa_*.png`) para vários valores de alpha  |
| `comparar_rota_alpha.py`          | `comparacao_rota_alpha.png`: rota completa para alpha = 0, 0.1 e 1                                               |
| `rota_segura_setas.py`            | `rota_segura_setas.png` e recorte: caminho mais seguro (alpha = 1) com setas de sentido                          |
| `comparacao_rotas_setas.py`       | `comparacao_rotas_setas.png` e recorte: as 3 rotas com setas de sentido                                          |
| `mapa_periculosidade_zoom.py`     | `mapa_periculosidade_zoom.png`: mapa de risco com zoom na região do itinerário                                   |
| `grafo_rotas.py`                  | Módulo base: grafo com NetworkX                                                                                   |
| `rotas_com_sentido.py`            | Módulo base: grafo dirigido e Dijkstra implementado à mão                                                         |

A pasta `Resultados/AnaliseAlpha/` guarda uma rodada anterior da análise de alpha.

## Fonte dos dados

- Malha viária: © colaboradores do [OpenStreetMap](https://www.openstreetmap.org/copyright)
- Pontos de alagamento e enchente: Prefeitura de Uberlândia, organizados no enunciado do desafio da Oficina REME 2026

## Autor

hccskm
