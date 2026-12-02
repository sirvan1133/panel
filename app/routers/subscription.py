from fastapi import APIRouter, Depends, Header, Request, Response
from fastapi.responses import JSONResponse

from app.db import AsyncSession, get_db
from app.models.settings import Application, ConfigFormat
from app.models.stats import UserUsageStatsList
from app.models.user import SubscriptionUserResponse
from app.operation import OperatorType
from app.operation.subscription import SubscriptionOperation
from config import subscription_env_settings

from .dependencies import get_subscription_headers, get_subscription_usage_query

router = APIRouter(tags=["Subscription"], prefix=f"/{subscription_env_settings.path}")
subscription_operator = SubscriptionOperation(operator_type=OperatorType.API)


@router.get("/{token}/")
@router.get("/{token}", include_in_schema=False)
async def user_subscription(
    request: Request,
    token: str,
    db: AsyncSession = Depends(get_db),
    user_agent: str = Header(default=""),
    headers=Depends(get_subscription_headers),
):
    """Provides a subscription link based on the user agent (Clash, V2Ray, etc.)."""
    return await subscription_operator.user_subscription(
        db,
        token=token,
        accept_header=request.headers.get("Accept", ""),
        user_agent=user_agent,
        ip=request.client.host if request.client else None,
        request_url=str(request.url),
        **headers.model_dump(),
    )


@router.head("/{token}/")
@router.head("/{token}", include_in_schema=False)
async def user_subscription_headers(
    request: Request,
    token: str,
    db: AsyncSession = Depends(get_db),
    user_agent: str = Header(default=""),
):
    """Provides subscription headers without response body."""
    response_headers = await subscription_operator.user_subscription_headers(
        db,
        token=token,
        accept_header=request.headers.get("Accept", ""),
        user_agent=user_agent,
        request_url=str(request.url),
    )
    return Response(headers=response_headers)


@router.get("/{token}/info", response_model=SubscriptionUserResponse)
async def user_subscription_info(request: Request, token: str, db: AsyncSession = Depends(get_db)):
    """Retrieves detailed information about the user's subscription."""
    user_data, response_headers = await subscription_operator.user_subscription_info(
        db, token=token, ip=request.client.host if request.client else None
    )
    return JSONResponse(content=user_data.model_dump(mode="json"), headers=response_headers)


@router.get("/{token}/raw")
async def user_subscription_raw(request: Request, token: str, db: AsyncSession = Depends(get_db)):
    return await subscription_operator.user_subscription_raw(db, token=token, request_url=str(request.url))


@router.get("/{token}/v2ray")
async def user_subscription_v2ray(
    request: Request,
    token: str,
    db: AsyncSession = Depends(get_db),
    headers=Depends(get_subscription_headers),
):
    """Marzban-compatible alias for the regular Base64 link subscription."""
    return await subscription_operator.user_subscription_with_client_type(
        db,
        token=token,
        client_type=ConfigFormat.links_base64,
        request_url=str(request.url),
        **headers.model_dump(),
    )


@router.get("/{token}/apps", response_model=list[Application])
async def user_subscription_apps(token: str, db: AsyncSession = Depends(get_db)):
    """
    Get applications available for user's subscription.
    """
    return await subscription_operator.user_subscription_apps(db, token)


@router.get("/{token}/usage", response_model=UserUsageStatsList)
async def get_sub_user_usage(
    token: str,
    query=Depends(get_subscription_usage_query),
    db: AsyncSession = Depends(get_db),
):
    """Fetches the usage statistics for the user within a specified date range."""
    return await subscription_operator.get_user_usage(db, token=token, query=query)


@router.get("/{token}/streisand", include_in_schema=False)
async def user_subscription_streisand(
    request: Request,
    token: str,
    db: AsyncSession = Depends(get_db),
    headers=Depends(get_subscription_headers),
):
    response = await subscription_operator.user_subscription_with_client_type(
        db,
        token=token,
        client_type=ConfigFormat.xray,
        request_url=str(request.url),
        **headers.model_dump(),
    )
    # de01_standalone_test: include only in the isolated test subscription.
    import hashlib
    import json

    if (hashlib.sha256(token.encode()).hexdigest() == 'f92328a550865066111687031ada72c6c511c4b5cf3d4df7392e7098290d3b44'
            and isinstance(response, Response) and response.status_code == 200):
        configs = json.loads(response.body)
        if isinstance(configs, list):
            configs.append({'log': {'loglevel': 'warning'}, 'inbounds': [{'listen': '127.0.0.1', 'port': 10808, 'protocol': 'socks', 'settings': {'auth': 'noauth', 'udp': True}}], 'outbounds': [{'tag': 'proxy', 'protocol': 'vmess', 'settings': {'vnext': [{'address': '94.156.112.28', 'port': 443, 'users': [{'id': '979f3b1f-95eb-45ea-b919-88f319f3b306', 'security': 'auto', 'alterId': 0}]}]}, 'streamSettings': {'network': 'ws', 'security': 'tls', 'tlsSettings': {'serverName': 'www.hp.com', 'allowInsecure': False, 'fingerprint': 'firefox', 'alpn': ['http/1.1'], 'verifyPeerCertByName': 'ws94-test.drhomes.ir'}, 'wsSettings': {'host': 'ws94-test.drhomes.ir', 'headers': {'Host': 'ws94-test.drhomes.ir'}, 'path': '/vmess-995a25be8113fec7'}}}], 'remarks': 'Germany 01 Independent WS TLS DYNU'})
            configs.append({'log': {'loglevel': 'warning'}, 'inbounds': [{'listen': '127.0.0.1', 'port': 10808, 'protocol': 'socks', 'settings': {'auth': 'noauth', 'udp': True}}], 'outbounds': [{'tag': 'proxy', 'protocol': 'vmess', 'settings': {'vnext': [{'address': '94.156.112.28', 'port': 443, 'users': [{'id': '979f3b1f-95eb-45ea-b919-88f319f3b306', 'security': 'auto', 'alterId': 0}]}]}, 'streamSettings': {'network': 'ws', 'security': 'tls', 'tlsSettings': {'serverName': 'yahoo.com', 'allowInsecure': False, 'fingerprint': 'firefox', 'alpn': ['http/1.1'], 'verifyPeerCertByName': 'ws94-test.drhomes.ir'}, 'wsSettings': {'host': 'ws94-test.drhomes.ir', 'headers': {'Host': 'ws94-test.drhomes.ir'}, 'path': '/vmess-995a25be8113fec7'}}}], 'remarks': 'Germany 01 Independent WS TLS Yahoo'})
            configs.append({'log': {'loglevel': 'warning'}, 'inbounds': [{'listen': '127.0.0.1', 'port': 10808, 'protocol': 'socks', 'settings': {'auth': 'noauth', 'udp': True}}], 'outbounds': [{'tag': 'proxy', 'protocol': 'vmess', 'settings': {'vnext': [{'address': '159.69.219.94', 'port': 18507, 'users': [{'id': '0984089e-33c6-4f06-a3fe-3ef886cbf0c7', 'alterId': 0, 'security': 'auto'}]}]}, 'streamSettings': {'network': 'ws', 'security': 'tls', 'tlsSettings': {'serverName': 'tgju.org', 'verifyPeerCertByName': 'de456-hy2.drhomes.ir', 'allowInsecure': False, 'fingerprint': 'firefox', 'alpn': ['http/1.1']}, 'wsSettings': {'host': 'de456-hy2.drhomes.ir', 'headers': {'Host': 'de456-hy2.drhomes.ir'}, 'path': '/vmess-558eaddecd04fccb'}}}], 'remarks': '159 VMess WS TLS TGJU TEST'})
            response.body = response.render(configs) if isinstance(response, JSONResponse) else json.dumps(configs).encode()
            response.headers["content-length"] = str(len(response.body))
    return response


@router.get("/{token}/{client_type}")
async def user_subscription_with_client_type(
    request: Request,
    token: str,
    client_type: ConfigFormat,
    db: AsyncSession = Depends(get_db),
    headers=Depends(get_subscription_headers),
):
    """Provides a subscription link based on the specified client type (e.g., Clash, V2Ray)."""
    return await subscription_operator.user_subscription_with_client_type(
        db,
        token=token,
        client_type=client_type,
        request_url=str(request.url),
        **headers.model_dump(),
    )
