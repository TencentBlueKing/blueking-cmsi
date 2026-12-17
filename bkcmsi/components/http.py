# TencentBlueKing is pleased to support the open source community by making
# 蓝鲸智云 - 消息管理 (BlueKing - CMSI) available.
# Copyright (C) 2026 Tencent. All rights reserved.
# Licensed under the MIT License (the "License"); you may not use this file except
# in compliance with the License. You may obtain a copy of the License at
#
#     http://opensource.org/licenses/MIT
#
# Unless required by applicable law or agreed to in writing, software distributed under
# the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND,
# either express or implied. See the License for the specific language governing permissions and
# limitations under the License.
#
# We undertake not to change the open source license (MIT license) applicable
# to the current version of the project delivered to anyone in the future.

import logging
import time
from typing import Any, Tuple
from urllib.parse import urlparse

import requests
from django.conf import settings

from bkcmsi.common.local import local
from bkcmsi.utils.log_scrubber import sanitize_cookies, sanitize_data, sanitize_headers, sanitize_url

logger = logging.getLogger("component")

SLOW_REQUEST_LATENCY_MS = 100


def _enrich_header(headers=None):
    # use the local.request_id for the same request, this is used for debugging
    if not headers:
        request_id = local.request_id
        return {
            # only add this when the headers is not provided
            "Content-Type": "application/json",
            "X-Request-Id": request_id,
        }

    request_id = headers.get("X-Request-Id")
    if request_id:
        return headers

    headers["X-Request-Id"] = local.request_id
    return headers


session = requests.Session()
adapter = requests.adapters.HTTPAdapter(
    pool_connections=settings.REQUESTS_POOL_CONNECTIONS, pool_maxsize=settings.REQUESTS_POOL_MAXSIZE
)
session.mount("https://", adapter)
session.mount("http://", adapter)


def _http_request(
    method,
    url,
    headers=None,
    data=None,
    files=None,
    timeout=None,
    verify=False,
    cert=None,
    cookies=None,
    request_session=None,
) -> Tuple[bool, dict[str, Any]]:
    """发送请求，返回 (是否成功, 数据)：
    2xx 且响应体为空或 JSON 时成功，数据为解析后的响应体；否则失败，数据为 {"error": ...}

    GET 请求的 data 作为查询参数；其他请求的 data 作为 JSON 请求体，传入 files 时改为 multipart 表单。
    """
    if request_session is None:
        request_session = session

    headers = _enrich_header(headers)
    request_id = headers.get("X-Request-Id")

    if logger.isEnabledFor(logging.DEBUG):
        logger.debug(
            "[request_id=%s] _http_request: method=%s, url=%s, headers=%s, data=%s, "
            "timeout=%s, verify=%s, cert=%s, cookies=%s",
            request_id,
            method,
            sanitize_url(url),
            sanitize_headers(headers),
            sanitize_data(data),
            timeout,
            verify,
            cert,
            sanitize_cookies(cookies),
        )

    kwargs: dict[str, Any] = {
        "headers": headers,
        "timeout": timeout,
        "verify": verify,
        "cert": cert,
        "cookies": cookies,
    }
    if method == "GET":
        kwargs["params"] = data
    elif files is not None:
        # requests 会自行生成带 boundary 的 multipart Content-Type
        headers.pop("Content-Type", None)
        kwargs["files"] = files
    else:
        kwargs["json"] = data

    st = time.time()
    try:
        resp = request_session.request(method, url, **kwargs)
    except requests.exceptions.RequestException as e:
        logger.exception(
            "[request_id=%s] http request error! %s %s, data: %s",
            request_id,
            method,
            sanitize_url(url),
            sanitize_data(data),
        )
        return False, {"error": str(e)}

    latency = int((time.time() - st) * 1000)
    if latency > SLOW_REQUEST_LATENCY_MS:
        logger.warning(
            "[request_id=%s] http slow request! %s %s, latency: %dms",
            request_id,
            method,
            sanitize_url(url),
            latency,
        )

    content = resp.content[:256] if resp.content else ""
    if not 200 <= resp.status_code <= 299:  # noqa: PLR2004
        logger.error(
            "[request_id=%s] http request fail! %s %s, data: %s, response.status_code: %s, response.body: %s",
            request_id,
            method,
            sanitize_url(url),
            str(sanitize_data(data)),
            resp.status_code,
            content,
        )
        return False, {
            "error": (
                f"status_code is {resp.status_code}, not 2xx! "
                f"{method} {urlparse(url).path}, request_id={request_id}, resp.body={content}"
            )
        }

    if not resp.content:
        return True, {}
    try:
        resp_data = resp.json()
    except ValueError:
        logger.error(  # noqa: TRY400
            "[request_id=%s] http response body not json! %s %s, response.status_code: %s, response.body: %s",
            request_id,
            method,
            sanitize_url(url),
            resp.status_code,
            content,
        )
        return False, {
            "error": (
                f"response body is not json, status_code is {resp.status_code}! "
                f"{method} {urlparse(url).path}, request_id={request_id}, resp.body={content}"
            )
        }

    if logger.isEnabledFor(logging.DEBUG):
        logger.debug(
            "[request_id=%s] http request success! %s %s, data: %s, response: %s",
            request_id,
            method,
            sanitize_url(url),
            str(sanitize_data(data)),
            resp.text,
        )
    return True, resp_data


def http_get(
    url, data, headers=None, verify=False, cert=None, timeout=None, cookies=None, request_session=None
) -> Tuple[bool, dict[str, Any]]:
    return _http_request(
        method="GET",
        url=url,
        headers=headers,
        data=data,
        verify=verify,
        cert=cert,
        timeout=timeout,
        cookies=cookies,
        request_session=request_session,
    )


def http_post(
    url, data=None, headers=None, files=None, verify=False, cert=None, timeout=None, cookies=None, request_session=None
) -> Tuple[bool, dict[str, Any]]:
    return _http_request(
        method="POST",
        url=url,
        headers=headers,
        data=data,
        files=files,
        timeout=timeout,
        verify=verify,
        cert=cert,
        cookies=cookies,
        request_session=request_session,
    )


def http_put(
    url, data=None, headers=None, verify=False, cert=None, timeout=None, cookies=None, request_session=None
) -> Tuple[bool, dict[str, Any]]:
    return _http_request(
        method="PUT",
        url=url,
        headers=headers,
        data=data,
        timeout=timeout,
        verify=verify,
        cert=cert,
        cookies=cookies,
        request_session=request_session,
    )


def http_patch(
    url, data=None, headers=None, verify=False, cert=None, timeout=None, cookies=None, request_session=None
) -> Tuple[bool, dict[str, Any]]:
    return _http_request(
        method="PATCH",
        url=url,
        headers=headers,
        data=data,
        timeout=timeout,
        verify=verify,
        cert=cert,
        cookies=cookies,
        request_session=request_session,
    )


def http_delete(
    url, data=None, headers=None, verify=False, cert=None, timeout=None, cookies=None, request_session=None
) -> Tuple[bool, dict[str, Any]]:
    return _http_request(
        method="DELETE",
        url=url,
        headers=headers,
        data=data,
        timeout=timeout,
        verify=verify,
        cert=cert,
        cookies=cookies,
        request_session=request_session,
    )
