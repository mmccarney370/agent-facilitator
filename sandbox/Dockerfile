FROM node:22-bookworm-slim@sha256:c88745c2d38bc82ba20d2bdfdb18423b1d2b8968dbcfc6dbae140044ed14b31e

RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates git python3 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/facilitator
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund && npm cache clean --force
COPY entrypoint.mjs ./
ENV PATH=/opt/facilitator/node_modules/.bin:$PATH

USER node
ENTRYPOINT ["node", "/opt/facilitator/entrypoint.mjs"]
