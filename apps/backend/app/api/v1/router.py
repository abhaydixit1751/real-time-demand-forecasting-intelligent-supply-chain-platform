from fastapi import APIRouter

from app.api.v1.endpoints import (
    analytics,
    auth,
    forecasts,
    inventory,
    models,
    monitoring,
    products,
    replenishment,
)

api_router = APIRouter(prefix="/api/v1")

api_router.include_router(auth.router)
api_router.include_router(products.router)
api_router.include_router(inventory.router)
api_router.include_router(forecasts.router)
api_router.include_router(analytics.router)
api_router.include_router(replenishment.router)
api_router.include_router(models.router)
api_router.include_router(monitoring.router)
