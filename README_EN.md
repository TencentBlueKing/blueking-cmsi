# BlueKing Message Management

[![license](https://img.shields.io/badge/license-MIT-brightgreen.svg?style=flat)](https://github.com/TencentBlueKing/blueking-cmsi/blob/main/LICENSE.txt)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](https://github.com/TencentBlueKing/blueking-cmsi/pulls)

[简体中文](README.md) | English

## Overview

BlueKing Message Management is the unified notification service in the Tencent BlueKing ecosystem. Exposed via BlueKing API Gateway, it provides multi-channel message delivery capabilities—including email, SMS, voice calls, and WeChat / WeCom—for BlueKing applications and external systems.

Designed with multi-tenancy in mind, it allows each tenant to manage its own notification channels and credentials independently, while offering flexible recipient routing and extensible channel integration for enterprise environments.

## Features

- **Unified Multi-Channel Delivery**: Supports email, SMS, voice calls, WeChat Official Account, and WeCom notifications, with automatic contact resolution by BlueKing username or direct recipient addressing.
- **Multi-Tenancy & Configuration Management**: Supports isolated per-tenant channel configurations with encrypted credential storage, automatically falling back to default tenant settings when unconfigured.
- **Extensible Channel Integration**: Ships with built-in channel implementations and supports custom adapter plugins as well as external webhook forwarding for enterprise messaging systems.
- **Flexible Routing**: Routes notifications to different channel adapters based on tenant, channel type, and recipient source.
- **Governance & Protection**: Provides multi-dimensional sending quotas, per-application sender binding, and protected-user filtering to prevent misuse and alert fatigue.
- **Observability**: Includes metrics export, distributed tracing, and structured delivery logs for monitoring and troubleshooting.

## Getting Started

- [Local Development Guide (Chinese)](docs/develop_guide.md)
- [Channel, Routing & Operations Guide (Chinese)](docs/usage.md)
- [Custom Channel Webhook Protocol (Chinese)](docs/custom_channel_protocol.md)
- [Adapter Plugin Development Guide (Chinese)](src/bk-cmsi/bkcmsi/plugins/README.md)
- [API Reference](src/bk-cmsi/support-files/bk-cmsi-apigateway/apidocs/)

## Support

- [BlueKing Official Website](https://bk.tencent.com/)
- [BlueKing Forum](https://bk.tencent.com/s-mart/community)
- [BlueKing DevOps Video Tutorials (Chinese)](https://bk.tencent.com/s-mart/video)

## BlueKing Community

- [BK-CI](https://github.com/TencentBlueKing/bk-ci): A continuous integration and continuous delivery system that easily presents your R&D workflow.
- [BK-BCS](https://github.com/TencentBlueKing/bk-bcs): A container orchestration and management platform for microservice workloads.
- [BK-SOPS](https://github.com/TencentBlueKing/bk-sops): A lightweight scheduling SaaS for task flow orchestration and execution via a visual interface.
- [BK-CMDB](https://github.com/TencentBlueKing/bk-cmdb): An enterprise-level configuration management platform for assets and applications.
- [BK-JOB](https://github.com/TencentBlueKing/bk-job): An operations script management platform capable of handling massive concurrent tasks.
- [BK-PAAS](https://github.com/TencentBlueKing/blueking-paas): An open development platform that allows developers to create, develop, deploy, and manage SaaS applications quickly and easily.

## Contributing

Issues and Pull Requests are welcome! Please read our [Contributing Guide (Chinese)](docs/contributing.md) before submitting changes.

The [Tencent Open Source Incentive Program](https://opensource.tencent.com/contribution) encourages developer participation and contributions.

## License

Based on the MIT protocol. Please refer to [LICENSE.txt](LICENSE.txt) for details.
