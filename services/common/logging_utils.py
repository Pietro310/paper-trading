
import logging
import re
import time

from uuid import uuid4
from contextvars import ContextVar
from contextlib import contextmanager

from fastapi import Request


request_id_var = ContextVar(
    "request_id",
    default=None
)


# Recupera il Request ID corrente
def get_request_id():

    return request_id_var.get() or "-"


# Crea o valida il Request ID
def normalize_request_id(request_id):

    if (
        isinstance(request_id, str)
        and request_id != "-"
        and re.fullmatch(r"[A-Za-z0-9._-]{1,64}", request_id)
    ):
        return request_id

    return str(uuid4()) #genera un id casuale con probabilità bassa di collisione


# Gestisce il contesto della singola richiesta
@contextmanager
def request_scope(request_id=None):

    request_id = normalize_request_id(request_id)

    token = request_id_var.set(request_id)

    try:
        yield request_id

    finally:
        request_id_var.reset(token)



# Aggiunge il Request ID ad ogni record di log
class RequestIdFilter(logging.Filter):

    def filter(self, record):

        record.request_id = get_request_id()

        return True


# Configura il formato dei log
def configure_logging(service_name: str):

    handler = logging.StreamHandler()

    handler.addFilter(RequestIdFilter())

    formatter = logging.Formatter(
        f"%(asctime)s | {service_name} | "
        "%(levelname)s | "
        "request_id=%(request_id)s | "
        "%(message)s"
    )

    handler.setFormatter(formatter)

    logging.basicConfig(
        level=logging.INFO,
        handlers=[handler],
        force=True
    )

    # Evita i normali log HTTP contenenti URL
    # che potrebbero includere la API key
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


# Configura il middleware per le richieste HTTP
def install_http_logging(app, service_name: str):

    configure_logging(service_name)

    logger = logging.getLogger(__name__)

    @app.middleware("http")
    async def request_logging(
        request: Request,
        call_next
    ):

        incoming_id = request.headers.get(
            "X-Request-ID"
        )

        with request_scope(incoming_id) as request_id:

            start = time.perf_counter() # serve per misurare la durrata dell'elaborazione della richiesta

            logger.info(
                "HTTP request received: %s",
                request.method
            )

            try:

                response = await call_next(request)

            except Exception as error:

                logger.error(
                    "Unhandled HTTP error: %s",
                    type(error).__name__
                )

                raise

            duration = (
                time.perf_counter() - start
            ) * 1000

            response.headers["X-Request-ID"] = request_id

            route = request.scope.get("route")

            route_path = getattr(
                route,
                "path",
                "<unmatched>"
            )

            level = logging.INFO

            if response.status_code >= 500:
                level = logging.ERROR

            elif response.status_code >= 400:
                level = logging.WARNING

            logger.log(
                level,
                "HTTP %s %s status=%s duration_ms=%.2f",
                request.method,
                route_path,
                response.status_code,
                duration
            )

            return response
