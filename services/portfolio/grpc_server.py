
import grpc
import logging

from concurrent.futures import ThreadPoolExecutor
from pydantic import ValidationError
from sqlalchemy.exc import OperationalError, SQLAlchemyError

import portfolio_pb2
import portfolio_pb2_grpc

from .schemas import OrderRequest
from .service import apply_order, OrderConflictError
from services.common.logging_utils import request_scope

logger = logging.getLogger(__name__)


# Implementazione del servizio gRPC
class PortfolioServicer(
    portfolio_pb2_grpc.PortfolioServiceServicer
):

    # si occupa della tracciabilità
    def ApplyOrder(self, request, context):

        metadata = dict(
            context.invocation_metadata() or ()
        )

        incoming_id = metadata.get("x-request-id")

        with request_scope(incoming_id):

            logger.info(
                "gRPC ApplyOrder received: order_id=%r",
                request.order_id
            )

            try:

                result = self._apply_order(
                    request,
                    context
                )

            except Exception:

                logger.warning(
                    "gRPC ApplyOrder failed: order_id=%r status=%s",
                    request.order_id,
                    context.code()
                )

                raise

            logger.info(
                "gRPC ApplyOrder result: order_id=%r status=%s",
                result.order_id,
                result.status
            )

            return result

    
    def _apply_order(self, request, context):

        try:

            # Conversione del messaggio gRPC
            # in un oggetto Pydantic
            order = OrderRequest(
                order_id=request.order_id,
                email=request.email,
                symbol=request.symbol,
                side=request.side,
                quantity=request.quantity,
                price=request.price,
                price_date=request.price_date
            )

            # Applicazione dell'ordine
            result = apply_order(order)

            # Creazione della risposta gRPC
            return portfolio_pb2.OrderResponse(
                order_id=result.order_id,
                status=result.status,
                message=result.message
            )

        except ValidationError:

            context.abort(
                grpc.StatusCode.INVALID_ARGUMENT,
                "Invalid order data"
            )

        except OrderConflictError as error:

            context.abort(
                grpc.StatusCode.ALREADY_EXISTS,
                str(error)
            )

        except OperationalError:

            logger.exception("Database unavailable")

            context.abort(
                grpc.StatusCode.UNAVAILABLE,
                "Database unavailable"
            )

        except SQLAlchemyError:

            logger.exception("Database error")

            context.abort(
                grpc.StatusCode.INTERNAL,
                "Internal database error"
            )


# Avvio del server gRPC
def start_grpc_server():

    server = grpc.server(
        ThreadPoolExecutor(max_workers=10) #numero massimo di thread per gestire le richieste
    )

    portfolio_pb2_grpc.add_PortfolioServiceServicer_to_server(
        PortfolioServicer(),
        server
    )

    server.add_insecure_port("[::]:50051")

    server.start()

    return server
