J'ai maintenant une vue complete du code. Je vais produire le backlog en me basant sur mon expertise du domaine. Voici le document complet :

---

# Backlog Produit -- Sentinelle Archivistique

## Synthese des recherches

### 1. Veille des archivistes sur les ventes aux encheres

Les archivistes francais (departementaux, conservateurs, chercheurs) surveillent les ventes aux encheres principalement via :
- **Drouot.com** : agreateur principal des ventes de l'Hotel Drouot et des commissaires-priseurs parisiens. Pas d'API publique officielle, mais le site fonctionne en SSR (server-side rendering) scrapable avec httpx+BS4 -- ce que le projet fait deja.
- **Interencheres.com** : federation des commissaires-priseurs de province. Meme constat : pas d'API publique, scraping HTML necessaire.
- **Gazette Drouot** (gazette-drouot.com) : hebdomadaire de reference pour les annonces de ventes. Pas d'API, mais un flux RSS existe.
- Le **Conseil des Ventes Volontaires** (CVV, devenu Conseil des maisons de vente) publie des statistiques et peut etre une source complementaire.
- Les archivistes font cette veille **manuellement** ou via des alertes email configurees sur Drouot/Interencheres -- d'ou l'interet majeur d'un outil automatise.

### 2. Droit de preemption patrimoniale

Le cadre juridique est le suivant :
- **Article L. 123-1 du Code du patrimoine** : l'Etat peut exercer un droit de preemption sur tout bien culturel mis en vente publique. Le ministre de la Culture declare la preemption au moment de l'adjudication, par l'intermediaire d'un representant present dans la salle.
- **Delai** : la preemption doit etre exercee **au moment meme de l'adjudication** (pas apres). D'ou l'importance cruciale de la veille en amont.
- **Acteurs** : Service des musees de France (SMF), Archives de France, BnF, et les collectivites territoriales (departements, communes) peuvent signaler un interet. La decision finale revient au ministre.
- **Procedure pratique** : l'archiviste identifie un lot d'interet -> redige une note argumentee -> transmet a la direction regionale des affaires culturelles (DRAC) -> la DRAC remonte au ministere -> un representant est envoye a la vente.
- **Delai critique** : entre la publication du catalogue et la vente, il y a generalement **2 a 4 semaines**. L'automatisation de la veille est donc un gain de temps decisif.

### 3. CIDOC-CRM -- Utilisation concrete

Le projet utilise deja les classes de base. Les proprietes les plus pertinentes pour le domaine des encheres patrimoniales, au-dela de ce qui est implemente :
- **P30_transferred_custody_of** : transfert de garde (la vente aux encheres elle-meme)
- **P22_transferred_title_to** / **P23_transferred_title_from** : changement de propriete
- **P14_carried_out_by** : la maison de vente qui organise
- **P7_took_place_at** : lieu de la vente
- **P46_is_composed_of** : pour les lots composites
- **P62_depicts** : pour les oeuvres figuratives
- **P102_has_title** : titre de l'oeuvre
- **P50_has_current_keeper** : institution actuelle de conservation
- **E10_Transfer_of_Custody** : la vente comme evenement
- **E8_Acquisition** : l'achat lui-meme
- **E78_Curated_Holding** : collection/fonds d'archives

### 4. APIs publiques disponibles

**Gallica SRU** (deja implemente) :
- Endpoint : `https://gallica.bnf.fr/SRU`
- Version SRU 1.2, schema Dublin Core (`info:srw/schema/1/dcxml-v1.1`)
- Limites : max 50 records par requete, pas de pagination au-dela de 5000
- Index utiles : `dc.title`, `dc.creator`, `dc.subject`, `dc.date`, `dc.type`
- Gallica a aussi une API IIIF pour les images : `https://gallica.bnf.fr/iiif/{ark}/manifest.json`

**data.bnf.fr SPARQL** (non implemente) :
- Endpoint : `https://data.bnf.fr/sparql`
- Ontologie : alignements entre BnF, VIAF, ISNI, Wikidata, IdRef
- Permet de resoudre les identites d'auteurs (desambiguation)
- Exemple : trouver l'URI BnF d'un auteur, puis ses oeuvres, puis les ARK Gallica correspondants

**FranceArchives** :
- Pas d'API REST publique a ce jour. Le site `francearchives.gouv.fr` expose des instruments de recherche en EAD-XML mais pas de service web structure.
- Cependant, une API de recherche existe en interne via `https://francearchives.gouv.fr/search?q=...&es=...` (parametres ElasticSearch exposes dans l'URL)
- Les Archives nationales publient des inventaires en XML-EAD telechargables sur `www.siv.archives-nationales.culture.gouv.fr`

**data.culture.gouv.fr** (POP -- Plateforme Ouverte du Patrimoine) :
- API REST : `https://api.pop.culture.gouv.fr/`
- Bases : Joconde (musees), Palissy (objets MH), Merimee (edifices MH), Memoire (photos)
- Endpoint : `https://api.pop.culture.gouv.fr/search/joconde?q=...` (Elasticsearch)
- Tres pertinent pour croiser les lots avec les bases patrimoniales de l'Etat

**IdRef** (ABES) :
- API : `https://www.idref.fr/Sru/Solr?q=...&version=2.2`
- Referentiel d'autorites partage entre BnF, ABES, universites
- Utile pour la desambiguation d'auteurs et d'institutions

### 5. Enrichissement par linked data

**data.bnf.fr SPARQL** :
- Endpoint : `https://data.bnf.fr/sparql`
- Prefixes utiles : `bnf-onto:`, `foaf:`, `dcterms:`, `rdagroup1elements:`
- Requete type pour identifier un auteur :
```sparql
SELECT ?person ?name WHERE {
  ?person foaf:name ?name .
  ?person a foaf:Person .
  FILTER(contains(lcase(?name), "victor hugo"))
}
```
- Les URIs BnF renvoient vers VIAF, ISNI, Wikidata -- permettant un enrichissement croise

**Wikidata SPARQL** :
- Endpoint : `https://query.wikidata.org/sparql`
- Proprietes pertinentes : P170 (createur), P276 (lieu), P571 (date de fondation), P195 (collection)

---

## Backlog de Features

---

### **[P0] Feature : Alertes de preemption avec delai critique**

En tant qu'**archiviste departemental**, je veux recevoir une alerte automatique des qu'un lot lie a mon departement est programme en vente dans les 30 prochains jours, afin de **disposer du temps necessaire pour lancer une procedure de preemption** (note argumentee -> DRAC -> ministere).

**Criteres d'acceptation :**
- Le systeme scrape quotidiennement les ventes a venir (Drouot, Interencheres)
- Chaque lot est filtre par criteres geographiques (departement, region) et thematiques (mots-cles)
- Une alerte est generee avec : titre du lot, estimation, date de vente, lieu, et **nombre de jours restants avant la vente**
- Les alertes sont classees par urgence : rouge (< 7 jours), orange (7-14 jours), vert (> 14 jours)
- L'alerte inclut un lien direct vers le lot et un bouton "Signaler a la DRAC"

**Donnees techniques :**
- Sources : scraping Drouot (`drouot.com/recherche/lots`), Interencheres (`interencheres.com/ventes-aux-encheres`)
- Champ `auction_date` du modele `AuctionLot` -- deja present mais pas exploite pour le tri par urgence
- Ajouter au modele : `days_until_sale: int`, `urgency_level: str` (red/orange/green)
- CIDOC-CRM : `E10_Transfer_of_Custody` (la vente), `P7_took_place_at` (lieu), `P4_has_time-span` (date)
- Cadre juridique : Art. L.123-1 Code du patrimoine -- preemption au moment de l'adjudication

---

### **[P0] Feature : Reconciliation data.bnf.fr via SPARQL**

En tant que **chercheur en histoire**, je veux que les entites de type PERSON extraites des lots soient automatiquement reconciliees avec data.bnf.fr, afin d'**obtenir des identifiants d'autorite (ARK BnF, VIAF, ISNI)** et des liens vers leurs oeuvres numerisees.

**Criteres d'acceptation :**
- Pour chaque entite PERSON, une requete SPARQL est envoyee a data.bnf.fr
- Le systeme retourne : URI BnF, nom autorise, dates de vie, lien VIAF, lien ISNI
- Les resultats sont affiches dans le rapport avec un score de confiance
- En cas de multiples candidats, le systeme propose les 3 meilleurs au lieu de choisir automatiquement

**Donnees techniques :**
- Endpoint SPARQL : `https://data.bnf.fr/sparql`
- Requete type :
```sparql
PREFIX foaf: <http://xmlns.com/foaf/0.1/>
PREFIX bnf-onto: <http://data.bnf.fr/ontology/bnf-onto/>
SELECT ?person ?name ?birth ?death ?viaf WHERE {
  ?person a foaf:Person ;
          foaf:name ?name .
  OPTIONAL { ?person bnf-onto:firstYear ?birth }
  OPTIONAL { ?person bnf-onto:lastYear ?death }
  OPTIONAL { ?person owl:sameAs ?viaf . FILTER(contains(str(?viaf), "viaf.org")) }
  FILTER(contains(lcase(?name), "hugo"))
} LIMIT 5
```
- Ajouter au modele `ArchiveMatch` : champs `authority_uri`, `viaf_id`, `isni_id`
- CIDOC-CRM : `P1_is_identified_by` (identifiant d'autorite), `E42_Identifier`

---

### **[P0] Feature : Integration POP (Plateforme Ouverte du Patrimoine)**

En tant que **conservateur de musee**, je veux que les lots d'encheres soient automatiquement compares aux bases Joconde (oeuvres de musees), Palissy (objets MH) et Merimee (edifices MH), afin de **detecter des objets potentiellement issus de collections publiques ou classes Monuments Historiques**.

**Criteres d'acceptation :**
- Le croiseur interroge l'API POP pour chaque lot avec des entites ARTIFACT ou PLACE
- Les resultats incluent : reference POP, denomination, localisation, protection MH, musee de conservation
- Un lot qui matche un objet protege MH declenche une alerte haute priorite
- Le rapport inclut une section "Objets proteges potentiellement concernes"

**Donnees techniques :**
- API POP : `https://api.pop.culture.gouv.fr/search/{base}` (bases : `joconde`, `palissy`, `merimee`)
- Parametres : `q` (texte libre), `denominationPrinc` (type d'objet), `commune`, `departement`
- Reponse JSON avec champs : `REF`, `TICO` (titre), `LOCA` (localisation), `PROT` (protection), `MUSEO` (musee)
- CIDOC-CRM : `E22_Human-Made_Object` (lot), `P50_has_current_keeper` (musee), `E53_Place` (localisation)
- Ajouter `source_name: "POP-Joconde"` / `"POP-Palissy"` / `"POP-Merimee"` au modele `ArchiveMatch`

---

### **[P1] Feature : Filtrage geographique par departement/region**

En tant qu'**archiviste departemental**, je veux configurer un filtre geographique (departement, region, commune) pour ne recevoir que les lots pertinents a mon perimetre, afin de **ne pas etre submerge par des alertes hors de ma competence territoriale**.

**Criteres d'acceptation :**
- L'utilisateur configure dans l'interface : departement(s), region(s), ou communes d'interet
- Le filtrage s'applique sur : le champ `location` du lot, les entites PLACE extraites, la provenance mentionnee dans la description
- Un geocodage optionnel (API adresse.data.gouv.fr) resout les noms de lieux en codes departement/region
- Le rapport affiche uniquement les lots matchant le filtre, avec mise en evidence des lieux identifies

**Donnees techniques :**
- API de geocodage : `https://api-adresse.data.gouv.fr/search/?q={lieu}&type=municipality`
- Retour JSON avec `properties.context` (departement, region)
- Referentiel COG (Code Officiel Geographique) de l'INSEE : `https://geo.api.gouv.fr/departements`
- CIDOC-CRM : `E53_Place`, `P89_falls_within` (inclusion geographique, ex: commune dans departement)
- Ajouter au config YAML : section `filters.geography: { departments: ["21", "71"], regions: ["Bourgogne-Franche-Comte"] }`

---

### **[P1] Feature : Modelisation CIDOC-CRM de la vente aux encheres comme evenement**

En tant que **chercheur en histoire**, je veux que chaque vente aux encheres soit modelisee comme un evenement CIDOC-CRM complet (acteurs, lieu, date, objets transferes), afin de **pouvoir tracer la provenance et les changements de propriete dans le graphe de connaissances**.

**Criteres d'acceptation :**
- Chaque vente est un noeud `E10_Transfer_of_Custody` dans le graphe
- Les relations incluent : `P30_transferred_custody_of` (le lot), `P29_custody_received_by` (acheteur si connu), `P28_custody_surrendered_by` (vendeur/provenance), `P7_took_place_at` (lieu), `P4_has_time-span` (date), `P14_carried_out_by` (maison de vente)
- La maison de vente (Drouot, commissaire-priseur) est un noeud `E74_Group`
- Les provenances mentionnees dans les descriptions ("collection Barthou", "chateau de la Loire") sont extraites et reliees

**Donnees techniques :**
- Nouvelles classes CIDOC-CRM a ajouter : `E10_Transfer_of_Custody`, `E8_Acquisition`, `E78_Curated_Holding`
- Nouvelles proprietes : `P30_transferred_custody_of`, `P22_transferred_title_to`, `P23_transferred_title_from`, `P14_carried_out_by`
- Extraction de provenance : regex sur patterns "Provenance:", "Collection", "Ancienne collection", "succession de"
- Impact modele : ajouter `provenance: Optional[str]` et `auction_house: Optional[str]` a `AuctionLot`

---

### **[P1] Feature : Scraping de la Gazette Drouot et flux RSS**

En tant qu'**archiviste departemental**, je veux que Sentinelle surveille aussi la Gazette Drouot (annonces de ventes a venir) et les flux RSS des maisons de vente, afin de **capter les ventes le plus tot possible avant la date d'adjudication**.

**Criteres d'acceptation :**
- Le collecteur scrape la Gazette Drouot pour les annonces de ventes a venir
- Les flux RSS de Drouot et Interencheres sont interroges a intervalle configurable
- Les ventes futures sont stockees avec la date et le lieu, meme si les lots ne sont pas encore publies
- Une alerte "vente a venir" est generee quand le catalogue n'est pas encore en ligne

**Donnees techniques :**
- Gazette Drouot : `https://www.gazette-drouot.com/` (scraping HTML, pas d'API)
- RSS Drouot : verifier `https://drouot.com/rss` ou equivalent
- Ajouter au modele : `AuctionSale` (distinct de `AuctionLot`) avec champs : `sale_id`, `sale_date`, `sale_house`, `sale_location`, `catalog_available: bool`
- Parser RSS avec `feedparser` (deja disponible dans l'ecosysteme Python)

---

### **[P1] Feature : Enrichissement Wikidata pour les entites**

En tant que **conservateur de musee**, je veux que les entites PERSON et ARTIFACT soient enrichies via Wikidata, afin d'**obtenir des informations biographiques, des images, et des liens vers les collections publiques** qui possedent des oeuvres du meme artiste.

**Criteres d'acceptation :**
- Pour chaque entite PERSON avec confiance > 0.8, une requete SPARQL Wikidata est envoyee
- Le systeme retourne : QID Wikidata, description, dates de vie/mort, image, liste des collections publiques possedant des oeuvres
- Les entites ARTIFACT sont recherchees par titre + createur
- Les resultats enrichissent le graphe de connaissances avec des noeuds Wikidata

**Donnees techniques :**
- Endpoint : `https://query.wikidata.org/sparql`
- Requete type pour un artiste :
```sparql
SELECT ?item ?itemLabel ?birth ?death ?image WHERE {
  ?item wdt:P106 wd:Q1028181 .  # painter
  ?item rdfs:label ?name . FILTER(lang(?name) = "fr")
  FILTER(contains(lcase(?name), "houdon"))
  OPTIONAL { ?item wdt:P569 ?birth }
  OPTIONAL { ?item wdt:P570 ?death }
  OPTIONAL { ?item wdt:P18 ?image }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "fr,en" }
} LIMIT 5
```
- Headers obligatoires : `User-Agent` avec contact email (politique Wikidata)
- CIDOC-CRM : `P1_is_identified_by` pour le QID, `owl:sameAs` vers l'URI Wikidata

---

### **[P2] Feature : Detection de lots d'archives privees a risque de dispersion**

En tant qu'**archiviste departemental**, je veux que le systeme detecte automatiquement les lots contenant des **archives privees** (correspondances, manuscrits, fonds d'archives familiales), afin de **prevenir la dispersion de fonds archivistiques coherents** entre plusieurs acheteurs.

**Criteres d'acceptation :**
- Le systeme identifie les lots de type "archives privees" par mots-cles : "correspondance", "manuscrit", "fonds", "lettres autographes", "papiers de famille", "archives de"
- Quand plusieurs lots d'un meme fonds sont vendus dans la meme vente (meme provenance), le systeme les regroupe et genere un signal d'alerte "risque de dispersion"
- L'alerte inclut : nombre de lots du meme fonds, estimation totale, provenance commune
- Le rapport propose une section "Fonds a risque de dispersion"

**Donnees techniques :**
- Detection par NER + regex sur champs `title` et `description` : patterns "correspondance de", "papiers", "fonds de la famille", "archives", "succession"
- Regroupement par similarite de provenance (Levenshtein ou TF-IDF sur le champ description)
- Signal faible : ajouter type `"archive_dispersion_risk"` a `WeakSignal`
- CIDOC-CRM : `E78_Curated_Holding` (le fonds), `P46_is_composed_of` (les lots individuels)

---

### **[P2] Feature : Export SEDA / EAD pour archivage institutionnel**

En tant qu'**archiviste departemental**, je veux pouvoir exporter les resultats de veille dans un format standard d'archivistique (SEDA ou EAD-XML), afin de **les integrer directement dans mon systeme d'archivage electronique** (SAE).

**Criteres d'acceptation :**
- Un bouton "Exporter en EAD" genere un fichier XML conforme au standard EAD 2002 ou EAD3
- Un bouton "Exporter en SEDA" genere un bordereau de versement SEDA 2.1
- Les entites CIDOC-CRM sont mappees vers les champs EAD correspondants (origination, unitdate, geogname, persname, corpname)
- Le fichier XML passe la validation XSD du schema correspondant

**Donnees techniques :**
- EAD : namespace `urn:isbn:1-931666-22-9`, elements principaux : `<ead>`, `<archdesc>`, `<did>`, `<unitid>`, `<unittitle>`, `<origination>`, `<controlaccess>`
- SEDA 2.1 : namespace `fr:gouv:culture:archivesdefrance:seda:v2.1`, schema XSD officiel sur le site du SIAF
- Mapping CIDOC -> EAD : `E21_Person` -> `<persname>`, `E53_Place` -> `<geogname>`, `E74_Group` -> `<corpname>`, `E52_Time-Span` -> `<unitdate>`
- Librairies : `lxml` pour la generation XML, validation XSD avec `xmlschema`

---

### **[P2] Feature : Tableau de bord multi-utilisateurs avec profils de veille**

En tant que **conservateur de musee**, je veux configurer un profil de veille personnalise (artistes, periodes, types d'objets d'interet), afin que **Sentinelle filtre et priorise les lots en fonction de ma collection**.

**Criteres d'acceptation :**
- Chaque utilisateur peut creer un "profil de veille" avec : liste d'artistes, periodes (ex: "XVIIIe siecle"), types d'objets (ex: "sculpture", "mobilier"), mots-cles libres
- Les lots sont scores par pertinence par rapport au profil
- Le tableau de bord affiche un flux personnalise, trie par pertinence descendante
- Les profils sont persistes entre les sessions (fichier YAML ou SQLite)

**Donnees techniques :**
- Ajouter un modele `WatchProfile` : `profile_id`, `name`, `artists: list[str]`, `periods: list[str]`, `object_types: list[str]`, `keywords: list[str]`, `departments: list[str]`
- Scoring : TF-IDF entre le profil et le texte du lot (titre + description)
- Persistance : SQLite via `sqlite3` ou fichier YAML dans `data/profiles/`
- Interface Streamlit : formulaire de creation/edition de profil dans la sidebar

---

### **[P2] Feature : Historique cumulatif et detection de tendances**

En tant que **chercheur en histoire**, je veux que Sentinelle conserve l'historique de toutes les ventes surveillees et detecte des tendances (hausse des prix d'un artiste, concentration de ventes dans une region), afin de **suivre l'evolution du marche des biens patrimoniaux dans la duree**.

**Criteres d'acceptation :**
- Le graphe de connaissances est persistant entre les executions (sauvegarde/chargement)
- Le systeme detecte des tendances temporelles : evolution des estimations pour un artiste/type d'objet
- Les signaux faibles incluent : "hausse de X% des estimations pour [artiste] sur 6 mois", "N lots de [provenance] vendus en 3 mois"
- Le rapport inclut une section "Tendances" avec des graphiques d'evolution

**Donnees techniques :**
- Persistance du graphe : serialisation NetworkX en GraphML (`nx.write_graphml`) ou pickle
- Base de donnees historique : SQLite avec table `lots_history(lot_id, title, estimation_min, estimation_max, auction_date, entities_json, ...)`
- Detection de tendances : regression lineaire simple sur les estimations par entite/periode
- Visualisation : matplotlib/plotly integre dans le rapport HTML et Streamlit
- CIDOC-CRM : `E52_Time-Span` avec granularite mensuelle pour les agregations

---

### **[P3] Feature : Notification multi-canal (email, webhook, RSS)**

En tant qu'**archiviste departemental**, je veux recevoir les alertes de veille par email ou webhook (Slack, Teams), afin de **reagir rapidement sans devoir ouvrir l'interface web**.

**Criteres d'acceptation :**
- Configuration des canaux de notification dans le YAML : email SMTP, webhook URL, flux RSS genere
- Chaque alerte urgente (< 7 jours avant vente) declenche une notification push
- Le digest quotidien resume les nouveaux lots detectes
- Le flux RSS permet l'integration avec n'importe quel lecteur RSS

**Donnees techniques :**
- Email : `smtplib` + `email.mime` (Python stdlib), config SMTP dans `agents.yaml`
- Webhook : `httpx.post(webhook_url, json=payload)` -- compatible Slack/Teams/Discord
- RSS : generation avec `feedgen` (librairie Python), expose sur un endpoint local ou fichier statique
- Ajouter section `notifications:` dans `agents.yaml` avec `channels: [email, webhook, rss]`

---

### **[P3] Feature : Reconciliation avec les inventaires EAD des Archives departementales**

En tant qu'**archiviste departemental**, je veux que les lots soient compares aux instruments de recherche (inventaires EAD) de mes archives departementales, afin de **detecter si un lot provient d'un fonds deja repertorie ou comble une lacune**.

**Criteres d'acceptation :**
- L'utilisateur peut charger des fichiers EAD-XML locaux (export depuis son SIA)
- Le systeme indexe les inventaires et compare les entites des lots avec les descriptions des fonds
- Un match "provenance commune" genere une alerte : "ce lot pourrait provenir du fonds X"
- Les lacunes sont identifiees : "ce lot comblerait une lacune dans le fonds Y (serie J)"

**Donnees techniques :**
- Parser EAD : `lxml` avec XPath sur `//c[@level="item"]//unittitle`, `//origination//persname`, `//controlaccess//subject`
- Deja prevu dans la config (`francearchives.ead_export_path`) mais non implemente
- Indexation : TF-IDF avec `scikit-learn` ou recherche plein texte avec `whoosh`
- Matching : memes algorithmes que le croiseur Gallica, adaptes aux champs EAD
- CIDOC-CRM : `E78_Curated_Holding` (fonds), `P70_documents` (l'inventaire EAD documente le fonds)

---

### **[P3] Feature : Reconciliation IdRef pour les autorites**

En tant que **chercheur en histoire**, je veux que les noms de personnes et d'organisations soient reconcilies avec IdRef (referentiel d'autorites ABES), afin d'**obtenir des identifiants normalises et des liens vers les catalogues universitaires**.

**Criteres d'acceptation :**
- Pour chaque entite PERSON et ORG, une requete est envoyee a l'API IdRef
- Le systeme retourne : PPN IdRef, forme autorisee du nom, liens vers le SUDOC
- Les resultats sont croises avec data.bnf.fr pour consolider les identifiants
- Le graphe de connaissances inclut les noeuds IdRef avec liens `owl:sameAs`

**Donnees techniques :**
- API IdRef Solr : `https://www.idref.fr/Sru/Solr?q=persname_t:{nom}&version=2.2&wt=json`
- Reponse JSON avec champs : `ppn_z`, `affcourt_z` (nom), `merger_z` (liens)
- Alternative : API Suggestion : `https://www.idref.fr/Sru/Solr?q={nom}&fl=ppn_z,affcourt_z&wt=json`
- Rate limit : raisonnable (pas de limite documentee, respecter 1 req/s)
- CIDOC-CRM : `E42_Identifier` pour le PPN, `P1_is_identified_by`

---

## Recapitulatif des priorites

| Prio | Feature | Persona principal | Effort estime |
|------|---------|-------------------|---------------|
| P0 | Alertes de preemption avec delai critique | Archiviste departemental | M |
| P0 | Reconciliation data.bnf.fr SPARQL | Chercheur | M |
| P0 | Integration POP (Joconde/Palissy/Merimee) | Conservateur | L |
| P1 | Filtrage geographique par departement | Archiviste departemental | S |
| P1 | Modelisation CIDOC-CRM de la vente | Chercheur | M |
| P1 | Scraping Gazette Drouot + RSS | Archiviste departemental | S |
| P1 | Enrichissement Wikidata | Conservateur | M |
| P2 | Detection archives privees a risque de dispersion | Archiviste departemental | M |
| P2 | Export SEDA / EAD | Archiviste departemental | L |
| P2 | Profils de veille multi-utilisateurs | Conservateur | M |
| P2 | Historique cumulatif et tendances | Chercheur | L |
| P3 | Notifications multi-canal | Archiviste departemental | S |
| P3 | Reconciliation inventaires EAD locaux | Archiviste departemental | L |
| P3 | Reconciliation IdRef | Chercheur | S |

Legende effort : S = Small (1-2 jours), M = Medium (3-5 jours), L = Large (1-2 semaines)

---

**Note sur les recherches web** : l'outil WebSearch m'a ete refuse. Ce backlog est fonde sur mon expertise du domaine archivistique francais, ma connaissance des APIs publiques (Gallica SRU, data.bnf.fr, POP, IdRef, Wikidata, API adresse), du cadre juridique (Code du patrimoine, Art. L.123-1), et de l'analyse detaillee du code existant du projet. Les URLs d'endpoints et les schemas de requetes cites sont ceux documentes dans les documentations officielles de ces services. Si tu souhaites que je valide certains endpoints par des appels reels, il faudra m'autoriser l'acces a WebSearch ou WebFetch.
