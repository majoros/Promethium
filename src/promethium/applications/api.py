from contextlib import asynccontextmanager

from fastapi import FastAPI
from loguru import logger

from promethium import cfg
from promethium.exceptions import register_common_handlers
from promethium.routes.auth import auth_router
from promethium.routes.customers import customers_router
from promethium.routes.delivery_orders import delivery_orders_router
from promethium.routes.invoices import invoices_router
from promethium.routes.payments import payments_router
from promethium.routes.reports import reports_router
from promethium.routes.tanks import tanks_router
from promethium.routes.trucks import trucks_router
from promethium.routes.users import users_router

summary = """
Promethium is a delivery management system for a small heating oil company:
customers and their tanks, scheduled deliveries, drivers and trucks, invoices
and payments.
"""


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(f"Promethium API starting in {cfg.env.ENVIRONMENT} mode")
    yield
    logger.info("Promethium API shutting down")


app = FastAPI(
    title="Promethium",
    summary=summary,
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/api/v1/docs",
    debug=cfg.env.DEBUG,
)

register_common_handlers(app)

app.include_router(auth_router)
app.include_router(users_router)
app.include_router(customers_router)
app.include_router(tanks_router)
app.include_router(trucks_router)
app.include_router(delivery_orders_router)
app.include_router(invoices_router)
app.include_router(payments_router)
app.include_router(reports_router)


@app.get("/api/v1/health", tags=["System"], summary="Health check")
async def health():
    return {"status": "ok"}
