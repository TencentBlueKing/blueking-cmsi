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

from types import SimpleNamespace

from bkcmsi.config.gunicorn import child_exit

MULTIPROC_DIR_ENV_VARS = ("PROMETHEUS_MULTIPROC_DIR", "prometheus_multiproc_dir")


def clear_multiproc_env(monkeypatch):
    for name in MULTIPROC_DIR_ENV_VARS:
        monkeypatch.delenv(name, raising=False)


def test_child_exit_marks_prometheus_worker_dead(monkeypatch, mocker, tmp_path):
    clear_multiproc_env(monkeypatch)
    monkeypatch.setenv("PROMETHEUS_MULTIPROC_DIR", str(tmp_path))
    mark_process_dead = mocker.patch("bkcmsi.config.gunicorn.multiprocess.mark_process_dead")
    worker = mocker.Mock(pid=4321)

    child_exit(mocker.sentinel.server, worker)

    mark_process_dead.assert_called_once_with(4321)


def test_child_exit_removes_worker_gauge_files(monkeypatch, tmp_path):
    """真实调用，不 mock：设置目录时 mark_process_dead 必须清理该 worker 的 livesum 文件。"""
    clear_multiproc_env(monkeypatch)
    monkeypatch.setenv("PROMETHEUS_MULTIPROC_DIR", str(tmp_path))
    livesum = tmp_path / "gauge_livesum_4321.db"
    livesum.write_bytes(b"")
    kept = tmp_path / "counter_4321.db"
    kept.write_bytes(b"")

    child_exit(SimpleNamespace(), SimpleNamespace(pid=4321))

    assert not livesum.exists()
    assert kept.exists()


def test_child_exit_is_noop_without_multiprocess_dir(monkeypatch):
    """真实调用，不 mock：未配置目录时必须静默返回，否则 Gunicorn master 会因 hook 异常退出。"""
    clear_multiproc_env(monkeypatch)

    child_exit(SimpleNamespace(), SimpleNamespace(pid=4321))
