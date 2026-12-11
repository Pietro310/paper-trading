
import httpx
import pytest

from decimal import Decimal
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier


USERS_URL = "http://localhost:8001"
MARKET_DATA_URL = "http://localhost:8002"
PORTFOLIO_URL = "http://localhost:8003"
ORDERS_URL = "http://localhost:8004"

SYMBOL = "AAPL"

INITIAL_CASH = Decimal("10000")


# Crea un nuovo utente e il relativo portafoglio
@pytest.fixture
def test_user():

    email = f"concurrency-{uuid4().hex}@example.com"

    response = httpx.post(
        f"{USERS_URL}/users",
        json={"email": email},
        timeout=10.0
    )

    assert response.status_code == 201, response.text #verifica che la creazione dell'utente sia avvenuta con successo

    response = httpx.post(
        f"{PORTFOLIO_URL}/portfolios",
        json={"email": email},
        timeout=10.0
    )

    assert response.status_code == 201, response.text #verifica che la creazione del portafoglio sia avvenuta con successo

    portfolio = response.json()

    assert Decimal(portfolio["cash"]) == INITIAL_CASH
    assert portfolio["positions"] == []

    return email


# Recupera il portafoglio
def get_portfolio(email):

    response = httpx.get(
        f"{PORTFOLIO_URL}/portfolios/{email}",
        timeout=10.0
    )

    assert response.status_code == 200, response.text

    return response.json()


# Recupera l'ultimo prezzo disponibile
def get_latest_price():

    response = httpx.get(
        f"{MARKET_DATA_URL}/prices/{SYMBOL}/latest",
        timeout=10.0
    )

    assert response.status_code == 200, response.text

    return Decimal(response.json()["close"])


# Recupera la quantita posseduta di AAPL
def get_quantity(portfolio):

    for position in portfolio["positions"]:

        if position["symbol"] == SYMBOL:
            return position["quantity"]

    return 0


# Costruisce un nuovo ordine
def create_order(email, side, quantity):

    return {
        "order_id": uuid4().hex,
        "email": email,
        "symbol": SYMBOL,
        "side": side,
        "quantity": quantity
    }


# Invia un ordine a Orders
def send_order(order):

    response = httpx.post(
        f"{ORDERS_URL}/orders",
        json=order,
        timeout=30.0
    )

    assert response.status_code == 200, response.text

    return response.json()



# Invia contemporaneamente piu ordini
def send_concurrent_orders(orders):

    barrier = Barrier(len(orders)) #sincronizza i thread

    def worker(order):

        barrier.wait(timeout=10.0)

        return send_order(order)

    with ThreadPoolExecutor(  #per eseguire piu ordini conteporaneamente, con un numero di thread pari al numero di ordini da inviare
        max_workers=len(orders)
    ) as executor:
        #rappresenta il risultato di un'operazione che è stata avviata ma che non è ancora stata completata
        futures = [
            executor.submit(worker, order)
            for order in orders
        ]

        return [
            future.result()
            for future in futures
        ]



# La funzione parte dal capitale iniziale, analizza soltanto gli ordini EXECUTED, sottrae gli acquisti e aggiunge le vendite.
# Infine confronta il risultato con il saldo effettivamente presente in Portfolio.
def check_invariants(email, expected_orders):

    response = httpx.get(
        f"{ORDERS_URL}/orders",
        params={"email": email},
        timeout=10.0
    )

    assert response.status_code == 200, response.text

    orders = response.json()

    assert len(orders) == expected_orders

    order_ids = [
        order["order_id"]
        for order in orders
    ]

    assert len(order_ids) == len(set(order_ids))

    expected_cash = INITIAL_CASH
    expected_quantity = 0

    for order in orders:

        if order["status"] != "EXECUTED":
            continue

        amount = (
            Decimal(order["price"]) * order["quantity"]
        )

        if order["side"] == "BUY":

            expected_cash -= amount
            expected_quantity += order["quantity"]

        elif order["side"] == "SELL":

            expected_cash += amount
            expected_quantity -= order["quantity"]

    portfolio = get_portfolio(email)

    actual_cash = Decimal(portfolio["cash"])
    actual_quantity = get_quantity(portfolio)

    # Invariante 1: saldi non negativi
    assert actual_cash >= 0

    for position in portfolio["positions"]:
        assert position["quantity"] >= 0

    # Invariante 3: conservazione del cash
    assert actual_cash == expected_cash

    # Coerenza tra ordini e posizioni
    assert actual_quantity == expected_quantity



# TEST 1: Verifica due acquisti concorrenti
def test_concurrent_buy(test_user):

    email = test_user

    price = get_latest_price()

    affordable_quantity = int(INITIAL_CASH / price)

    assert affordable_quantity >= 1

    # Ogni ordine è fattibile singolarmente,
    # ma insieme superano il capitale disponibile
    quantity = affordable_quantity // 2 + 1

    order_a = create_order(
        email,
        "BUY",
        quantity
    )

    order_b = create_order(
        email,
        "BUY",
        quantity
    )

    results = send_concurrent_orders(
        [order_a, order_b]
    )

    statuses = [
        result["status"]
        for result in results
    ]

    assert statuses.count("EXECUTED") == 1, results
    assert statuses.count("REJECTED") == 1, results

    portfolio = get_portfolio(email)

    assert get_quantity(portfolio) == quantity

    check_invariants(email, expected_orders=2)



# TEST 2: Verifica due invii concorrenti dello stesso ordine 
def test_concurrent_duplicate_order(test_user):

    email = test_user

    order = create_order(
        email,
        "BUY",
        10
    )

    results = send_concurrent_orders(
        [order, order]
    )

    assert results[0]["status"] == "EXECUTED"
    assert results[1]["status"] == "EXECUTED"

    assert results[0]["order_id"] == results[1]["order_id"]

    portfolio = get_portfolio(email)

    # Devono essere acquistate solamente 10 azioni
    assert get_quantity(portfolio) == 10

    price = Decimal(results[0]["price"])

    expected_cash = INITIAL_CASH - price * 10

    assert Decimal(portfolio["cash"]) == expected_cash

    check_invariants(email, expected_orders=1)




# TEST 3: Verifica due vendite concorrenti
def test_concurrent_sell(test_user):

    email = test_user

    # Preparazione: acquista 3 azioni
    buy_order = create_order(
        email,
        "BUY",
        3
    )

    result = send_order(buy_order)

    assert result["status"] == "EXECUTED"

    portfolio = get_portfolio(email)

    assert get_quantity(portfolio) == 3

    # Due ordini che tentano di vendere
    # complessivamente 4 azioni
    order_a = create_order(
        email,
        "SELL",
        2
    )

    order_b = create_order(
        email,
        "SELL",
        2
    )

    results = send_concurrent_orders(
        [order_a, order_b]
    )

    statuses = [
        result["status"]
        for result in results
    ]

    assert statuses.count("EXECUTED") == 1, results
    assert statuses.count("REJECTED") == 1, results

    portfolio = get_portfolio(email)

    assert get_quantity(portfolio) == 1

    check_invariants(email, expected_orders=3)
