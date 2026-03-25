"""Add manually curated geo data for key composers missing from Wikidata batches."""
import json
import sys

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

GEO_PATH = "data/composer_geo.json"

MANUAL = [
    {"name":"Frederic Chopin","lat":52.2297,"lng":21.0122,"birth_year":1810,"death_year":1849,"city":"Warsaw","nationality":"Polish","era":"romantic","wikidata_id":"Q1268","piece_count":282},
    {"name":"Johannes Brahms","lat":53.5511,"lng":9.9937,"birth_year":1833,"death_year":1897,"city":"Hamburg","nationality":"German","era":"romantic","wikidata_id":"Q7294","piece_count":97},
    {"name":"Francisco Tarrega","lat":39.9864,"lng":-0.0513,"birth_year":1852,"death_year":1909,"city":"Vila-real","nationality":"Spanish","era":"romantic","wikidata_id":"Q204482","piece_count":87},
    {"name":"Edvard Grieg","lat":60.3913,"lng":5.3221,"birth_year":1843,"death_year":1907,"city":"Bergen","nationality":"Norwegian","era":"romantic","wikidata_id":"Q80621","piece_count":61},
    {"name":"Heitor Villa-Lobos","lat":-22.9068,"lng":-43.1729,"birth_year":1887,"death_year":1959,"city":"Rio de Janeiro","nationality":"Brazilian","era":"modern","wikidata_id":"Q188508","piece_count":55},
    {"name":"Friedrich Burgmuller","lat":50.7374,"lng":7.0982,"birth_year":1806,"death_year":1874,"city":"Bonn","nationality":"German","era":"romantic","wikidata_id":"Q523087","piece_count":53},
    {"name":"Sergei Rachmaninoff","lat":56.3269,"lng":34.9867,"birth_year":1873,"death_year":1943,"city":"Novgorod","nationality":"Russian","era":"romantic","wikidata_id":"Q131861","piece_count":53},
    {"name":"Isaac Albeniz","lat":41.6148,"lng":1.2607,"birth_year":1860,"death_year":1909,"city":"Camprodon","nationality":"Spanish","era":"romantic","wikidata_id":"Q193459","piece_count":51},
    {"name":"Cecile Chaminade","lat":48.8566,"lng":2.3522,"birth_year":1857,"death_year":1944,"city":"Paris","nationality":"French","era":"romantic","wikidata_id":"Q233449","piece_count":47},
    {"name":"Erik Satie","lat":49.2628,"lng":0.1079,"birth_year":1866,"death_year":1925,"city":"Honfleur","nationality":"French","era":"modern","wikidata_id":"Q203944","piece_count":45},
    {"name":"Claude Debussy","lat":48.7784,"lng":2.1402,"birth_year":1862,"death_year":1918,"city":"Saint-Germain-en-Laye","nationality":"French","era":"romantic","wikidata_id":"Q151606","piece_count":41},
    {"name":"Franz Liszt","lat":47.5667,"lng":16.6333,"birth_year":1811,"death_year":1886,"city":"Raiding","nationality":"Hungarian","era":"romantic","wikidata_id":"Q41309","piece_count":44},
    {"name":"Alexander Scriabin","lat":55.7558,"lng":37.6173,"birth_year":1872,"death_year":1915,"city":"Moscow","nationality":"Russian","era":"romantic","wikidata_id":"Q181857","piece_count":40},
    {"name":"Carl Czerny","lat":48.2082,"lng":16.3738,"birth_year":1791,"death_year":1857,"city":"Vienna","nationality":"Austrian","era":"classical","wikidata_id":"Q152414","piece_count":39},
    {"name":"Bela Bartok","lat":47.2500,"lng":21.5167,"birth_year":1881,"death_year":1945,"city":"Nagyszentmiklos","nationality":"Hungarian","era":"modern","wikidata_id":"Q83326","piece_count":36},
    {"name":"Samuel Coleridge-Taylor","lat":51.3782,"lng":-0.0776,"birth_year":1875,"death_year":1912,"city":"Holborn","nationality":"British","era":"romantic","wikidata_id":"Q545186","piece_count":37},
    {"name":"Edward MacDowell","lat":40.7128,"lng":-74.0060,"birth_year":1860,"death_year":1908,"city":"New York","nationality":"American","era":"romantic","wikidata_id":"Q552990","piece_count":36},
    {"name":"Camille Saint-Saens","lat":48.8566,"lng":2.3522,"birth_year":1835,"death_year":1921,"city":"Paris","nationality":"French","era":"romantic","wikidata_id":"Q150677","piece_count":34},
    {"name":"Maurice Ravel","lat":43.4832,"lng":-1.5586,"birth_year":1875,"death_year":1937,"city":"Ciboure","nationality":"French","era":"modern","wikidata_id":"Q1364","piece_count":31},
    {"name":"Dmitri Shostakovich","lat":59.9311,"lng":30.3609,"birth_year":1906,"death_year":1975,"city":"Saint Petersburg","nationality":"Russian","era":"modern","wikidata_id":"Q80135","piece_count":31},
    {"name":"Antonin Dvorak","lat":50.2551,"lng":14.2593,"birth_year":1841,"death_year":1904,"city":"Nelahozeves","nationality":"Czech","era":"romantic","wikidata_id":"Q7298","piece_count":34},
    {"name":"Giuseppe Verdi","lat":44.9204,"lng":10.0918,"birth_year":1813,"death_year":1901,"city":"Busseto","nationality":"Italian","era":"romantic","wikidata_id":"Q7317","piece_count":39},
    {"name":"Richard Wagner","lat":51.3397,"lng":12.3731,"birth_year":1813,"death_year":1883,"city":"Leipzig","nationality":"German","era":"romantic","wikidata_id":"Q1511","piece_count":29},
    {"name":"Gabriel Faure","lat":43.6047,"lng":1.4442,"birth_year":1845,"death_year":1924,"city":"Pamiers","nationality":"French","era":"romantic","wikidata_id":"Q179263","piece_count":21},
    {"name":"Nikolai Rimsky-Korsakov","lat":58.5203,"lng":31.2753,"birth_year":1844,"death_year":1908,"city":"Tikhvin","nationality":"Russian","era":"romantic","wikidata_id":"Q842284","piece_count":17},
    {"name":"Niccolo Paganini","lat":44.4056,"lng":8.9463,"birth_year":1782,"death_year":1840,"city":"Genoa","nationality":"Italian","era":"romantic","wikidata_id":"Q1405","piece_count":84},
    {"name":"Agustin Barrios Mangore","lat":-25.2637,"lng":-57.5759,"birth_year":1885,"death_year":1944,"city":"San Juan Bautista","nationality":"Paraguayan","era":"modern","wikidata_id":"Q317973","piece_count":69},
    {"name":"Pyotr Ilyich Tchaikovsky","lat":56.7500,"lng":53.9833,"birth_year":1840,"death_year":1893,"city":"Votkinsk","nationality":"Russian","era":"romantic","wikidata_id":"Q7315","piece_count":77},
]

with open(GEO_PATH, encoding="utf-8") as f:
    data = json.load(f)

existing = {c["name"] for c in data}
added = 0
for m in MANUAL:
    if m["name"] not in existing:
        data.append(m)
        added += 1
        print(f"  Added: {m['name']} ({m['city']})")
    else:
        print(f"  Already exists: {m['name']}")

with open(GEO_PATH, "w", encoding="utf-8") as f:
    json.dump(data, f, indent=2, ensure_ascii=False)
print(f"\nTotal: {len(data)} composers ({added} manually added)")
