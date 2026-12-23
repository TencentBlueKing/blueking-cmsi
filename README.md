# 蓝鲸消息管理

[![license](https://img.shields.io/badge/license-MIT-brightgreen.svg?style=flat)](https://github.com/TencentBlueKing/blueking-cmsi/blob/main/LICENSE.txt)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](https://github.com/TencentBlueKing/blueking-cmsi/pulls)

简体中文 | [English](README_EN.md)

## 概览

蓝鲸消息管理是蓝鲸智云体系的统一消息通知服务，对外通过蓝鲸 API 网关为各类蓝鲸应用及业务系统提供邮件、短信、语音、微信/企业微信等多渠道消息发送能力。

系统面向多租户场景设计，支持各租户独立配置发送渠道与凭据，并提供灵活的收件人路由与可扩展的渠道接入机制，帮助企业快速统一管理消息通知通道。

## 功能特性

- **多渠道统一通知**：支持邮件、短信、语音、微信公众号与企业微信等通知渠道，支持按蓝鲸用户名自动解析联系方式或直接指定收件人发送。
- **多租户与配置管理**：支持租户级独立渠道配置及敏感凭据加密存储，未单独配置时自动回退至默认租户配置。
- **可扩展的渠道接入**：内置常见消息渠道实现，支持挂载自定义适配器插件或通过外部回调协议对接企业自有消息服务。
- **灵活的发送路由**：支持按租户、渠道及收件人来源将消息分发至不同的发送通道。
- **发送治理与防护**：支持多维度发送配额控制、应用级发送方身份绑定及受保护用户过滤，降低误发与过载风险。
- **可观测性**：内置指标采集、分布式链路追踪与结构化发送事件日志，便于运行监控与故障排查。

## 快速开始

- [本地开发指引](docs/develop_guide.md)
- [渠道、路由与运维配置指南](docs/usage.md)
- [自定义消息渠道接口协议](docs/custom_channel_protocol.md)
- [适配器插件开发指南](src/bk-cmsi/bkcmsi/plugins/README.md)
- [API 接口文档](src/bk-cmsi/support-files/bk-cmsi-apigateway/apidocs/)

## 支持

- [蓝鲸智云官网](https://bk.tencent.com/)
- [蓝鲸论坛](https://bk.tencent.com/s-mart/community)
- [蓝鲸 DevOps 在线视频教程](https://bk.tencent.com/s-mart/video)

## 蓝鲸社区

- [BK-CI](https://github.com/TencentBlueKing/bk-ci)：蓝鲸持续集成平台是一个开源的持续集成和持续交付系统，可以轻松将你的研发流程呈现到你面前。
- [BK-BCS](https://github.com/TencentBlueKing/bk-bcs)：蓝鲸容器管理平台是以容器技术为基础，为微服务业务提供编排管理的基础服务平台。
- [BK-SOPS](https://github.com/TencentBlueKing/bk-sops)：标准运维（SOPS）是通过可视化的图形界面进行任务流程编排和执行的系统，是蓝鲸体系中一款轻量级的调度编排类 SaaS 产品。
- [BK-CMDB](https://github.com/TencentBlueKing/bk-cmdb)：蓝鲸配置平台是一个面向资产及应用的企业级配置管理平台。
- [BK-JOB](https://github.com/TencentBlueKing/bk-job)：蓝鲸作业平台（Job）是一套运维脚本管理系统，具备海量任务并发处理能力。
- [BK-PAAS](https://github.com/TencentBlueKing/blueking-paas)：蓝鲸 PaaS 平台是一个开放式的开发平台，让开发者可以方便快捷地创建、开发、部署和管理 SaaS 应用。

## 贡献

如果你有好的意见或建议，欢迎给我们提 Issues 或 Pull Requests，为蓝鲸开源社区贡献力量。参与贡献前请阅读 [贡献指南](docs/contributing.md)。

[腾讯开源激励计划](https://opensource.tencent.com/contribution) 鼓励开发者的参与和贡献，期待你的加入。

## 协议

基于 MIT 协议，详细请参考 [LICENSE.txt](LICENSE.txt)。
