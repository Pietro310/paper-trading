# Paper Trading

Homework 1 — Sistemi Distribuiti e Big Data, Università di Catania, a.a. 2026/2027.

Istruzioni per avviare il progetto e utilizzare le API. Per le scelte progettuali consultare [REPORT.md](REPORT.md).

## 1. Avvio del progetto

### Prerequisiti

- Git e Docker con Docker Compose v2 (`docker compose`).
- Una chiave API di [Twelve Data](https://twelvedata.com/) abilitata al recupero dei prezzi giornalieri delle azioni statunitensi.
- Connessione a Internet per il download delle immagini, delle dipendenze e dei dati finanziari.
- Porte host 8001–8004 e 50051 disponibili.
- Postman o curl per utilizzare le API.

### Configurazione

Clonare il repository GitHub e aprire la cartella `paper-trading`. Creare il file `.env` a partire dal modello fornito:

```bash
cp .env.example .env
```

Su Windows PowerShell, il comando equivalente è `Copy-Item .env.example .env`.

Nel file `.env`, sostituire `inserisci_api_key` con la propria chiave:

```dotenv
TWELVE_DATA_API_KEY=inserisci_api_key
```

Le altre variabili presenti nel modello configurano le credenziali dei quattro database (`USERS_DB_*`, `MARKET_DB_*`, `PORTFOLIO_DB_*`, `ORDERS_DB_*`). Per una prova locale si possono utilizzare i valori dimostrativi già forniti in `.env.example`. Non pubblicare il file `.env` né inserire chiavi reali nel repository.

### Avvio dei container

Dalla root del progetto, eseguire:

```bash
docker compose config --quiet
docker compose up --build -d
docker compose ps
```

Docker Compose avvia gli otto container. Non è necessario creare manualmente le tabelle o generare i file gRPC.

Verificare che gli otto container siano attivi e che i database risultino `healthy`. Quando i servizi applicativi hanno completato l'avvio, verificare gli endpoint di health check:

```bash
curl http://localhost:8001/health
curl http://localhost:8002/health
curl http://localhost:8003/health
curl http://localhost:8004/health
```

Ogni endpoint risponde con il nome del servizio e `"status": "ok"`. Questi endpoint verificano la raggiungibilità del servizio HTTP, non lo stato di tutte le sue dipendenze.

### Log, arresto e riavvio

```bash
docker compose logs -f
docker compose stop
docker compose start
```

Per rimuovere i container e la rete, mantenendo i dati nei volumi:

```bash
docker compose down
```

**Attenzione:** `docker compose down -v` elimina anche i volumi e quindi utenti, portafogli, ordini e prezzi salvati. Usarlo solo se si desidera azzerare tutti i dati del progetto.

Dopo una modifica del codice, ricostruire le immagini con `docker compose up --build -d`.

## 2. API REST

| Servizio | Indirizzo base |
| --- | --- |
| Users | `http://localhost:8001` |
| Market Data | `http://localhost:8002` |
| Portfolio | `http://localhost:8003` |
| Orders | `http://localhost:8004` |

Le richieste con body utilizzano JSON (`Content-Type: application/json`). La documentazione interattiva Swagger UI è disponibile ai seguenti indirizzi:

- Users: <http://localhost:8001/docs>
- Market Data: <http://localhost:8002/docs>
- Portfolio: <http://localhost:8003/docs>
- Orders: <http://localhost:8004/docs>

### Users — porta 8001

| Metodo | Endpoint | Descrizione | Esito normale |
| --- | --- | --- | --- |
| POST | `/users` | Registra un utente; body: `email` | 201 |
| GET | `/users/{email}/exists` | Verifica l'esistenza; restituisce `exists` (booleano) | 200 |
| DELETE | `/users/{email}` | Cancella l'utente, anche se già assente | 204 |
| GET | `/health` | Health check | 200 |

Una registrazione con email già esistente restituisce `409 Conflict`.

### Market Data — porta 8002

| Metodo | Endpoint | Descrizione | Esito normale |
| --- | --- | --- | --- |
| POST | `/watchlist` | Aggiunge un titolo; body: `email`, `symbol` | 200 |
| GET | `/watchlist/{email}` | Restituisce i simboli seguiti | 200 |
| DELETE | `/watchlist/{email}/{symbol}` | Rimuove un titolo dalla watchlist | 204 |
| GET | `/prices/{symbol}/latest` | Ultima chiusura disponibile e data | 200 |
| GET | `/prices/{symbol}/history?days=30` | Storico giornaliero OHLCV, dal più recente | 200 |
| GET | `/prices/{symbol}/average?days=5` | Media aritmetica delle chiusure disponibili | 200 |
| POST | `/collect` | Avvia una raccolta manuale (senza body) | 200 |
| GET | `/health` | Health check | 200 |

Il parametro `days` accetta valori da 1 a 365 e indica il numero massimo di rilevazioni giornaliere, non giorni di calendario. La media indica anche `available_days` e la data della rilevazione più recente. Se non ci sono prezzi, `latest` e `average` restituiscono 404, mentre `history` restituisce una lista vuota.

L'aggiunta alla watchlist richiede un utente esistente. Se nessun utente segue già il simbolo, viene recuperato lo storico recente (fino a 30 sessioni). La rimozione non cancella i prezzi già memorizzati. La raccolta manuale restituisce le liste `updated` e `failed`: controllare entrambe anche quando lo status HTTP è 200.

### Portfolio — porta 8003

| Metodo | Endpoint | Descrizione | Esito normale |
| --- | --- | --- | --- |
| POST | `/portfolios` | Apre un portafoglio; body: `email` | 201 |
| GET | `/portfolios/{email}` | Restituisce cash e posizioni | 200 |
| GET | `/health` | Health check | 200 |

L'apertura richiede un utente esistente e assegna 10.000 USD iniziali. Un secondo tentativo di apertura per la stessa email restituisce 409, mentre la consultazione di un portafoglio inesistente restituisce 404.

### Orders — porta 8004

| Metodo | Endpoint | Descrizione | Esito normale |
| --- | --- | --- | --- |
| POST | `/orders` | Inserisce un ordine di acquisto o vendita | 200 |
| GET | `/orders/{order_id}` | Consulta un singolo ordine | 200 |
| GET | `/orders?email={email}` | Restituisce lo storico dell'utente, dal più recente | 200 |
| GET | `/health` | Health check | 200 |

Il client sceglie un `order_id` univoco (da 1 a 64 caratteri). Il simbolo deve essere in maiuscolo, `side` deve essere `BUY` oppure `SELL` e `quantity` deve essere un intero positivo (massimo 2147483647). Il prezzo non viene fornito dal client: Orders lo recupera da Market Data e ne salva anche la data.

Gli ordini restituiscono `order_id`, `email`, `symbol`, `side`, `quantity`, `price`, `price_date`, `status`, `message` e `created_at`. Gli importi sono stringhe JSON; `price` e `price_date` possono essere null.

Controllare `status`: `EXECUTED` indica un ordine eseguito, `REJECTED` un ordine rifiutato (entrambi possono avere HTTP 200), `PENDING` un ordine non concluso. In caso di 502/503 consultare l'ordine e, dopo il ripristino del servizio, ripetere il POST con lo stesso identificativo e gli stessi dati. Un identificativo riutilizzato con dati diversi restituisce 409; un ordine inesistente restituisce 404.

## 3. Esempio di utilizzo delle API

I comandi seguenti sono pensati per Bash/zsh (macOS, Linux o Git Bash). In alternativa, si possono effettuare le stesse richieste in Postman usando metodo, URL e body JSON indicati. Gli esempi presuppongono un nuovo utente e identificativi d'ordine mai utilizzati; per ripetere una nuova simulazione, cambiare email e identificativi.

**1. Registrare un utente:**

```bash
curl -i -X POST http://localhost:8001/users \
  -H 'Content-Type: application/json' \
  -d '{"email":"demo@example.com"}'
```

**2. Aprire il portafoglio:**

```bash
curl -i -X POST http://localhost:8003/portfolios \
  -H 'Content-Type: application/json' \
  -d '{"email":"demo@example.com"}'
```

**3. Aggiungere AAPL alla watchlist:**

```bash
curl -i -X POST http://localhost:8002/watchlist \
  -H 'Content-Type: application/json' \
  -d '{"email":"demo@example.com","symbol":"AAPL"}'
```

La prima richiesta può richiedere più tempo per il recupero dei prezzi dal provider. Verificare che sia riuscita prima di inviare ordini.

**4. Consultare i prezzi:**

```bash
curl http://localhost:8002/prices/AAPL/latest
curl 'http://localhost:8002/prices/AAPL/history?days=5'
curl 'http://localhost:8002/prices/AAPL/average?days=5'
```

**5. Acquistare un'azione:**

```bash
curl -i -X POST http://localhost:8004/orders \
  -H 'Content-Type: application/json' \
  -d '{"order_id":"DEMO-BUY-001","email":"demo@example.com","symbol":"AAPL","side":"BUY","quantity":1}'
```

Con un portafoglio appena aperto, prezzo disponibile e cash sufficiente, l'esito atteso è `EXECUTED`.

**6. Consultare ordine e portafoglio:**

```bash
curl http://localhost:8004/orders/DEMO-BUY-001
curl http://localhost:8003/portfolios/demo@example.com
```

Il portafoglio deve contenere un'azione AAPL e il cash deve essere pari a 10.000 USD meno il prezzo dell'acquisto. 

**7. Vendere l'azione acquistata:**

```bash
curl -i -X POST http://localhost:8004/orders \
  -H 'Content-Type: application/json' \
  -d '{"order_id":"DEMO-SELL-001","email":"demo@example.com","symbol":"AAPL","side":"SELL","quantity":1}'
```

**8. Consultare lo storico e il saldo finale:**

```bash
curl 'http://localhost:8004/orders?email=demo@example.com'
curl http://localhost:8003/portfolios/demo@example.com
```

Se anche la vendita è eseguita, la posizione AAPL viene rimossa e il cash è pari al capitale iniziale meno il costo di acquisto più il ricavo di vendita. Se il prezzo non è cambiato, il saldo torna a 10.000 USD.

## 4. Comunicazione gRPC

Il contratto è definito in [`proto/portfolio.proto`](proto/portfolio.proto). Il metodo `PortfolioService.ApplyOrder` è disponibile all'indirizzo interno `portfolio:50051`.

La richiesta contiene `order_id`, `email`, `symbol`, `side`, `quantity`, `price` e `price_date`. La risposta contiene `order_id`, `status` e `message`. Prezzo e data vengono trasmessi come stringhe.

Per consultare o provare l'interfaccia con Postman gRPC, importare il file `.proto` e connettersi a `localhost:50051` senza TLS. Per le operazioni di compravendita del client utilizzare `POST /orders`, non la chiamata gRPC interna.
