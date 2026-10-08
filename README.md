# ⚡ Vinted Sniping Bot

Bot Python asincrono ad alte prestazioni per il monitoraggio continuo e in tempo reale del catalogo di **Vinted** (`vinted.it`). Trova annunci appena pubblicati conformi ai tuoi filtri personalizzati e ti invia istantaneamente una notifica con foto e dettagli su **Telegram**.

---

## 🚀 Caratteristiche Principali

- **Leggero & Veloce (Nessun browser headless):** Usa `curl_cffi` con impersonazione nativa TLS/JA3 di Chrome, interrogando direttamente gli endpoint REST interni di Vinted (`https://api.vinted.it/svc-catalogue/items`). Consuma pochissima RAM e CPU.
- **Warm-Up Intelligente (Zero Spam iniziale):** Al primo avvio di una nuova ricerca, il bot memorizza tutti gli annunci già esistenti nel database senza inviare alcuna notifica. Riceverai solo ed esclusivamente i **nuovi annunci** pubblicati da quel momento in poi!
- **Deduplicazione con SQLite:** Salva lo storico degli annunci per evitare notifiche duplicate.
- **Rilevamento Calo di Prezzo:** Se un venditore abbassa il prezzo di un articolo che avevi già visto, il bot ti avvisa con un messaggio dedicato ("🔥 Calo di prezzo!").
- **Notifiche Telegram Ricche:** Messaggio con foto originale ad alta risoluzione, titolo, prezzo di vendita, prezzo totale con commissioni Vinted, marca, taglia, condizione, nome del venditore e pulsante diretto all'annuncio.
- **Comandi Telegram Interattivi:** Supporto a `/status`, `/lista_ricerche`, `/pause` e `/resume` per controllare il bot direttamente dal tuo smartphone.
- **Rate-Limiting Prudente & Anti-Ban:** Intervalli con jitter casuale, backoff esponenziale automatico e gestione trasparente degli errori 401/403/429.
- **Test Unitari Completi:** Suite di test con `pytest` per filtri, deduplicazione e configurazione.
- **Pronto per Docker & Raspberry Pi:** Eseguibile 24/7 su server Linux o micro-PC.

---

## 📁 Struttura del Progetto

```
vintedsnipingbot/
├── config/
│   ├── __init__.py
│   ├── models.py          # Modelli Pydantic per la validazione di config.yaml
│   └── loader.py          # Caricatore e validatore della configurazione
├── scraper/
│   ├── __init__.py
│   ├── client.py          # Client HTTP curl_cffi, session management & token
│   ├── models.py          # Modello VintedItem normalizzato
│   └── filters.py         # Motore di filtraggio annunci (keyword, taglie, condizioni)
├── storage/
│   ├── __init__.py
│   ├── database.py        # Connessione SQLite in modalità WAL (Write-Ahead Logging)
│   └── repository.py      # Operazioni CRUD annunci, warm-up e storico prezzi
├── notifier/
│   ├── __init__.py
│   ├── telegram.py        # Invio notifiche foto e messaggi formattati in HTML
│   └── commands.py        # Poller per comandi interattivi (/status, /pause, ecc.)
├── tests/
│   ├── test_config.py     # Test validazione configurazione
│   ├── test_filters.py    # Test motore di filtraggio
│   └── test_storage.py    # Test deduplicazione, warm-up e calo prezzi
├── config.yaml            # File di configurazione delle tue ricerche
├── .env.example           # Template per le credenziali Telegram
├── requirements.txt       # Dipendenze Python
├── Dockerfile             # Container per esecuzione 24/7
├── pytest.ini             # Configurazione Pytest
├── README.md              # Documentazione in italiano
└── main.py                # Entrypoint principale
```

---

## 🛠️ Requisiti

- **Python 3.11+**
- Un bot Telegram (creabile gratuitamente in 1 minuto tramite [@BotFather](https://t.me/BotFather))
- Il tuo Chat ID Telegram (ottenibile avviando [@userinfobot](https://t.me/userinfobot) o [@myidbot](https://t.me/myidbot))

---

## 📦 Installazione

### 1. Clona il repository o entra nella cartella
```bash
cd vintedsnipingbot
```

### 2. Crea un ambiente virtuale e attivalo
```bash
python3 -m venv .venv
source .venv/bin/activate    # Su Linux / macOS
# oppure su Windows: .venv\Scripts\activate
```

### 3. Installa le dipendenze
```bash
pip install -r requirements.txt
```

### 4. Configura le variabili d'ambiente (.env)
Copia il file di esempio `.env.example` in `.env`:
```bash
cp .env.example .env
```
Apri il file `.env` con un editor di testo e imposta il tuo token e chat ID:
```ini
TELEGRAM_BOT_TOKEN=123456789:ABCdefGHIjklMNOpqrSTUvwxyz
TELEGRAM_CHAT_ID=123456789
LOG_LEVEL=INFO
```
*(Se non imposti le credenziali Telegram, il bot funzionerà comunque in modalità simulazione, mostrando le notifiche sulla console).*

---

## ⚙️ Come Configurare e Aggiungere Nuove Ricerche (`config.yaml`)

Tutta la configurazione si gestisce comodamente da `config.yaml` senza dover toccare una singola riga di codice Python.

### Struttura delle Impostazioni Generali (`settings`)
```yaml
settings:
  default_interval_seconds: 60      # Intervallo predefinito tra controlli
  jitter_seconds: 15                 # Variazione casuale (+/- secondi) per evitare pattern ripetitivi
  rate_limit_delay_seconds: 3.0     # Attesa minima prudente tra due chiamate successive a Vinted
  database_path: "data/vinted_bot.db" # Dove salvare il database SQLite
  domain: "vinted.it"               # Dominio di riferimento
```

### Due Modalità di Ricerca a Tua Scelta

#### Modalità A: Link Diretto da Vinted (Super Veloce e Preciso)
Vai su Vinted (dal browser del PC o dello smartphone), imposta la categoria, le taglie, il brand e il prezzo, poi **copia l'URL dalla barra degli indirizzi e incollalo**:
```yaml
searches:
  - name: "Maglioni Ralph Lauren da Link"
    vinted_url: "https://www.vinted.it/catalog?catalog[]=1206&brand_ids[]=88&size_ids[]=207,208&price_to=30&order=newest_first"
    exclude_keywords: ["fake", "replica", "macchiato"]
    min_seller_feedback_count: 2    # Ignora venditori con meno di 2 recensioni (anti-truffa)
    check_interval_seconds: 15
    notify_on_startup: true
    enabled: true
```
*Il bot estrae automaticamente tutti gli ID interni di categoria, taglia e brand direttamente da Vinted!*

#### Modalità B: Configurazione Manuale Avanzata
```yaml
searches:
  - name: "Felpe e Maglioni Ralph Lauren"
    any_keywords: ["felpa", "maglione", "cardigan"]   # Logica OR: basta che ci sia almeno una parola
    all_keywords: ["uomo"]                             # Logica AND: questa parola deve essere presente
    exclude_keywords: ["fake", "replica", "danneggiato"] # NOT: parole vietate
    brand: "Ralph Lauren"
    price_min: 0.0
    price_max: 25.0
    max_total_price: 30.0                             # Prezzo massimo totale con commissioni Vinted
    sizes: ["S", "M", "L"]
    conditions: ["Nuovo", "Ottimo"]                   # Solo in italiano: riconosce qualsiasi lingua Vinted!
    min_seller_feedback_count: 2                      # Filtro venditore con almeno 2 recensioni
    min_seller_rating: 4.0                            # Valutazione minima venditore (su 5 stelle)
    order: "newest_first"
    check_interval_seconds: 15
    notify_on_startup: true                           # Notifica subito all'avvio
    enabled: true
```

### Esempi Pratici di Ricerche

#### Esempio 1: Sneakers Nike Dunk Low
```yaml
  - name: "Nike Dunk Low Uomo"
    keywords: ["nike dunk low"]
    exclude_keywords: ["fake", "replica", "danneggiato", "scatola vuota", "rovinato"]
    price_min: 25.0
    price_max: 95.0
    brand: "Nike"
    sizes: ["42", "42.5", "43"]
    conditions: ["Nuovo", "Ottimo", "Neuf", "Très bon état"]
    order: "newest_first"
    check_interval_seconds: 45
    enabled: true
```

#### Esempio 2: Console o Giochi Retrogaming / Switch
```yaml
  - name: "Giochi Nintendo Switch"
    keywords: ["nintendo switch", "zelda", "mario"]
    exclude_keywords: ["solo custodia", "cover", "manuale", "digitale", "account"]
    price_min: 10.0
    price_max: 35.0
    order: "newest_first"
    check_interval_seconds: 60
    enabled: true
```

#### Esempio 3: Abbigliamento Vintage Levi's
```yaml
  - name: "Giacca Vintage Levis"
    keywords: ["giacca jeans vintage", "sherpa"]
    exclude_keywords: ["bambino", "strappato", "macchiato"]
    brand: "Levi's"
    price_min: 20.0
    price_max: 70.0
    sizes: ["M", "L"]
    order: "newest_first"
    check_interval_seconds: 90
    enabled: true
```

---

## 🏃 Avvio del Bot

### Modalità Continua (Produzione / Background)
Avvia il bot per il monitoraggio 24/7:
```bash
python main.py
```
Per interrompere in qualsiasi momento, premi `Ctrl + C`. Il bot eseguirà una chiusura ordinata rilasciando le connessioni.

### Modalità Dry-Run / Scansione Singola (`--once`)
Utile per testare la configurazione o se vuoi eseguire il bot saltuariamente (ad esempio tramite un cron job di sistema):
```bash
python main.py --once
```

---

## 📱 Comandi Telegram

Quando il bot è in esecuzione, puoi inviargli i seguenti messaggi dalla chat Telegram autorizzata:

- `/status` : Mostra se il bot è attivo, il numero di annunci registrati nel DB, le notifiche inviate e l'orario dell'ultimo controllo.
- `/lista_ricerche` : Mostra tutte le ricerche configurate in `config.yaml`, i relativi filtri di prezzo e gli intervalli.
- `/pause` : Mette temporaneamente in pausa le notifiche senza spegnere il bot.
- `/resume` : Riattiva il monitoraggio delle notifiche.

---

## 🧪 Esecuzione dei Test Unitari

Per eseguire la suite di test automatizzati:
```bash
pytest -v
```

Tutti i test verificano:
- Validità dei filtri (parole chiave incluse ed escluse, range prezzi, brand, taglie)
- Logica di warm-up (nessuna notifica al primo avvio)
- Deduplicazione e rilevamento dei cali di prezzo
- Validazione schema Pydantic e rilevamento di nomi ricerca duplicati

---

## 🐳 Esecuzione con Docker

Se vuoi eseguire il bot su un server Linux, un VPS o una Raspberry Pi:

### 1. Costruisci l'immagine Docker
```bash
docker build -t vinted-sniping-bot .
```

### 2. Avvia il container con i volumi persistenti
```bash
docker run -d \
  --name vinted-bot \
  --restart unless-stopped \
  --env-file .env \
  -v $(pwd)/config.yaml:/app/config.yaml \
  -v $(pwd)/data:/app/data \
  -v $(pwd)/logs:/app/logs \
  vinted-sniping-bot
```

### 3. Visualizza i log in tempo reale
```bash
docker logs -f vinted-bot
```
