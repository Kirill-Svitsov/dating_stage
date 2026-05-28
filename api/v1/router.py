from fastapi import APIRouter, Depends

from api.v1 import admin, auth, chats, dataset, feed, matches, payments, uploads, users, ws
from api.v1.deps import get_current_admin  # require_active_subscription

router = APIRouter(prefix="/v1")

router.include_router(auth.router)
router.include_router(users.router)
router.include_router(
    matches.router,
    # dependencies=[Depends(require_active_subscription)]
)
router.include_router(dataset.router)
router.include_router(
    feed.router,
    # dependencies=[Depends(require_active_subscription)]
)
router.include_router(
    chats.router,
    # dependencies=[Depends(require_active_subscription)]
)
router.include_router(
    ws.router,
    # dependencies=[Depends(require_active_subscription)]
)
router.include_router(uploads.router)
router.include_router(payments.router)
router.include_router(admin.router, dependencies=[Depends(get_current_admin)])
