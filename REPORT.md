# Homework 1 — Paper Trading

*Sistemi Distribuiti e Big Data · a.a. 2026/2027*

## 1. Architettura e scelte progettuali

Abbiamo mantenuto la suddivisione in quattro microservizi proposta dalla traccia. **Users** gestisce registrazione, cancellazione e verifica dell'esistenza degli utenti; **Market Data** mantiene le watchlist, raccoglie i prezzi OHLCV e restituisce ultima chiusura, storico e media delle chiusure; **Portfolio** gestisce il capitale iniziale di 10.000 USD, le posizioni in azioni intere e l'applicazione degli ordini; **Orders** coordina la compravendita e conserva lo storico degli esiti. Il client interagisce mediante API REST, senza interfaccia grafica.

Abbiamo scelto Python 3.12 con FastAPI, Pydantic per la validazione, SQLAlchemy e PostgreSQL 17. Un database relazionale consente di affidare atomicità, vincoli e concorrenza al DBMS. Ogni servizio possiede un database separato e accede ai dati degli altri mediante chiamate remote: rispetto a un database condiviso, questo riduce l'accoppiamento, ma impedisce di utilizzare una singola transazione per l'intero flusso distribuito. Docker Compose avvia quattro container applicativi e quattro database, ciascuno con un volume persistente. La rete predefinita consente la comunicazione tramite i nomi dei servizi; configurazione e credenziali sono fornite tramite variabili d'ambiente.

Abbiamo utilizzato chiamate sincrone dirette . REST/JSON facilita le interrogazioni e i test; per Orders -> Portfolio utilizziamo gRPC con Protocol Buffers, ottenendo un contratto esplicito e tipizzato. Il compromesso è che l'indisponibilità di una dipendenza può impedire il completamento della richiesta corrente. I log riportano servizio, livello, timestamp e Request ID: quest'ultimo è generato o validato all'ingresso HTTP e propagato tramite header REST e metadata gRPC. Le raccolte pianificate ricevono un proprio identificativo.

**Cancellazione dell'utente.** Users elimina soltanto la registrazione. Portafoglio, ordini e watchlist rimangono conservati; i titoli ancora seguiti continuano a essere raccolti. Una nuova registrazione con la stessa email mantiene il portafoglio precedente, senza assegnare altri 10000 USD. I nuovi ordini e le aggiunte alla watchlist richiedono un utente esistente; gli ordini già autorizzati (con prezzo salvato) possono essere recuperati dopo la cancellazione. Non esiste una revoca atomica distribuita: una cancellazione concorrente a una verifica positiva può non impedire l'operazione già in corso.

## 2. Chiamate remote, failure e idempotenza

L'elaborazione di un ordine è suddivisa in tre transazioni locali di Orders. `register_order` registra l'identificativo fornito dal client e lo stato `PENDING`; `prepare_price` verifica l'utente tramite Users e recupera da Market Data l'ultima chiusura, salvandone valore e data; `execute_order` invoca `ApplyOrder` di Portfolio e registra l'esito `EXECUTED` o `REJECTED`. L'assenza dell'utente o del prezzo, del portafoglio, del cash o delle azioni necessarie determina un rifiuto applicativo. Salvare il prezzo prima della chiamata gRPC evita che un retry utilizzi una quotazione differente.

Le chiamate REST interne (Orders verso Users e Market Data; Portfolio e Market Data verso Users) usano timeout HTTPX di 3 s; gRPC usa una deadline di 5 s; le richieste HTTPS a Twelve Data hanno timeout HTTPX di 10 s. Un errore di comunicazione interno produce normalmente HTTP 503; una risposta applicativa non valida può produrre 502. Un ordine già registrato rimane `PENDING` se la transazione di preparazione o esecuzione fallisce. In particolare, un timeout gRPC non consente di distinguere una richiesta mai applicata da una richiesta applicata la cui risposta non è stata ricevuta.

Il client può ripetere la POST con lo stesso `order_id` e gli stessi dati. In Orders la chiave primaria e `ON CONFLICT DO NOTHING` evitano registrazioni duplicate; un identificativo riutilizzato con dati diversi produce 409. Se l'ordine è concluso, viene restituito l'esito memorizzato. In Portfolio la tabella `applied_orders` conserva identificativo, dati (compresi prezzo e data) ed esito. L'inserimento condizionale e l'applicazione dell'ordine avvengono nella stessa transazione: il commit rende persistenti sia l'effetto sul portafoglio sia l'esito; un rollback annulla entrambi. Una chiamata duplicata restituisce l'esito precedente, mentre dati incompatibili producono un conflitto. Anche DELETE di utenti e watchlist è idempotente rispetto allo stato finale; la raccolta prezzi usa UPSERT.

Garantiamo quindi effetti *at-most-once* per identificativo, non consegna o esecuzione globale *exactly-once*. Non è garantita la consegna *at-least-once*: non abbiamo introdotto retry applicativi automatici né riconciliazione in background. Se il client non riprova, l'ordine può rimanere pendente indefinitamente. Dopo il commit di Portfolio e prima del commit di Orders può esistere una divergenza temporanea tra i database, risolvibile con il retry dello stesso ordine. Il Request ID traccia la singola richiesta, mentre l'Order ID identifica l'operazione logica anche attraverso retry e riavvii.

## 3. Richieste concorrenti e invarianti

PostgreSQL è l'arbitro della concorrenza. Orders acquisisce un lock di riga (`SELECT FOR UPDATE`) durante preparazione ed esecuzione, serializzando richieste sullo stesso identificativo; mantiene il lock anche durante le chiamate remote, privilegiando semplicità e correttezza rispetto alla riduzione dei tempi di attesa. Portfolio acquisisce un lock esclusivo sulla riga del portafoglio: due ordini sullo stesso utente non possono consumare contemporaneamente lo stesso saldo o la stessa posizione. Ordini di utenti diversi possono procedere in parallelo. La lettura del portafoglio usa un lock condiviso per rendere coerente la consultazione di cash e posizioni.

Le chiavi univoche arbitrano anche registrazioni e aperture concorrenti, nonché inserimenti duplicati nella watchlist e nei prezzi giornalieri. Gli UPSERT evitano duplicati, pur non impedendo richieste ridondanti al provider quando più utenti iniziano contemporaneamente a seguire lo stesso titolo.

Gli invarianti sono tutelati dai controlli prima di ogni acquisto/vendita, dai vincoli SQL di non negatività e dall'atomicità locale. La chiave di `applied_orders` impedisce un secondo effetto dello stesso ordine. Cash e prezzi sono rappresentati con `Decimal` e `NUMERIC(20,6)`; il prezzo viaggia come stringa in gRPC. A elaborazione conclusa, in assenza di failure irrisolti, il cash è pari a 10.000 USD meno il costo degli acquisti eseguiti più i ricavi delle vendite eseguite. Durante un failure distribuito lo storico di Orders può invece non riflettere ancora tutti gli effetti già applicati.

**Verifiche sperimentali.** I tre test Pytest (acquisti incompatibili, duplicato concorrente e vendite incompatibili) sono stati superati in tre esecuzioni consecutive, verificando quantità e conservazione del cash. Abbiamo inoltre simulato l'indisponibilità dei tre servizi remoti e, mediante fault injection, un timeout dopo l'applicazione in Portfolio ma prima del salvataggio dell'esito in Orders. Dopo il riavvio e il retry non si sono osservati effetti duplicati. Nello scenario finale di recovery, cinque acquisti AAPL a 352,269990 USD hanno prodotto cinque azioni e un saldo di 8.238,650050 USD, coerente con lo storico. Il timeout post-commit è simulato a livello applicativo, non mediante un guasto reale di rete.

## 4. Fonte esterna e raccolta dei prezzi

Utilizziamo l'API HTTPS `time_series` di Twelve Data per azioni statunitensi in USD, con granularità giornaliera e prezzi non aggiustati. Rispetto a yfinance abbiamo scelto un'API HTTP documentata con quote esplicite. Alla prima sottoscrizione di un simbolo non presente nelle watchlist viene richiesto lo storico; ogni richiesta recupera 31 rilevazioni e seleziona fino a 30 sessioni valide, escludendo quelle future e la candela odierna prima delle 17:00 di New York. Le rilevazioni già salvate non vengono eliminate. APScheduler pianifica la raccolta alle 17:00 di New York dal lunedì al venerdì, un'ora dopo la chiusura ordinaria; è disponibile anche la raccolta manuale.

Il piano Basic di riferimento offre 8 crediti/minuto e 800 al giorno; `time_series` costa un credito per simbolo. Con N simboli distinti una raccolta richiede N chiamate, indipendentemente dal numero di utenti. Per esempio, 20 simboli richiedono 20 crediti al giorno per la sola raccolta automatica. A questi si sommano le raccolte manuali e le richieste di storico. Un lock e un intervallo minimo di 8 s tra gli avvii delle richieste limitano la frequenza a circa 7,5 chiamate/minuto per processo. Non è implementato un contatore giornaliero né un limite globale tra repliche: occorre mantenere l'uso complessivo entro 800 crediti al giorno. Il sistema assume una sola replica di Market Data.

La chiave composta `(symbol, price_date)` e `ON CONFLICT DO UPDATE` rendono ripetibile la raccolta senza duplicazioni. Ogni simbolo viene salvato in una transazione distinta: in caso di errore del provider o del database, i prezzi precedenti restano disponibili e il collector prosegue con gli altri simboli. La raccolta manuale restituisce gli elenchi `updated` e `failed`; quella automatica registra gli esiti nei log. Lo scheduler è in memoria e non recupera direttamente i job persi quando il servizio è spento; una successiva raccolta riuscita può colmare i giorni mancanti compresi nelle ultime 30 sessioni. Non gestiamo un calendario delle festività di borsa. Il client può riconoscere prezzi non aggiornati confrontando `price_date` con l'ultima sessione attesa; gli ordini utilizzano comunque l'ultima chiusura disponibile e vengono rifiutati se non ne esiste alcuna.

Riferimento per le quote: [Twelve Data – Individual Pricing](https://twelvedata.com/pricing), consultato l'11 dicembre 2026.

---

## Figure a supporto della relazione

### Figura 1 — Architettura e comunicazioni tra i microservizi (sezione 1)

```mermaid
flowchart TB
    C[Client REST]
    TD[Twelve Data]
    subgraph D[Docker Compose - rete interna]
        U[Users]
        M[Market Data]
        O[Orders]
        P[Portfolio]
        UDB[(users-db)]
        MDB[(market-db)]
        ODB[(orders-db)]
        PDB[(portfolio-db)]
        U --> UDB
        M --> MDB
        O --> ODB
        P --> PDB
        O -->|REST - verifica utente| U
        O -->|REST - ultima chiusura| M
        O -->|gRPC - ApplyOrder| P
        P -->|REST - verifica utente| U
        M -->|REST - verifica utente| U
    end
    C --> U
    C --> M
    C --> O
    C --> P
    M -->|HTTPS - OHLCV| TD
```

*Ogni database PostgreSQL dispone di un proprio volume persistente. Le frecce rappresentano le chiamate, non il trasferimento della proprietà dei dati.*

### Figura 2 — Elaborazione ordinaria di un nuovo ordine valido (sezioni 2 e 3)

```mermaid
sequenceDiagram
    participant C as Client
    participant O as Orders
    participant OD as Orders DB
    participant U as Users
    participant M as Market Data
    participant P as Portfolio
    participant PD as Portfolio DB

    C->>O: POST /orders (order_id, dati)
    O->>OD: T1 - registra PENDING
    OD-->>O: Commit
    O->>OD: T2 - lock ordine
    O->>U: REST - verifica utente
    U-->>O: exists = true
    O->>M: REST - ultima chiusura
    M-->>O: close, price_date
    O->>OD: Salva prezzo e data
    OD-->>O: Commit T2
    O->>OD: T3 - lock ordine
    O->>P: gRPC ApplyOrder
    P->>PD: Inserimento condizionale applied_orders
    P->>PD: Lock portafoglio e verifica disponibilità
    P->>PD: Aggiorna cash, posizioni ed esito
    PD-->>P: Commit atomico
    P-->>O: EXECUTED
    O->>OD: Salva esito
    OD-->>O: Commit T3
    O-->>C: HTTP 200 - EXECUTED
```

*Percorso di successo per un ordine eseguibile; i rifiuti applicativi e i retry seguono i casi descritti nella relazione.*

### Figura 3 — Recovery dopo un timeout successivo al commit di Portfolio (sezione 2)

```mermaid
sequenceDiagram
    participant C as Client
    participant O as Orders
    participant P as Portfolio
    participant PD as Portfolio DB

    C->>O: POST /orders (ID X)
    Note over O: PENDING, prezzo e data già salvati
    O->>P: ApplyOrder (ID X)
    P->>PD: Applica ordine e registra esito
    PD-->>P: Commit
    P--xO: Esito non utilizzabile da Orders
    Note over O: Rollback T3 - resta PENDING
    O-->>C: HTTP 503 - esito incerto
    Note over O,P: Eventuale riavvio dei servizi
    C->>O: Retry POST (stesso ID X e stessi dati)
    O->>P: ApplyOrder (ID X, stesso prezzo)
    P->>PD: Verifica applied_orders e dati
    PD-->>P: Esito già memorizzato
    Note over P,PD: Nessuna nuova modifica al portafoglio
    P-->>O: EXECUTED
    Note over O: Salva esito e commit
    O-->>C: HTTP 200 - EXECUTED
```

*Scenario riprodotto mediante fault injection applicativa dopo la conferma gRPC, prima del salvataggio dell'esito in Orders.*