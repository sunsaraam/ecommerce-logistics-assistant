from agent.tools.catalog import SearchDoorCatalogArgs, search_door_catalog, TOOL_DEF as CATALOG_TOOL
from agent.tools.web_search import CheckRouteRestrictionsArgs, check_route_restrictions, TOOL_DEF as WEB_TOOL
from agent.tools.calculate import CalculateDeliveryArgs, calculate_delivery, TOOL_DEF as CALC_TOOL
from agent.tools.draft_order import DraftDeliveryOrderArgs, prepare_order_draft, TOOL_DEF as DRAFT_TOOL
from agent.tools.send_to_baikal import SendToBaikalArgs, send_confirmed_order_to_baikal, TOOL_DEF as SEND_TOOL
from agent.tools.push_to_registry import (
    CheckSingleStatusArgs,
    check_single_status,
    SyncRecentShipmentsArgs,
    sync_recent_active_shipments,
    CHECK_SINGLE_TOOL_DEF,
    SYNC_RECENT_TOOL_DEF,
)

TOOLS_SCHEMA = [
    CATALOG_TOOL,
    WEB_TOOL,
    CALC_TOOL,
    DRAFT_TOOL,
    SEND_TOOL,
    CHECK_SINGLE_TOOL_DEF,
    SYNC_RECENT_TOOL_DEF,
]

TOOL_EXECUTORS = {
    "search_door_catalog": (SearchDoorCatalogArgs, search_door_catalog),
    "check_route_restrictions": (CheckRouteRestrictionsArgs, check_route_restrictions),
    "calculate_delivery": (CalculateDeliveryArgs, calculate_delivery),
    "prepare_order_draft": (DraftDeliveryOrderArgs, prepare_order_draft),
    "send_confirmed_order_to_baikal": (SendToBaikalArgs, send_confirmed_order_to_baikal),
    "check_single_status": (CheckSingleStatusArgs, check_single_status),
    "sync_recent_active_shipments": (SyncRecentShipmentsArgs, sync_recent_active_shipments),
}
