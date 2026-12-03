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
from pathlib import Path

import markdown
from django.conf import settings
from django.shortcuts import render
from django.views import View

logger = logging.getLogger(__name__)


class HomeView(View):
    """Render project README.md as the home page HTML."""

    def get(self, request):
        readme_path: Path = Path(settings.BASE_DIR) / "README.md"
        markdown_text: str = "# Home\n\nREADME.md not found."
        if readme_path.exists():
            try:
                markdown_text = readme_path.read_text(encoding="utf-8")
            except Exception:  # pylint: disable=broad-except
                markdown_text = "# Home\n\nFailed to read README.md."

        try:
            content_html = markdown.markdown(
                markdown_text,
                extensions=[
                    "extra",
                    "codehilite",
                    "toc",
                    "sane_lists",
                    "smarty",
                ],
                output_format="html5",
            )
        except Exception:  # pylint: disable=broad-except
            logger.exception("Failed to render markdown text")
            # Fallback: render raw markdown if markdown package is not available
            content_html = f"<pre>{markdown_text}</pre>"

        return render(request, "home/index.html", {"content_html": content_html})
