import streamlit as st
import pandas as pd
import plotly.express as px

from scrapper import df as df_raw

# ------------------------------------------------------------------
# 1) Configuração da página
# ------------------------------------------------------------------
st.set_page_config(
    page_title="SEO Dashboard",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Ajuste de espaçamento
st.markdown(
    """
    <style>
        .block-container { padding-top: 2rem; padding-bottom: 1rem; }
        div[data-testid="stMetric"] { padding: 0.25rem 0; }
    </style>
    """,
    unsafe_allow_html=True,
)


# ------------------------------------------------------------------
# 2) Preparação dos dados
# ------------------------------------------------------------------
MAPA_COLUNAS = {
    "country":          "Pais",
    "normalized_query": "Consultas Normalizadas",
    "search_volume":    "Volume de Pesquisa",
    "related_queries":  "Consultas Relacionadas",
    "start_timestamp":  "Data de Início",
    "end_timestamp":    "Data de Fim",
    "query":            "Assunto",
}


def extrair_lista_relacionadas(v) -> list[str]:
    """Converte related_queries em lista limpa de strings."""
    if isinstance(v, (list, tuple, set)):
        itens = [str(x).strip() for x in v if str(x).strip()]
    elif isinstance(v, str):
        itens = [x.strip() for x in v.split(",") if x.strip()]
    else:
        itens = []
    # remove duplicatas preservando ordem
    vistos = set()
    saida = []
    for item in itens:
        if item not in vistos:
            vistos.add(item)
            saida.append(item)
    return saida

def _para_datetime_naive(series: pd.Series) -> pd.Series:
    """Converte qualquer coluna de datas (com ou sem tz, até misturada) para datetime64 naive."""
    def conv(x):
        if pd.isna(x):
            return pd.NaT
        try:
            ts = pd.Timestamp(x)
        except Exception:
            return pd.NaT
        if ts.tzinfo is not None:
            ts = ts.tz_localize(None)
        return ts

    resultado = series.map(conv)
    return pd.to_datetime(resultado, errors="coerce")

def preparar(df_in: pd.DataFrame) -> pd.DataFrame:
    df = df_in.copy()

    # Renomeia apenas as colunas que existirem de fato
    renomear = {k: v for k, v in MAPA_COLUNAS.items() if k in df.columns}
    df = df.rename(columns=renomear)

    if "Data de Início" in df.columns:
        df["_data_inicio"] = _para_datetime_naive(df["Data de Início"])
        df["Data de Início"] = df["_data_inicio"].dt.strftime("%d/%m/%Y").fillna("N/A")
    else:
        df["_data_inicio"] = pd.NaT
        df["Data de Início"] = "N/A"

    if "Data de Fim" in df.columns:
        df["_data_fim"] = _para_datetime_naive(df["Data de Fim"])
        df["Data de Fim"] = df["_data_fim"].dt.strftime("%d/%m/%Y").fillna("N/A")
    else:
        df["_data_fim"] = pd.NaT
        df["Data de Fim"] = "N/A"

    if "Data de Fim" in df.columns:
        df["_data_fim"] = pd.to_datetime(df["Data de Fim"], errors="coerce")
        df["Data de Fim"] = df["_data_fim"].dt.strftime("%d/%m/%Y").fillna("N/A")
    else:
        df["_data_fim"] = pd.NaT
        df["Data de Fim"] = "N/A"

    # Volume numérico (essencial para ordenação, soma e gráficos)
    if "Volume de Pesquisa" in df.columns:
        df["Volume de Pesquisa"] = pd.to_numeric(
            df["Volume de Pesquisa"], errors="coerce"
        ).fillna(0)
    else:
        df["Volume de Pesquisa"] = 0

    # Textos amigáveis
    for col in ["Assunto", "Pais"]:
        if col in df.columns:
            df[col] = df[col].apply(lambda x: str(x) if pd.notna(x) else "N/A")

    # Consultas relacionadas: lista para contagem/pills + string para tabela
    if "Consultas Relacionadas" in df.columns:
        df["_rel_list"] = df["Consultas Relacionadas"].apply(extrair_lista_relacionadas)
        df["Consultas Relacionadas"] = df["_rel_list"].apply(lambda l: ", ".join(l) if l else "N/A")
        df["Qtd. Relacionadas"] = df["_rel_list"].apply(len)
    else:
        df["_rel_list"] = [[] for _ in range(len(df))]
        df["Consultas Relacionadas"] = "N/A"
        df["Qtd. Relacionadas"] = 0

    return df


df = preparar(df_raw)


# ------------------------------------------------------------------
# 3) Sidebar — filtros
# ------------------------------------------------------------------
# Inicializa defaults no session_state para permitir limpar filtros
defaults = {
    "f_pais": [],
    "f_busca": "",
    "f_assuntos": [],
    "f_vol_min": 0,
}
for k, v in defaults.items():
    st.session_state.setdefault(k, v)

with st.sidebar:
    st.header("🎛️ Filtros")

    # País
    paises = sorted(df["Pais"].dropna().unique().tolist())
    sel_pais = st.multiselect(
        "País",
        paises,
        key="f_pais",
        placeholder="Todos os países",
    )

    # Busca + Assunto
    busca = st.text_input(
        "Buscar assunto...",
        key="f_busca",
        placeholder="ex: barcelona, copa...",
    )
    assuntos_base = sorted(df["Assunto"].dropna().unique().tolist())
    if busca.strip():
        termo = busca.strip().lower()
        assuntos_base = [a for a in assuntos_base if termo in a.lower()]

    sel_assuntos = st.multiselect(
        "Assunto",
        assuntos_base,
        key="f_assuntos",
        placeholder="Todos os assuntos",
    )

    # Volume mínimo
    max_volume = int(df["Volume de Pesquisa"].max()) if len(df) else 0
    step_vol = max(1, max_volume // 100) if max_volume else 1
    vol_min = st.slider(
        "Volume mínimo",
        min_value=0,
        max_value=max_volume,
        step=step_vol,
        key="f_vol_min",
    )

    # Período (baseado na Data de Início)
    datas_validas = df["_data_inicio"].dropna()
    periodo = None
    if not datas_validas.empty:
        min_d = datas_validas.min().date()
        max_d = datas_validas.max().date()
        if min_d < max_d:
            periodo = st.date_input(
                "Período (Data de Início)",
                value=(min_d, max_d),
                min_value=min_d,
                max_value=max_d,
            )

    # Botão limpar
    if st.button("🔄 Limpar filtros", use_container_width=True):
        st.session_state["f_pais"] = []
        st.session_state["f_busca"] = ""
        st.session_state["f_assuntos"] = []
        st.session_state["f_vol_min"] = 0
        st.rerun()


# ------------------------------------------------------------------
# 4) Aplicação dos filtros
# ------------------------------------------------------------------
df_f = df.copy()

if sel_pais:
    df_f = df_f[df_f["Pais"].isin(sel_pais)]

if sel_assuntos:
    df_f = df_f[df_f["Assunto"].isin(sel_assuntos)]

df_f = df_f[df_f["Volume de Pesquisa"] >= vol_min]

if periodo and isinstance(periodo, tuple) and len(periodo) == 2:
    ini, fim = pd.to_datetime(periodo[0]), pd.to_datetime(periodo[1])
    mascara = (
        df_f["_data_inicio"].isna()
        | ((df_f["_data_inicio"] >= ini) & (df_f["_data_inicio"] <= fim))
    )
    df_f = df_f[mascara]


# ------------------------------------------------------------------
# 5) Cabeçalho + KPIs
# ------------------------------------------------------------------
st.title("📈 SEO Dashboard")
st.caption("Visão geral dos assuntos mais buscados e consultas relacionadas.")


def kpi_card(col, titulo: str, valor: str, sub: str | None = None):
    with col:
        with st.container(border=True):
            st.caption(titulo)
            st.markdown(f"### {valor}")
            if sub:
                st.caption(sub)


total_assuntos = len(df_f)
volume_total = df_f["Volume de Pesquisa"].sum()
volume_medio = df_f["Volume de Pesquisa"].mean() if total_assuntos else 0

top_df = df_f.nlargest(1, "Volume de Pesquisa") if total_assuntos else pd.DataFrame()

c1, c2, c3, c4 = st.columns(4)
kpi_card(c1, "Assuntos", f"{total_assuntos:,}".replace(",", "."))
kpi_card(c2, "Volume total", f"{volume_total:,.0f}".replace(",", "."))
kpi_card(c3, "Volume médio", f"{volume_medio:,.0f}".replace(",", "."))

if not top_df.empty:
    top_nome = str(top_df["Assunto"].iloc[0])
    top_vol = int(top_df["Volume de Pesquisa"].iloc[0])
    kpi_card(
        c4,
        "Top assunto",
        top_nome if len(top_nome) <= 26 else top_nome[:25] + "…",
        f"{top_vol:,}".replace(",", ".") + " buscas",
    )
else:
    kpi_card(c4, "Top assunto", "—")

st.write("")


# ------------------------------------------------------------------
# 6) Grids principais
# ------------------------------------------------------------------
if df_f.empty:
    st.warning("Nenhum resultado com os filtros atuais.")
else:
    col_a, col_b = st.columns([1.05, 1], gap="large")

    # Grid A — Tabela Top 10 com barra de progresso
    with col_a:
        st.subheader("🔥 Grid A — Top 10 por volume")
        top10_tabela = (
            df_f[["Assunto", "Volume de Pesquisa"]]
            .nlargest(10, "Volume de Pesquisa")
            .reset_index(drop=True)
        )

        max_escala = int(df["Volume de Pesquisa"].max()) or 1

        st.dataframe(
            top10_tabela,
            hide_index=True,
            use_container_width=True,
            column_config={
                "Assunto": st.column_config.TextColumn("Assunto", width="medium"),
                "Volume de Pesquisa": st.column_config.ProgressColumn(
                    "Volume",
                    format="%d",       # se usar Streamlit recente, pode trocar por "localized"
                    min_value=0,
                    max_value=max_escala,
                ),
            },
        )

    # Grid B — Gráfico de barras horizontais
    with col_b:
        st.subheader("📊 Grid B — Comparativo visual")
        top10_grafico = (
            df_f[["Assunto", "Volume de Pesquisa"]]
            .nlargest(10, "Volume de Pesquisa")
            .sort_values("Volume de Pesquisa", ascending=True)
        )

        fig = px.bar(
            top10_grafico,
            x="Volume de Pesquisa",
            y="Assunto",
            orientation="h",
            text="Volume de Pesquisa",
            color="Volume de Pesquisa",
            color_continuous_scale="Blues",
        )
        fig.update_traces(
            texttemplate="%{text:,.0f}",
            textposition="outside",
            cliponaxis=False,
        )
        fig.update_layout(
            margin=dict(l=0, r=20, t=10, b=0),
            height=420,
            coloraxis_showscale=False,
            yaxis_title=None,
            xaxis_title=None,
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
        )
        st.plotly_chart(fig, use_container_width=True)


# ------------------------------------------------------------------
# 7) Drill-down — Consultas relacionadas
# ------------------------------------------------------------------
st.divider()
st.subheader("🔍 Consultas relacionadas")

if df_f.empty:
    st.info("Sem dados para exibir consultas relacionadas.")
else:
    opcoes_assunto = (
        df_f.sort_values("Volume de Pesquisa", ascending=False)["Assunto"]
        .dropna()
        .unique()
        .tolist()
    )

    assunto_sel = st.selectbox(
        "Escolha um assunto",
        opcoes_assunto,
        placeholder="Buscar assunto...",
    )

    linha = df_f.loc[df_f["Assunto"] == assunto_sel].iloc[0]
    rel_list = linha["_rel_list"]

    d1, d2 = st.columns([1, 3])

    with d1:
        with st.container(border=True):
            st.caption("Volume de pesquisa")
            st.markdown(f"### {int(linha['Volume de Pesquisa']):,}".replace(",", "."))
            st.caption(f"País: {linha['Pais']}  |  Início: {linha['Data de Início']}")

    with d2:
        with st.container(border=True):
            st.caption(f"Consultas relacionadas ({len(rel_list)})")
            if rel_list:
                n_cols = 3
                cols = st.columns(n_cols)
                for i, tag in enumerate(rel_list):
                    cols[i % n_cols].markdown(
                        f"<span style='background:#262730;padding:4px 10px;"
                        f"border-radius:12px;display:inline-block;margin:3px 0;"
                        f"font-size:0.85rem'>{tag}</span>",
                        unsafe_allow_html=True,
                    )
            else:
                st.write("Sem consultas relacionadas para este assunto.")


# ------------------------------------------------------------------
# 8) Rodapé opcional com exportação CSV
# ------------------------------------------------------------------
st.divider()
st.download_button(
    "⬇️ Baixar resultados filtrados (CSV)",
    data=df_f.drop(columns=[c for c in df_f.columns if c.startswith("_")]).to_csv(
        index=False
    ).encode("utf-8-sig"),
    file_name="seo_resultados.csv",
    mime="text/csv",
    use_container_width=False,
)