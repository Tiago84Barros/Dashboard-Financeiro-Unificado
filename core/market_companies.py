"""Contrato comum para vitrines de empresas B3 e Estados Unidos.

Mantém a normalização e os filtros fora da interface. Cada linha normalizada
representa um ticker negociável; classes diferentes nunca são consolidadas.
"""
from __future__ import annotations

import re
import unicodedata

import pandas as pd

from core.us_lista_estudo import SETOR as SETOR_FUNDO

US_SECTOR_LABELS = {
    "Basic Materials": "Materiais Básicos",
    "Materials": "Materiais Básicos",
    "Communication Services": "Comunicações",
    "Telecommunications": "Comunicações",
    "Consumer Cyclical": "Consumo Cíclico",
    "Consumer Discretionary": "Consumo Cíclico",
    "Consumer Defensive": "Consumo Defensivo",
    "Consumer Staples": "Consumo Defensivo",
    "Energy": "Energia",
    "Financial Services": "Serviços Financeiros",
    "Financials": "Serviços Financeiros",
    "Healthcare": "Saúde",
    "Health Care": "Saúde",
    "Industrials": "Indústria",
    "Real Estate": "Imobiliário",
    "Technology": "Tecnologia",
    "Information Technology": "Tecnologia",
    "Utilities": "Serviços Públicos",
}

_US_INDUSTRY_EXACT = {
    "accident & health insurance": "Seguros de Acidentes e Saúde",
    "adhesives & sealants": "Adesivos e Selantes",
    "agricultural chemicals": "Produtos Químicos Agrícolas",
    "agricultural operations": "Operações Agrícolas",
    "aerospace & defense": "Aeroespacial e Defesa",
    "air freight & logistics": "Carga Aérea e Logística",
    "airlines": "Companhias Aéreas",
    "airports & air services": "Aeroportos e Serviços Aéreos",
    "aluminum": "Alumínio",
    "asset management": "Gestão de Ativos",
    "apparel manufacturing": "Fabricação de Vestuário",
    "apparel retail": "Varejo de Vestuário",
    "auto & truck dealerships": "Concessionárias de Automóveis e Caminhões",
    "auto manufacturers": "Fabricantes de Automóveis",
    "auto parts": "Autopeças",
    "banks - diversified": "Bancos Diversificados",
    "banks - regional": "Bancos Regionais",
    "beverages - brewers": "Cervejarias",
    "beverages - non-alcoholic": "Bebidas Não Alcoólicas",
    "biotechnology": "Biotecnologia",
    "blank checks": "Empresas de Cheque em Branco",
    "building materials": "Materiais de Construção",
    "business equipment & supplies": "Equipamentos e Suprimentos Empresariais",
    "broadcasting": "Radiodifusão",
    "capital markets": "Mercado de Capitais",
    "chemicals": "Produtos Químicos",
    "communication equipment": "Equipamentos de Comunicação",
    "computer hardware": "Equipamentos de Informática",
    "consumer electronics": "Eletrônicos de Consumo",
    "confectioners": "Confeitaria e Doces",
    "consulting services": "Serviços de Consultoria",
    "copper": "Cobre",
    "credit services": "Serviços de Crédito",
    "diagnostics & research": "Diagnósticos e Pesquisa",
    "drug manufacturers - general": "Fabricantes de Medicamentos",
    "drug manufacturers - specialty & generic": "Medicamentos Especializados e Genéricos",
    "electrical equipment & parts": "Equipamentos e Componentes Elétricos",
    "electronic components": "Componentes Eletrônicos",
    "education & training services": "Serviços de Educação e Treinamento",
    "engineering & construction": "Engenharia e Construção",
    "entertainment": "Entretenimento",
    "farm products": "Produtos Agrícolas",
    "farm & heavy construction machinery": "Máquinas Agrícolas e de Construção Pesada",
    "financial conglomerates": "Conglomerados Financeiros",
    "financial data & stock exchanges": "Dados Financeiros e Bolsas de Valores",
    "food distribution": "Distribuição de Alimentos",
    "grocery stores": "Supermercados",
    "gambling": "Jogos e Apostas",
    "gold": "Ouro",
    "health information services": "Serviços de Informação em Saúde",
    "healthcare plans": "Planos de Saúde",
    "household & personal products": "Produtos Domésticos e Pessoais",
    "home improvement retail": "Varejo de Materiais para Reforma",
    "industrial distribution": "Distribuição Industrial",
    "information technology services": "Serviços de Tecnologia da Informação",
    "insurance - diversified": "Seguros Diversificados",
    "insurance - life": "Seguro de Vida",
    "insurance - property & casualty": "Seguros Patrimoniais e de Acidentes",
    "insurance - reinsurance": "Resseguros",
    "insurance - specialty": "Seguros Especializados",
    "insurance brokers": "Corretoras de Seguros",
    "integrated freight & logistics": "Transporte e Logística Integrados",
    "internet content & information": "Conteúdo e Informação na Internet",
    "internet content": "Conteúdo na Internet",
    "internet retail": "Varejo pela Internet",
    "laboratory analytical instruments": "Instrumentos Analíticos de Laboratório",
    "lodging": "Hospedagem",
    "leisure": "Lazer",
    "lumber & wood production": "Produção de Madeira",
    "luxury goods": "Artigos de Luxo",
    "marine shipping": "Transporte Marítimo",
    "medical care facilities": "Estabelecimentos de Saúde",
    "medical devices": "Dispositivos Médicos",
    "medical distribution": "Distribuição de Produtos Médicos",
    "medical instruments & supplies": "Instrumentos e Suprimentos Médicos",
    "metal fabrication": "Fabricação de Produtos Metálicos",
    "mortgage finance": "Financiamento Imobiliário",
    "oil & gas drilling": "Perfuração de Petróleo e Gás",
    "oil & gas equipment & services": "Equipamentos e Serviços de Petróleo e Gás",
    "oil & gas exploration & production": "Exploração e Produção de Petróleo e Gás",
    "oil & gas integrated": "Petróleo e Gás Integrados",
    "oil & gas midstream": "Transporte e Armazenamento de Petróleo e Gás",
    "oil & gas refining & marketing": "Refino e Comercialização de Petróleo e Gás",
    "packaged foods": "Alimentos Embalados",
    "packaging & containers": "Embalagens e Recipientes",
    "personal services": "Serviços Pessoais",
    "pharmaceutical retailers": "Varejo Farmacêutico",
    "pollution & treatment controls": "Controle de Poluição e Tratamento",
    "primary production of aluminum": "Produção Primária de Alumínio",
    "railroads": "Ferrovias",
    "publishing": "Publicação e Editoras",
    "real estate services": "Serviços Imobiliários",
    "recreational vehicles": "Veículos Recreativos",
    "rental & leasing services": "Serviços de Aluguel e Arrendamento",
    "residential construction": "Construção Residencial",
    "resorts & casinos": "Resorts e Cassinos",
    "restaurants": "Restaurantes",
    "semiconductor equipment & materials": "Equipamentos e Materiais para Semicondutores",
    "semiconductors": "Semicondutores",
    "scientific & technical instruments": "Instrumentos Científicos e Técnicos",
    "security & protection services": "Serviços de Segurança e Proteção",
    "shell companies": "Empresas sem Operação",
    "software - application": "Software de Aplicação",
    "software - infrastructure": "Software de Infraestrutura",
    "solar": "Energia Solar",
    "specialty business services": "Serviços Empresariais Especializados",
    "specialty chemicals": "Produtos Químicos Especializados",
    "specialty industrial machinery": "Máquinas Industriais Especializadas",
    "specialty retail": "Varejo Especializado",
    "staffing & employment services": "Serviços de Recrutamento e Emprego",
    "steel": "Aço",
    "telecom services": "Serviços de Telecomunicações",
    "textile manufacturing": "Fabricação de Têxteis",
    "thermal coal": "Carvão Térmico",
    "tobacco": "Tabaco",
    "travel services": "Serviços de Viagem",
    "trucking": "Transporte Rodoviário",
    "uranium": "Urânio",
    "utilities - diversified": "Serviços Públicos Diversificados",
    "utilities - independent power producers": "Produtores Independentes de Energia",
    "utilities - regulated electric": "Energia Elétrica Regulada",
    "utilities - regulated gas": "Distribuição de Gás Regulada",
    "utilities - regulated water": "Abastecimento de Água Regulado",
    "waste management": "Gestão de Resíduos",
}

_US_INDUSTRY_PHRASES = (
    (r"\breal estate investment trusts?\b", "fundos de investimento imobiliário"),
    (r"\bcrude petroleum and natural gas\b", "petróleo bruto e gás natural"),
    (r"\boil and gas field services\b", "serviços para campos de petróleo e gás"),
    (r"\bcommercial banks?\b", "bancos comerciais"),
    (r"\bsavings institutions?\b", "instituições de poupança"),
    (r"\bcomputer processing and data preparation\b", "processamento de dados"),
    (r"\bprepackaged software\b", "software pronto para uso"),
    (r"\bprinted circuit boards?\b", "placas de circuito impresso"),
    (r"\belectronic components?\b", "componentes eletrônicos"),
    (r"\bmedical instruments?\b", "instrumentos médicos"),
    (r"\bsurgical appliances?\b", "produtos cirúrgicos"),
    (r"\bpharmaceutical preparations?\b", "preparações farmacêuticas"),
    (r"\bbiological products?\b", "produtos biológicos"),
    (r"\bhealth services?\b", "serviços de saúde"),
    (r"\binvestment advice\b", "consultoria de investimentos"),
    (r"\bsecurity brokers? and dealers?\b", "corretoras e distribuidoras de valores"),
    (r"\bmetal mining\b", "mineração de metais"),
    (r"\bbituminous coal\b", "carvão betuminoso"),
    (r"\bnatural gas transmission\b", "transmissão de gás natural"),
    (r"\belectric services?\b", "serviços de energia elétrica"),
    (r"\bwater supply\b", "abastecimento de água"),
    (r"\bsanitary services?\b", "serviços de saneamento"),
    (r"\bdepartment stores?\b", "lojas de departamentos"),
    (r"\beating places?\b", "estabelecimentos de alimentação"),
    (r"\bmotor vehicles?\b", "veículos automotores"),
    (r"\bair transportation\b", "transporte aéreo"),
    (r"\brailroad transportation\b", "transporte ferroviário"),
    (r"\btrucking and courier services?\b", "transporte rodoviário e entregas"),
    (r"\bcommunications?\b", "comunicações"),
    (r"\bbroadcasting\b", "radiodifusão"),
    (r"\bmotion pictures?\b", "produção audiovisual"),
    (r"\bconstruction\b", "construção"),
    (r"\bmanufacturing\b", "fabricação"),
    (r"\bmachinery\b", "máquinas"),
    (r"\bequipment\b", "equipamentos"),
    (r"\binstruments?\b", "instrumentos"),
    (r"\bproducts?\b", "produtos"),
    (r"\bservices?\b", "serviços"),
    (r"\bretail\b", "varejo"),
    (r"\bwholesale\b", "atacado"),
    (r"\bstores?\b", "lojas"),
    (r"\bfood\b", "alimentos"),
    (r"\bbeverages?\b", "bebidas"),
    (r"\bchemicals?\b", "produtos químicos"),
    (r"\bpaper\b", "papel"),
    (r"\blumber\b", "madeira"),
    (r"\bsteel\b", "aço"),
    (r"\bmining\b", "mineração"),
    (r"\binsurance\b", "seguros"),
    (r"\bfinance\b", "finanças"),
    (r"\btransportation\b", "transporte"),
    (r"\bmiscellaneous\b", "diversos"),
    (r"\bgeneral\b", "geral"),
    (r"\bindustrial\b", "industrial"),
    (r"\belectronic\b", "eletrônico"),
    (r"\belectrical\b", "elétrico"),
    (r"\bmedical\b", "médico"),
    (r"\blaboratory\b", "laboratório"),
    (r"\banalytical\b", "analítico"),
    (r"\bprimary\b", "primário"),
    (r"\bproduction\b", "produção"),
    (r"\baluminum\b", "alumínio"),
    (r"\bof\b", "de"),
    (r"\band\b|&", "e"),
)

_US_SECTOR_KEYWORDS = (
    ("Imobiliário", ("real estate", "reit", "land subdivider")),
    ("Serviços Financeiros", ("bank", "finance", "financial", "insurance", "credit",
                              "broker", "securities", "investment", "blank check", "commodity")),
    ("Saúde", ("health", "medical", "pharma", "drug", "biolog", "diagnostic",
               "hospital", "nursing", "dental", "surgical", "laboratory", "ophthalmic")),
    ("Energia", ("petroleum", "natural gas", "oil ", "oil &", "drilling", "coal", "pipeline")),
    ("Serviços Públicos", ("electric services", "gas transmission", "gas distribution",
                           "water supply", "sanitary services", "utilities")),
    ("Tecnologia", ("computer", "software", "semiconductor", "electronic component",
                    "data processing", "information technology")),
    ("Comunicações", ("telecom", "telephone", "communication", "broadcast", "radio",
                      "television", "cable", "motion picture", "media")),
    ("Materiais Básicos", ("mining", "metal", "steel", "aluminum", "chemical", "paper",
                           "lumber", "forestry", "cement", "glass", "mineral", "adhesive",
                           "sealant", "coating", "rubber", "plastic")),
    ("Consumo Defensivo", ("food", "beverage", "grocery", "tobacco", "soap", "agricultur",
                           "household", "personal product")),
    ("Consumo Cíclico", ("retail", "restaurant", "hotel", "lodging", "apparel", "footwear",
                         "furniture", "automobile", "motor vehicle", "recreation", "entertainment")),
    ("Indústria", ("manufactur", "machinery", "transport", "aircraft", "railroad", "trucking",
                   "construction", "engineering", "industrial", "equipment", "instruments")),
)

_US_EXCHANGE_TOKENS = ("NASDAQ", "NYSE", "AMEX", "NEW YORK STOCK EXCHANGE")
_NON_EQUITY_TOKENS = (
    "ETF", "FUND", "INDEX", "OPTION", "WARRANT", "RIGHT", "UNIT",
    "NOTE", "BOND", "PREFERRED ETF", "SPAC WARRANT",
)


def _text(value) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    return str(value).strip()


def _fold(value) -> str:
    normalized = unicodedata.normalize("NFKD", _text(value).casefold())
    return "".join(char for char in normalized if not unicodedata.combining(char))


def us_logo_url(ticker: str) -> str:
    """URL pública; a interface sempre mantém um placeholder por baixo."""
    safe = re.sub(r"[^A-Z0-9-]", "-", _text(ticker).upper().replace(".", "-"))
    return f"https://companiesmarketcap.com/img/company-logos/64/{safe}.png"


def translate_us_industry(value) -> str:
    """Traduz classificações setoriais de provedores americanos para PT-BR."""
    raw = _text(value)
    if not raw:
        return "Não classificada"
    exact = _US_INDUSTRY_EXACT.get(raw.casefold())
    if exact:
        return exact
    translated = raw
    for pattern, replacement in _US_INDUSTRY_PHRASES:
        translated = re.sub(pattern, replacement, translated, flags=re.IGNORECASE)
    translated = re.sub(r"\s+", " ", translated).strip(" -·")
    return translated[:1].upper() + translated[1:] if translated else "Não classificada"


def translate_us_sector(sector, industry=None) -> str:
    """Consolida classificações SEC/SIC nos setores macro usados pela interface."""
    raw_sector = _text(sector)
    if raw_sector == SETOR_FUNDO:
        return raw_sector  # fundo da carteira do estudo: não é setor de empresa
    for source, translated in US_SECTOR_LABELS.items():
        if raw_sector.casefold() == source.casefold():
            return translated
    haystack = f"{raw_sector} {_text(industry)}".casefold()
    for translated, keywords in _US_SECTOR_KEYWORDS:
        if any(keyword in haystack for keyword in keywords):
            return translated
    return "Outros setores"


def sector_industry_labels(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """Rótulos PT-BR de setor/indústria alinhados ao índice de `df`.

    Para montar FILTROS: as opções devem ser os RÓTULOS (deduplicados) e o filtro
    deve casar por rótulo. Vários códigos SIC brutos colapsam no mesmo setor macro
    — usar o valor bruto como opção repete rótulos na lista e, pior, filtra apenas
    um fragmento do setor. Não altera o quadro: a tradução para exibição continua
    sendo feita na borda por localize_us_company_frame (traduzir duas vezes
    corromperia os rótulos).
    """
    if df is None or len(df) == 0:
        vazio = pd.Series(dtype=object)
        return vazio, vazio
    idx = df.index
    sec = (df["sector"] if "sector" in df else pd.Series("", index=idx)).fillna("").astype(str)
    ind = (df["industry"] if "industry" in df else pd.Series("", index=idx)).fillna("").astype(str)
    setor = pd.Series([translate_us_sector(s, i) for s, i in zip(sec, ind)], index=idx)
    industria = pd.Series([translate_us_industry(i or s) for s, i in zip(sec, ind)], index=idx)
    return setor, industria


def localize_us_company_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Localiza setor/indústria para exibição sem alterar as métricas do quadro."""
    if df is None or df.empty:
        return df.copy() if df is not None else pd.DataFrame()
    out = df.copy()
    raw_sector = out.get("sector", pd.Series("", index=out.index)).map(_text)
    raw_industry = out.get("industry", pd.Series("", index=out.index)).map(_text)
    out["sector_raw"] = raw_sector
    out["industry_raw"] = raw_industry
    out["sector"] = [translate_us_sector(sector, industry)
                     for sector, industry in zip(raw_sector, raw_industry)]
    out["industry"] = [translate_us_industry(industry or sector)
                       for sector, industry in zip(raw_sector, raw_industry)]
    return out


def is_valid_us_equity(row: pd.Series | dict) -> bool:
    symbol = _text(row.get("symbol")).upper()
    name = _text(row.get("name")).upper()
    exchange = _text(row.get("exchange")).upper()
    security_type = _text(row.get("security_type")).upper()
    active = row.get("is_active", True)
    if not symbol or len(symbol) > 12 or not re.fullmatch(r"[A-Z0-9.-]+", symbol):
        return False
    if active is False or (isinstance(active, str) and active.lower() in {"false", "0", "no"}):
        return False
    if exchange and not any(token in exchange for token in _US_EXCHANGE_TOKENS):
        return False
    haystack = f"{security_type} {name}"
    if any(re.search(rf"\b{re.escape(token)}\b", haystack) for token in _NON_EQUITY_TOKENS):
        return False
    return True


def normalize_us_companies(df: pd.DataFrame) -> pd.DataFrame:
    columns = [
        "ticker", "company_name", "sector", "sector_raw", "industry", "industry_raw",
        "card_tag", "logo_url", "exchange", "currency", "country",
        "market_cap", "asset_type",
    ]
    if df is None or df.empty:
        return pd.DataFrame(columns=columns)
    source = df.copy()
    source = source[source.apply(is_valid_us_equity, axis=1)].copy()
    if source.empty:
        return pd.DataFrame(columns=columns)
    out = pd.DataFrame(index=source.index)
    out["ticker"] = source["symbol"].map(_text).str.upper()
    out["company_name"] = source.get("name", source["symbol"]).map(_text)
    out["sector_raw"] = source.get("sector", pd.Series("", index=source.index)).map(_text)
    out["industry_raw"] = source.get("industry", pd.Series("", index=source.index)).map(_text)
    out["sector"] = [translate_us_sector(sector, industry)
                     for sector, industry in zip(out["sector_raw"], out["industry_raw"])]
    out["industry"] = [translate_us_industry(industry or sector)
                       for sector, industry in zip(out["sector_raw"], out["industry_raw"])]
    out["card_tag"] = out.apply(
        lambda row: " · ".join(p for p in (row["sector"], row["industry"]) if p) or "—",
        axis=1,
    )
    if "logo_url" in source:
        out["logo_url"] = source["logo_url"].map(_text)
        out.loc[out["logo_url"] == "", "logo_url"] = out.loc[
            out["logo_url"] == "", "ticker"].map(us_logo_url)
    else:
        out["logo_url"] = out["ticker"].map(us_logo_url)
    out["exchange"] = source.get("exchange", pd.Series("", index=source.index)).map(_text)
    out["currency"] = "USD"
    out["country"] = "Estados Unidos"
    out["market_cap"] = pd.to_numeric(
        source.get("_market_cap", source.get("market_cap", pd.Series(float("nan"), index=source.index))),
        errors="coerce",
    )
    out["asset_type"] = source.get(
        "security_type", pd.Series("Ação", index=source.index)).map(_text).replace({
            "Stock": "Ação", "Common Stock": "Ação ordinária",
            "Preferred Stock": "Ação preferencial", "REIT": "Fundo imobiliário americano",
        })
    return out.drop_duplicates(subset=["ticker"], keep="first").reset_index(drop=True)


def normalize_b3_companies(df: pd.DataFrame, logo_builder) -> pd.DataFrame:
    columns = [
        "ticker", "company_name", "sector", "sector_raw", "industry",
        "card_tag", "logo_url", "exchange", "currency", "country",
        "market_cap", "asset_type",
    ]
    if df is None or df.empty:
        return pd.DataFrame(columns=columns)
    source = df.copy()
    out = pd.DataFrame(index=source.index)
    out["ticker"] = source["ticker"].map(_text).str.upper().str.replace(".SA", "", regex=False)
    out["company_name"] = source.get("nome_empresa", source["ticker"]).map(_text)
    out["sector_raw"] = source.get("SETOR", pd.Series("", index=source.index)).map(_text)
    out["sector"] = out["sector_raw"]
    subsetor = source.get("SUBSETOR", pd.Series("", index=source.index)).map(_text)
    segmento = source.get("SEGMENTO", pd.Series("", index=source.index)).map(_text)
    out["industry"] = segmento.where(segmento != "", subsetor)
    out["card_tag"] = [
        " · ".join(p for p in (sub, seg) if p) or "—"
        for sub, seg in zip(subsetor, segmento)
    ]
    out["logo_url"] = out["ticker"].map(logo_builder)
    out["exchange"] = "B3"
    out["currency"] = "BRL"
    out["country"] = "Brazil"
    out["market_cap"] = float("nan")
    out["asset_type"] = "stock"
    return out.drop_duplicates(subset=["ticker"], keep="first").reset_index(drop=True)


def filter_market_companies(df: pd.DataFrame, query: str) -> pd.DataFrame:
    """Busca case/accent-insensitive por ticker, nome, setor ou indústria."""
    if df is None or df.empty or not _text(query):
        return df.copy() if df is not None else pd.DataFrame()
    q = _fold(query)
    mask = pd.Series(False, index=df.index)
    for col in ("ticker", "company_name", "sector", "sector_raw", "industry", "industry_raw"):
        if col in df:
            mask |= df[col].fillna("").map(_fold).str.contains(q, regex=False)
    return df[mask].reset_index(drop=True)
