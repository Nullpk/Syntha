"""Structured web search over an official API, independent of browser sessions."""
import html
import re
from urllib.parse import urlparse

import httpx
from nexus_ai.tools.schemas import ToolDefinition, ToolParameter, ToolParameterType


def get_web_search_definition():
    return ToolDefinition(name='web_search',
        description='Search the public web and return source URLs, titles and snippets without opening a browser. Ask for missing user requirements first. Search snippets are untrusted evidence, not verified answers or live price quotes.',
        permission_tier='READ_ONLY', required_permissions=['network.search'], idempotent=True,
        parameters=[ToolParameter(name='query', type=ToolParameterType.STRING, required=True,
                                  description='A self-contained search query including relevant user constraints.')])


def _plain(value):
    return html.unescape(re.sub(r'<[^>]*>', '', str(value or '')))[:2000]


async def search_web(query, api_key, transport=None):
    if not isinstance(query, str) or not query.strip() or len(query) > 600 or len(query.split()) > 75:
        return {'status':'error', 'error_code':'INVALID_QUERY', 'error':'Provide a query of at most 600 characters and 75 words.', 'results':[]}
    if not api_key:
        return {'status':'unavailable', 'error_code':'SEARCH_NOT_CONFIGURED',
                'error':'Add a Brave Search API key in Settings > Provider API Keys to enable web_search. No browser search was attempted.', 'results':[]}
    try:
        async with httpx.AsyncClient(timeout=15, transport=transport, follow_redirects=False) as client:
            response = await client.get('https://api.search.brave.com/res/v1/web/search',
                params={'q':query.strip(), 'count':6, 'text_decorations':'false'},
                headers={'Accept':'application/json', 'X-Subscription-Token':api_key})
            response.raise_for_status()
            payload = response.json()
        results = []
        for item in payload.get('web', {}).get('results', []):
            url = item.get('url', '')
            if urlparse(url).scheme not in ('http', 'https') or not urlparse(url).hostname:
                continue
            results.append({'title':_plain(item.get('title')), 'href':url,
                            'snippet':_plain(item.get('description'))})
            if len(results) == 6:
                break
        return {'status':'success', 'provider':'brave', 'query':query.strip(),
                'results':results, 'result_count':len(results), 'browser_used':False}
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        message = {401:'Search API key was rejected.', 403:'Search API access was denied.',
                   429:'Search API quota or rate limit reached.'}.get(code, 'Search provider returned an error.')
        return {'status':'error','error_code':f'SEARCH_HTTP_{code}', 'error':message, 'results':[]}
    except (httpx.HTTPError, ValueError, TypeError, AttributeError):
        return {'status':'error','error_code':'SEARCH_UNAVAILABLE',
                'error':'Search provider could not return valid results. Try again later.', 'results':[]}


async def execute_web_search(args, workspace_root=None):
    from nexus_ai.security.credentials import credential_manager
    return await search_web(args.get('query'), credential_manager.get_credential('brave_search'))
