
import os
import grpc

import portfolio_pb2
import portfolio_pb2_grpc

from .models import Order
from services.common.logging_utils import get_request_id

PORTFOLIO_GRPC_URL = os.environ["PORTFOLIO_GRPC_URL"]


# Richiede a portfolio di applicare un ordine
def send_order(order: Order):

    with grpc.insecure_channel(
        PORTFOLIO_GRPC_URL
    ) as channel:

        stub = portfolio_pb2_grpc.PortfolioServiceStub(
            channel
        )

        request = portfolio_pb2.OrderRequest(
            order_id=order.order_id,
            email=order.email,
            symbol=order.symbol,
            side=order.side,
            quantity=order.quantity,
            price=str(order.price),
            price_date=str(order.price_date)
        )

        response = stub.ApplyOrder(
    request,
    timeout=5.0,
    metadata=(
        ("x-request-id", get_request_id()),
    )
)

        return response
