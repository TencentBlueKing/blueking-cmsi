.PHONY: package-plugin test image

# 镜像名可按需覆盖：make image IMAGE=xxx VERSION=yyy
IMAGE ?= bk-cmsi
VERSION ?= dev

test: ## 执行项目单元测试（pytest）
	uv run pytest --maxfail=1 -l --reuse-db tests --disable-warnings -vv

image: ## 构建镜像
	docker build -f Dockerfile -t ${IMAGE}:${VERSION} .

package-plugin: ## 打包适配器插件为 ConfigMap
	@configmap_name=bk-cmsi-plugin-$(shell echo ${name} | sed 's/_/-/g'); \
	kubectl create configmap $${configmap_name} --from-file=bkcmsi/plugins/${name} --dry-run=client -o yaml > $${configmap_name}.yaml
