FROM node:25-bookworm-slim@sha256:81db02c4b671288a03915da9534dbd54f96d0e7c24d80ccc54f5b36b2e684370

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
