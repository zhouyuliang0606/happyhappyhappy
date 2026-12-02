# ─────────────────────────────────────────────────────────────────────────────
# preflight 单机镜像：Node（API/编排/UI）+ Python（采集/判定）
# 构建：docker build -f deploy/Dockerfile -t preflight:latest .
# ─────────────────────────────────────────────────────────────────────────────

# ── 阶段 1：前端（Vue 3 + TS）────────────────────────────────────────────────
FROM node:20-slim AS web-build
WORKDIR /w
RUN corepack enable
COPY packages/web/package.json packages/web/pnpm-lock.yaml* ./
RUN pnpm install --frozen-lockfile || pnpm install
COPY packages/shared ../shared
COPY packages/web .
RUN pnpm run build            # 产出 dist/

# ── 阶段 2：后端（Fastify + TS）──────────────────────────────────────────────
FROM node:20-slim AS api-build
WORKDIR /a
RUN corepack enable
COPY packages/api/package.json packages/api/pnpm-lock.yaml* ./
RUN pnpm install --frozen-lockfile || pnpm install
COPY packages/shared ../shared
COPY packages/api .
RUN pnpm run build            # 产出 dist/

# ── 阶段 3：运行时（Node + Python 都要）─────────────────────────────────────
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    TZ=Asia/Shanghai \
    NODE_ENV=production

# Node 运行时（从官方镜像拷，省一次安装）
COPY --from=node:20-slim /usr/local/bin/node /usr/local/bin/node
COPY --from=node:20-slim /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -sf /usr/local/lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm 2>/dev/null || true

# 系统依赖
RUN apt-get update && apt-get install -y --no-install-recommends \
      curl ca-certificates tzdata \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Python 依赖（采集/判定）
COPY deploy/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Python core（无状态，JSONL 输出）
COPY core ./core
COPY rules ./rules
COPY prompts ./prompts

# Node 产物
COPY --from=api-build /a/dist ./api
COPY --from=api-build /a/package.json ./api/package.json
COPY --from=web-build /w/dist ./web

# 非 root（挂卷后宿主机文件属主正常）
RUN useradd -m -u 1000 pf \
    && mkdir -p /app/data /app/runs /app/config \
    && chown -R pf:pf /app
USER pf

EXPOSE 5090
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
  CMD curl -fsS http://127.0.0.1:5090/api/health || exit 1

# 只绑本地：无认证单机服务的安全边界在网络层
CMD ["node", "api/index.js", "--host", "127.0.0.1", "--port", "5090"]
