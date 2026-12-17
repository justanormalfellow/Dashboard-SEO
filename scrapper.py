import requests
import json
import re
import pandas as pd
from bs4 import BeautifulSoup
from pprint import pprint

url = "https://trends.google.com/trending?geo=BR"

headers = {
    "User-Agent": "Mozilla/5.0" #User-Agent genérico para requisições HTTP
}

response = requests.get(url, headers=headers, timeout=30)

response.raise_for_status()

soup = BeautifulSoup(response.text, "html.parser")

# Procurar o script que contém os dados ds:0
script = next(
    (
        s.get_text()
        for s in soup.find_all("script")
        if "key: 'ds:0'" in s.get_text()
    ),
    None
)

if script is None:
    raise ValueError("Não encontramos o bloco ds:0")

# Extrair o array de dados
match = re.search(
    r"data:(.*?),\s*sideChannel:",
    script,
    re.DOTALL
)

if not match:
    raise ValueError("Não encontramos o array de dados")

data = json.loads(match.group(1))

# A estrutura observada contém os resultados em data[1][0]
trends = data[1]

results = []

for trend in trends:
    if not isinstance(trend, list) or len(trend) < 13:
        continue

    results.append({
        "query": trend[0],
        "country": trend[2],
        "start_timestamp": trend[3][0] if trend[3] else None,
        "end_timestamp": trend[4][0] if trend[4] else None,
        "search_volume": trend[6],
        "related_queries": trend[9],
        "normalized_query": trend[12]
    })

df = pd.DataFrame(results)

# transforma o datetime em data ao invés de numeral

df["start_timestamp"] = (
    pd.to_datetime(df["start_timestamp"], unit="s", utc=True)
      .dt.tz_convert("America/Sao_Paulo")
)
df["end_timestamp"] = (
    pd.to_datetime(df["end_timestamp"], unit="s", utc=True)
      .dt.tz_convert("America/Sao_Paulo")
)