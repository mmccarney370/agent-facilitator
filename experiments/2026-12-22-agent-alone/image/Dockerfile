# SlopCodeBench's offline image with our agent in it. The tests and solutions are in neither.
FROM agent-facilitator-sandbox:dev AS agents

FROM scb-offline:py312
COPY --from=agents /opt/facilitator /opt/facilitator
ENV PATH=/opt/facilitator/node_modules/.bin:$PATH
ENTRYPOINT ["node", "/opt/facilitator/entrypoint.mjs"]
