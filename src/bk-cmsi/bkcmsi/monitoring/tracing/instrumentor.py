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

from collections.abc import Collection

from opentelemetry.instrumentation.django import DjangoInstrumentor
from opentelemetry.instrumentation.instrumentor import BaseInstrumentor
from opentelemetry.instrumentation.logging import LoggingInstrumentor
from opentelemetry.instrumentation.pymysql import PyMySQLInstrumentor
from opentelemetry.instrumentation.requests import RequestsInstrumentor


class CMSIInstrumentor(BaseInstrumentor):
    def instrumentation_dependencies(self) -> Collection[str]:
        return ()

    def _instrument(self, **kwargs) -> None:
        tracer_provider = kwargs.get("tracer_provider")
        LoggingInstrumentor().instrument(set_logging_format=False, tracer_provider=tracer_provider)
        RequestsInstrumentor().instrument(tracer_provider=tracer_provider)
        DjangoInstrumentor().instrument(tracer_provider=tracer_provider)
        PyMySQLInstrumentor().instrument(tracer_provider=tracer_provider)

    def _uninstrument(self, **kwargs) -> None:
        PyMySQLInstrumentor().uninstrument()
        DjangoInstrumentor().uninstrument()
        RequestsInstrumentor().uninstrument()
        LoggingInstrumentor().uninstrument()
