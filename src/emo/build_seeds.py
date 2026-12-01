# The present code is developed during a contest called « HI!CKATHON » organized at the
# request of HEC Paris and Institut Polytechnique de Paris, in the context of the Hi ! PARIS Center
#
# Licensed under the GNU Lesser General Public License v3 (see LICENSE).
"""Build `src/emo/topic_seeds.json` from the official theme dictionary plus our own seeds.

The official dictionary (`data/dictionnaire_thematiques_parlement.xlsx`) provides, for each
of the 10 target themes, 50 terms in French, English and Italian, with a type
(single word / expression) and a polysemy flag. We turn every term into a weighted seed:

* expression (multi-word)  -> weight 1.5 (specific)
* single word              -> weight 1.0
* polysemous term          -> weight 0.5
* ubiquitous in parliament -> weight 0.1 (e.g. "Senate", "majority": present in every debate)

We then add hand-written seeds per language (US/UK/IT-specific vocabulary that the
official, France-centred dictionary misses). Run once: `python src/emo/build_seeds.py`.

The dictionary and the generated `topic_seeds.json` are organiser material and are not
redistributed in this repository.
"""
import json
import os

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DICT_PATH = os.path.join(ROOT, "data", "dictionnaire_thematiques_parlement.xlsx")
OUT_PATH = os.path.join(ROOT, "src", "emo", "topic_seeds.json")

TOPICS = [
    "Economy & employment", "Public finances", "Pensions & social",
    "Immigration & asylum", "Europe & sovereignty", "Climate & energy",
    "Health & health crisis", "Institutions & democracy", "International & defence",
    "Digital, AI & information",
]

# Terms that appear in almost every parliamentary speech regardless of the theme.
UBIQUITOUS = {
    "parlement", "parliament", "parlamento", "assemblée nationale", "national assembly",
    "camera dei deputati", "sénat", "senate", "senato", "majorité", "majority",
    "maggioranza", "opposition", "opposizione", "ordre du jour", "agenda",
    "ordine del giorno", "droit d'amendement", "right of amendment", "emendamenti",
    "groupe parlementaire", "parliamentary group", "gruppo parlamentare", "abstention",
    "astensionismo", "états-unis", "united states", "stati uniti", "procédure législative",
    "legislative procedure", "iter legislativo", "dissolution",
}
# Terms we judge too ambiguous even if not flagged as polysemous in the dictionary.
AMBIGUOUS = {
    "solidarité", "solidarity", "solidarietà", "exclusion", "esclusione sociale",
    "dépendance", "intégration", "integration", "integrazione", "invasion", "invasione",
    "adhésion", "accession", "adesione", "allocations", "benefits", "cotisations",
    "contributions", "prévention", "prevention", "prevenzione", "médias", "media",
    "cloud", "transposition", "recepimento", "visa", "visto", "constitution",
    "costituzione", "sanctions", "sanzioni", "pension", "capitalisation", "trimestres",
    "internes", "dotations", "exonération", "exemption", "esenzione", "euro",
    "nationalité", "nationality", "cittadinanza", "assimilation", "parité", "pluralisme",
    "frontières", "borders", "confini", "méditerranée", "mediterranean", "mediterraneo",
    "chine", "china", "cina", "russie", "russia",
}

# Hand-written additions: (term, weight). Written by us, by language.
EXTRA = {
    "Economy & employment": {
        "en": ["jobs", "job creation", "unemployed", "small business", "small businesses",
               "manufacturing", "wages", "workers", "workforce", "economic growth",
               "the economy", "job losses", "layoffs", "employers", "apprenticeships",
               "living wage", "productivity", "trade deficit", "tariffs", "economic recovery",
               "unemployment rate", "jobless", "factories", "entrepreneurs", "skills"],
        "fr": ["chômeurs", "entreprise", "emplois", "salaires", "travailleurs",
               "croissance économique", "tissu économique", "artisans", "commerçants",
               "industriels", "plans sociaux", "chefs d'entreprise", "activité économique",
               "SMIC", "taux de chômage", "création d'emplois", "compétitivité des entreprises"],
        "it": ["lavoro", "lavoratori", "disoccupati", "occupazione giovanile", "imprenditori",
               "piccole e medie imprese", "crescita economica", "precari", "jobs act",
               "cassa integrazione", "salari", "aziende", "posti di lavoro", "tasso di disoccupazione",
               "sviluppo economico"],
    },
    "Public finances": {
        "en": ["deficit", "national debt", "debt ceiling", "appropriations bill",
               "balanced budget", "taxpayer", "taxpayers", "tax relief", "tax code",
               "spending cuts", "sequestration", "treasury", "chancellor of the exchequer",
               "spending review", "council tax", "income tax", "fiscal", "the budget",
               "trillion", "IRS", "tax breaks", "estate tax", "government spending"],
        "fr": ["dette", "déficit", "impôts", "fiscal", "fiscale", "budgétaire", "dépense publique",
               "niche fiscale", "contribuable", "recettes", "taxe d'habitation",
               "rapporteur général", "PLF", "mission budgétaire", "crédits de paiement",
               "autorisations d'engagement"],
        "it": ["tasse", "fiscale", "debito", "deficit", "spending review", "manovra",
               "legge di stabilità", "evasori", "tributi", "gettito", "copertura finanziaria",
               "ragioneria generale", "IMU", "IRPEF", "cuneo fiscale"],
    },
    "Pensions & social": {
        "en": ["social security", "welfare", "universal credit", "food stamps", "SNAP",
               "child poverty", "housing benefit", "disability benefits", "pensioners",
               "state pension", "retirees", "seniors", "low-income families",
               "welfare reform", "unemployment benefits", "child care", "childcare",
               "carers", "social care", "poverty", "safety net", "the poor",
               "tax credits", "means-tested", "pension credit"],
        "fr": ["retraités", "pensions", "minima sociaux", "pauvres", "prestations",
               "sécurité sociale", "personnes âgées", "personnes handicapées", "allocataires",
               "insertion", "aide sociale", "PLFSS", "branche vieillesse", "cotisations sociales"],
        "it": ["pensionati", "pensioni", "INPS", "reddito di cittadinanza", "welfare",
               "previdenza", "quota 100", "legge fornero", "esodati", "povertà assoluta",
               "famiglie in difficoltà", "persone con disabilità", "anziani", "assegno unico"],
    },
    "Immigration & asylum": {
        "en": ["illegal immigrants", "illegal immigration", "illegal aliens", "border security",
               "border wall", "deportation", "deportations", "DACA", "dreamers", "green card",
               "undocumented", "immigration reform", "amnesty", "asylum seekers",
               "small boats", "channel crossings", "immigration system", "visas",
               "border patrol", "ICE", "refugee", "sanctuary cities", "net migration",
               "immigrant", "home office"],
        "fr": ["étrangers", "migrants", "migratoire", "migratoires", "clandestins",
               "demandeur d'asile", "réfugié", "titres de séjour", "expulsions",
               "centres de rétention", "reconduites", "mineurs isolés", "OFII",
               "politique migratoire", "pression migratoire"],
        "it": ["immigrati", "clandestini", "sbarchi", "profughi", "richiedenti asilo",
               "accoglienza", "decreto sicurezza", "rimpatri", "extracomunitari",
               "scafisti", "ONG", "migratorio", "migratori", "CIE", "CPR", "ius scholae"],
    },
    "Europe & sovereignty": {
        "en": ["european union", "brussels", "single market", "customs union",
               "withdrawal agreement", "leave the eu", "the eu", "EU", "EEC",
               "european community", "maastricht", "lisbon treaty", "eurozone",
               "single currency", "brexit", "european court", "sovereignty",
               "member states", "european commission", "eu membership", "backstop",
               "northern ireland protocol", "common market", "council of ministers"],
        "fr": ["européenne", "européen", "européens", "union européenne", "bruxelles",
               "commission européenne", "souveraineté", "zone euro", "politique agricole",
               "directive", "droit européen", "fonds structurels", "eurodéputés"],
        "it": ["europea", "europeo", "unione europea", "bruxelles", "sovranità",
               "commissione europea", "fiscal compact", "PNRR", "eurozona", "trattati europei",
               "fondi strutturali", "MES", "recovery plan"],
    },
    "Climate & energy": {
        "en": ["climate change", "renewable", "renewables", "emissions", "carbon", "clean energy",
               "fracking", "keystone", "EPA", "net zero", "energy prices", "offshore wind",
               "fossil fuel", "greenhouse gas", "environmental protection", "energy bills",
               "gas prices", "oil prices", "energy independence", "solar", "drilling",
               "clean air", "clean water", "environmental", "nuclear power"],
        "fr": ["écologique", "environnemental", "environnementale", "énergie", "énergétique",
               "renouvelables", "carbone", "émissions", "nucléaire", "électricité", "EDF",
               "transition", "climatique", "éolien", "gaz", "carburants"],
        "it": ["ambientale", "energia", "energetico", "energetica", "rinnovabili", "emissioni",
               "inquinamento", "clima", "climatico", "climatici", "carbone", "gas", "bollette",
               "dissesto idrogeologico", "ilva", "green deal"],
    },
    "Health & health crisis": {
        "en": ["NHS", "medicare", "medicaid", "affordable care act", "obamacare",
               "health care", "healthcare", "patients", "GP", "GPs", "opioid", "opioids",
               "covid", "pandemic", "hospitals", "doctors", "nurses", "prescription drugs",
               "health insurance", "mental health", "cancer", "vaccine", "vaccines",
               "public health", "A&E"],
        "fr": ["santé", "malades", "patients", "hôpitaux", "covid", "médecin", "médecins",
               "soins", "sanitaire", "soignants", "pandémie", "vaccins", "cancer",
               "hospitalier", "hospitalière", "assurance maladie", "médicament"],
        "it": ["sanità", "sanitario", "sanitaria", "ospedali", "covid", "pazienti", "malati",
               "medici", "infermieri", "vaccini", "pandemia", "servizio sanitario nazionale",
               "cure", "tumori"],
    },
    "Institutions & democracy": {
        "en": ["filibuster", "impeachment", "electoral", "voting rights", "campaign finance",
               "house of lords reform", "devolution", "elections", "democracy",
               "democratic process", "electoral reform", "referendum", "supreme court",
               "separation of powers", "constitutional", "election", "voters",
               "redistricting", "gerrymandering", "lobbying", "standing orders",
               "parliamentary standards", "electoral commission", "first past the post",
               "rule of law"],
        "fr": ["démocratie", "démocratique", "élections", "électoral", "électorale", "élus",
               "constitutionnel", "constitutionnelle", "institutions", "république",
               "référendum", "proportionnelle", "49-3", "49.3", "décentralisation",
               "collectivités locales", "vie publique"],
        "it": ["democrazia", "democratico", "democratica", "elezioni", "elettorale",
               "legge elettorale", "costituzionale", "istituzioni", "referendum",
               "riforma costituzionale", "questione di fiducia", "voto di fiducia",
               "decreti legge", "decretazione d'urgenza", "regioni", "autonomia differenziata"],
    },
    "International & defence": {
        "en": ["troops", "armed forces", "iraq", "afghanistan", "NATO", "terrorism", "terrorist",
               "terrorists", "al qaeda", "ISIS", "veterans", "pentagon", "ministry of defence",
               "trident", "military", "defense", "defence", "foreign policy", "iran",
               "north korea", "syria", "ukraine", "israel", "soldiers", "national security"],
        "fr": ["armée", "armées", "soldats", "défense", "terrorisme", "terroriste",
               "militaire", "guerre", "OTAN", "diplomatique", "conflit", "opérations extérieures",
               "ukraine", "russie", "israël", "gaza", "syrie", "mali"],
        "it": ["difesa", "militare", "militari", "forze armate", "guerra", "terrorismo",
               "missione", "missioni internazionali", "NATO", "afghanistan", "libia", "iraq",
               "ucraina", "israele", "politica estera", "esteri"],
    },
    "Digital, AI & information": {
        "en": ["internet", "broadband", "cyber", "cybersecurity", "online", "data protection",
               "social media", "technology companies", "tech companies", "net neutrality",
               "artificial intelligence", "digital", "privacy", "facebook", "google",
               "encryption", "press freedom", "freedom of the press", "BBC", "broadcasting",
               "disinformation", "misinformation", "online harms", "telecommunications"],
        "fr": ["numérique", "numériques", "internet", "données", "plateformes", "réseaux sociaux",
               "intelligence artificielle", "cybersécurité", "presse", "audiovisuel", "journalistes",
               "désinformation", "haut débit", "fibre", "en ligne", "télécommunications"],
        "it": ["digitale", "digitali", "internet", "banda larga", "dati", "piattaforme",
               "social", "informazione", "giornalisti", "RAI", "intelligenza artificiale",
               "cybersicurezza", "privacy", "editoria", "telecomunicazioni"],
    },
}


# Per-language corrections found during the M2 audit (stem collisions, party names,
# generic words). DROP: removed; REWEIGHT: forced weight.
DROP = {
    "it": {"dati", "visto", "mali", "media", "cure", "social", "missione", "esteri",
           "democratico", "democratica", "mes", "ong", "ice", "asilo"},
    "fr": {"mali"},
    "en": {"skills", "mali"},
}
REWEIGHT = {
    "fr": {"euro": 0.2, "république": 0.2, "élus": 0.5, "étrangers": 0.5, "institutions": 0.5,
           "emplois": 0.5, "transition": 0.5, "recettes": 0.5, "rapporteur général": 0.5,
           "énergie": 0.5, "presse": 0.5, "données": 0.5, "urgences": 0.3},
    "en": {"seniors": 0.3, "contributions": 0.3, "local authorities": 0.5, "retirement": 0.5,
           "home office": 0.3, "workers": 0.5, "growth": 0.5, "member states": 0.5,
           "investment": 0.5, "the budget": 1.0, "taxpayers": 0.5, "taxpayer": 0.5,
           "election": 0.5, "elections": 0.5, "constitutional": 0.5, "online": 0.5,
           "exports": 0.5, "treasury": 0.5, "businesses": 0.3, "business": 0.3, "jobs": 0.5, "veterans": 0.5, "china": 0.5, "remain": 0.0},
    "it": {"lavoro": 0.5, "regioni": 0.3, "euro": 0.2, "europeo": 0.5, "europea": 0.5,
           "istituzioni": 0.5, "informazione": 0.5, "decreti legge": 0.5, "elettorale": 0.5},
}


def main() -> None:
    xls = pd.ExcelFile(DICT_PATH)
    seeds: dict = {}
    for topic, sheet in zip(TOPICS, xls.sheet_names):
        d = xls.parse(sheet, header=2)
        per_lang = {"fr": {}, "en": {}, "it": {}}
        for _, r in d.iterrows():
            is_expr = str(r["Type"]).strip().lower().startswith("expr")
            poly = str(r["Polysémique"]).strip().lower() == "oui"
            for lang, col in (("fr", "Terme (FR)"), ("en", "English"), ("it", "Italiano")):
                term = str(r[col]).strip()
                if not term or term == "nan":
                    continue
                low = term.lower()
                w = 1.5 if (is_expr or " " in term) else 1.0
                if poly or low in AMBIGUOUS:
                    w = 0.5
                if low in UBIQUITOUS:
                    w = 0.1
                per_lang[lang][term] = max(per_lang[lang].get(term, 0.0), w)
        for lang, terms in EXTRA[topic].items():
            for t in terms:
                low = t.lower()
                w = 1.5 if " " in t else 1.0
                if low in AMBIGUOUS:
                    w = 0.5
                if low in UBIQUITOUS:
                    w = 0.1
                # keep the official weight if the term already exists
                existing = {k.lower(): k for k in per_lang[lang]}
                if low in existing:
                    continue
                per_lang[lang][t] = w
        for lang in per_lang:
            for t in list(per_lang[lang]):
                low = t.lower()
                if low in DROP.get(lang, set()):
                    del per_lang[lang][t]
                elif low in REWEIGHT.get(lang, {}):
                    per_lang[lang][t] = REWEIGHT[lang][low]
            per_lang[lang] = {t: w for t, w in per_lang[lang].items() if w > 0}
        seeds[topic] = {lang: sorted([[t, w] for t, w in v.items()]) for lang, v in per_lang.items()}
    meta = {
        "_doc": ("Seed lexicons per theme and language: [term, weight]. Source: official "
                 "Hi!ckathon theme dictionary (FR/EN/IT) + hand-written additions (team). "
                 "Weights: expression 1.5, word 1.0, polysemous/ambiguous 0.5, "
                 "ubiquitous in parliament 0.1."),
        "topics": TOPICS,
        "seeds": seeds,
    }
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    for t in TOPICS:
        print(t, {k: len(v) for k, v in seeds[t].items()})


if __name__ == "__main__":
    main()
