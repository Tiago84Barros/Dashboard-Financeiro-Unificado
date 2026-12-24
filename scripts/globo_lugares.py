"""Nome e ponto central dos lugares usados no globo das telas de criação.

Centros dos estados americanos: contornos do Censo dos EUA (us-atlas). Estados
brasileiros: malhas do IBGE. Países e províncias canadenses: centro aproximado.
Os códigos da SEC foram conferidos com ``stateOrCountryDescription`` da própria
SEC em 23/12/2026. Código fora desta lista fica sem lugar; nunca é adivinhado.
"""
from __future__ import annotations

Lugar = tuple[str, float, float]

_US = {
    "AL": ("Alabama", 32.8, -86.8), "AK": ("Alasca", 64.5, -152.7),
    "AZ": ("Arizona", 34.3, -111.7), "AR": ("Arkansas", 34.9, -92.4),
    "CA": ("Califórnia", 37.3, -119.6), "CO": ("Colorado", 39.0, -105.5),
    "CT": ("Connecticut", 41.6, -72.7), "DE": ("Delaware", 39.0, -75.5),
    "DC": ("Washington, D.C.", 38.9, -77.0), "FL": ("Flórida", 28.6, -82.5),
    "GA": ("Geórgia", 32.6, -83.4), "HI": ("Havaí", 19.6, -155.5),
    "ID": ("Idaho", 44.4, -114.7), "IL": ("Illinois", 40.1, -89.2),
    "IN": ("Indiana", 39.9, -86.3), "IA": ("Iowa", 42.1, -93.5),
    "KS": ("Kansas", 38.5, -98.4), "KY": ("Kentucky", 37.5, -85.3),
    "LA": ("Louisiana", 31.1, -92.0), "ME": ("Maine", 45.4, -69.2),
    "MD": ("Maryland", 39.0, -76.8), "MA": ("Massachusetts", 42.3, -71.8),
    "MI": ("Michigan", 43.5, -84.6), "MN": ("Minnesota", 46.3, -94.3),
    "MS": ("Mississippi", 32.8, -89.7), "MO": ("Missouri", 38.4, -92.5),
    "MT": ("Montana", 47.0, -109.6), "NE": ("Nebraska", 41.5, -99.8),
    "NV": ("Nevada", 39.4, -116.7), "NH": ("New Hampshire", 43.7, -71.6),
    "NJ": ("Nova Jersey", 40.2, -74.7), "NM": ("Novo México", 34.4, -106.1),
    "NY": ("Nova York", 42.9, -75.5), "NC": ("Carolina do Norte", 35.5, -79.4),
    "ND": ("Dakota do Norte", 47.4, -100.5), "OH": ("Ohio", 40.3, -82.8),
    "OK": ("Oklahoma", 35.6, -97.5), "OR": ("Oregon", 43.9, -120.6),
    "PA": ("Pensilvânia", 40.9, -77.8), "RI": ("Rhode Island", 41.7, -71.6),
    "SC": ("Carolina do Sul", 33.9, -80.9), "SD": ("Dakota do Sul", 44.4, -100.2),
    "TN": ("Tennessee", 35.8, -86.3), "TX": ("Texas", 31.5, -99.3),
    "UT": ("Utah", 39.3, -111.7), "VT": ("Vermont", 44.1, -72.7),
    "VA": ("Virgínia", 37.5, -78.9), "WA": ("Washington", 47.4, -120.4),
    "WV": ("Virgínia Ocidental", 38.6, -80.6), "WI": ("Wisconsin", 44.6, -90.0),
    "WY": ("Wyoming", 43.0, -107.6),
    "PR": ("Porto Rico", 18.2, -66.5), "GU": ("Guam", 13.4, 144.8),
}

_FORA = {
    "A0": ("Alberta, Canadá", 53.9, -116.6), "A1": ("Colúmbia Britânica, Canadá", 53.7, -127.6),
    "A6": ("Ontário, Canadá", 51.3, -85.3), "A8": ("Quebec, Canadá", 52.9, -73.5),
    "Z4": ("Canadá", 56.0, -106.0),
    "2M": ("Alemanha", 51.2, 10.4), "2N": ("República Tcheca", 49.8, 15.5),
    "C3": ("Austrália", -25.3, 133.8), "C5": ("Bahamas", 25.0, -77.4),
    "D0": ("Bermudas", 32.3, -64.8), "E9": ("Ilhas Cayman", 19.3, -81.3),
    "F4": ("China", 35.9, 104.2), "F5": ("Taiwan", 23.7, 121.0),
    "F8": ("Colômbia", 4.6, -74.1), "G2": ("Costa Rica", 9.7, -84.0),
    "G7": ("Dinamarca", 56.0, 9.5), "K7": ("Índia", 22.9, 79.6),
    "L6": ("Itália", 42.8, 12.8), "M0": ("Japão", 36.2, 138.3),
    "V7": ("Suécia", 60.1, 15.0), "Y7": ("Guernsey", 49.5, -2.6),
    "I0": ("França", 46.6, 2.4), "J3": ("Grécia", 39.1, 22.0),
    "K3": ("Hong Kong", 22.3, 114.2), "L2": ("Irlanda", 53.2, -8.0),
    "L3": ("Israel", 31.5, 34.9), "M5": ("Coreia do Sul", 36.4, 127.9),
    "N4": ("Luxemburgo", 49.8, 6.1), "N8": ("Malásia", 3.8, 102.2),
    "P7": ("Países Baixos", 52.2, 5.5), "R6": ("Filipinas", 12.9, 121.8),
    "T3": ("África do Sul", -29.0, 25.0), "U0": ("Singapura", 1.35, 103.8),
    "V8": ("Suíça", 46.8, 8.2), "X0": ("Reino Unido", 53.0, -1.8),
    "X3": ("Uruguai", -32.8, -56.0), "Y9": ("Jersey", 49.2, -2.1),
}

#: código ``stateOrCountry`` da SEC -> lugar. "X1" (Estados Unidos, sem dizer o
#: estado) fica de fora de propósito.
LUGARES_SEC: dict[str, Lugar] = {**_US, **_FORA}

LUGARES_UF: dict[str, Lugar] = {
    "RO": ("Rondônia", -10.9, -62.8), "AC": ("Acre", -9.2, -70.5),
    "AM": ("Amazonas", -4.2, -64.7), "RR": ("Roraima", 2.1, -61.4),
    "PA": ("Pará", -4.0, -53.1), "AP": ("Amapá", 1.4, -52.0),
    "TO": ("Tocantins", -10.1, -48.3), "MA": ("Maranhão", -5.1, -45.3),
    "PI": ("Piauí", -7.4, -43.0), "CE": ("Ceará", -5.1, -39.6),
    "RN": ("Rio Grande do Norte", -5.8, -36.7), "PB": ("Paraíba", -7.1, -36.8),
    "PE": ("Pernambuco", -8.3, -38.0), "AL": ("Alagoas", -9.5, -36.6),
    "SE": ("Sergipe", -10.6, -37.4), "BA": ("Bahia", -12.5, -41.7),
    "MG": ("Minas Gerais", -18.5, -44.7), "ES": ("Espírito Santo", -19.6, -40.7),
    "RJ": ("Rio de Janeiro", -22.2, -42.7), "SP": ("São Paulo", -22.3, -48.7),
    "PR": ("Paraná", -24.6, -51.6), "SC": ("Santa Catarina", -27.2, -50.5),
    "RS": ("Rio Grande do Sul", -29.8, -53.2), "MS": ("Mato Grosso do Sul", -20.3, -54.8),
    "MT": ("Mato Grosso", -12.9, -55.9), "GO": ("Goiás", -16.0, -49.6),
    "DF": ("Distrito Federal", -15.8, -47.8),
}
